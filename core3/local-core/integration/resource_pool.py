"""Bounded warm MCP connections for existing governed Core calls."""
from __future__ import annotations

import asyncio
import atexit
import concurrent.futures
import os
import queue
import sys
import threading
import time


def available_mb():
    if sys.platform == "win32":
        import ctypes
        status = (ctypes.c_ulonglong * 8)()
        status[0] = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status[2] // (1024 * 1024)
    elif sys.platform.startswith("linux"):
        try:
            with open("/proc/meminfo", encoding="ascii") as stream:
                for line in stream:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) // 1024
        except (OSError, ValueError):
            pass
    try:
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // (1024 * 1024)
    except (AttributeError, OSError, ValueError):
        return 0


class Connection:
    def __init__(self, pool, key, params):
        self.pool, self.key, self.params = pool, key, params
        self.requests = queue.Queue(maxsize=1)
        self.busy = False
        self.closed = False
        self.last_used = time.monotonic()
        self.calls = 0
        self.current_cancel = None
        self.thread = threading.Thread(target=self.run, daemon=True, name="paiesta-mcp")
        self.thread.start()

    def run(self):
        try:
            asyncio.run(self.serve())
        finally:
            with self.pool.lock:
                self.closed = True
                if self.pool.connections.get(self.key) is self:
                    self.pool.connections.pop(self.key)

    async def serve(self):
        from mcp import ClientSession
        from mcp.client.stdio import stdio_client

        request = await asyncio.to_thread(self.requests.get)
        if request is None:
            return
        try:
            async with stdio_client(self.params) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    await asyncio.wait_for(session.initialize(), timeout=15)
                    while request is not None:
                        tool, arguments, future, cancelled = request
                        if cancelled.is_set():
                            raise RuntimeError("MCP operation interrupted")
                        call = asyncio.create_task(session.call_tool(tool, arguments))
                        try:
                            while not call.done():
                                if cancelled.is_set():
                                    call.cancel()
                                    await asyncio.gather(call, return_exceptions=True)
                                    raise RuntimeError("MCP operation interrupted")
                                await asyncio.wait({call}, timeout=0.1)
                            result = call.result()
                        except BaseException:
                            with self.pool.lock:
                                self.closed = True
                            raise
                        with self.pool.lock:
                            self.calls += 1
                            self.last_used = time.monotonic()
                            self.busy = False
                            self.current_cancel = None
                            try:
                                future.set_result(result)
                            except concurrent.futures.InvalidStateError:
                                pass
                        request = None
                        while True:
                            try:
                                request = await asyncio.to_thread(self.requests.get, True, 1)
                                break
                            except queue.Empty:
                                with self.pool.lock:
                                    if self.closed or (not self.busy and time.monotonic() - self.last_used >= self.pool.retention(self.calls)):
                                        self.closed = True
                                        return
        except BaseException as exc:
            with self.pool.lock:
                self.closed = True
            if request is not None:
                try:
                    request[2].set_exception(RuntimeError(str(exc) or type(exc).__name__))
                except concurrent.futures.InvalidStateError:
                    pass

    def close_idle(self):
        self.closed = True
        self.requests.put_nowait(None)


class ResourcePool:
    def __init__(self):
        self.lock = threading.RLock()
        self.connections = {}
        self.starts = 0
        self.reuses = 0

    def retention(self, calls):
        free = available_mb()
        return 0 if free < 768 else 3 if free < 1536 else 60 if calls > 1 else 15

    def capacity(self):
        free = available_mb()
        return 1 if free < 1536 else 2 if free < 4096 else 4

    async def call(self, key, params, tool, arguments):
        cancelled = threading.Event()
        future = concurrent.futures.Future()
        while True:
            with self.lock:
                worker = self.connections.get(key)
                if worker is None:
                    active = list(self.connections.values())
                    if len(active) >= self.capacity():
                        idle = [connection for connection in active if not connection.busy and not connection.closed]
                        if idle:
                            min(idle, key=lambda connection: connection.last_used).close_idle()
                    else:
                        worker = Connection(self, key, params)
                        self.connections[key] = worker
                        self.starts += 1
                if worker is not None and not worker.closed and not worker.busy:
                    if worker.calls:
                        self.reuses += 1
                    worker.busy = True
                    worker.current_cancel = cancelled
                    worker.requests.put_nowait((tool, arguments, future, cancelled))
                    break
            await asyncio.sleep(0.05)
        try:
            return await asyncio.shield(asyncio.wrap_future(future))
        except asyncio.CancelledError:
            cancelled.set()
            future.cancel()
            raise

    def close(self):
        with self.lock:
            workers = list(self.connections.values())
            for worker in workers:
                if worker.busy and worker.current_cancel:
                    worker.current_cancel.set()
                elif not worker.closed:
                    worker.close_idle()
        for worker in workers:
            worker.thread.join(timeout=2)

    def metrics(self):
        with self.lock:
            return {"starts": self.starts, "reuses": self.reuses,
                    "connections": sum(not worker.closed for worker in self.connections.values()),
                    "available_mb": available_mb(), "capacity": self.capacity()}


pool = ResourcePool()
atexit.register(pool.close)
