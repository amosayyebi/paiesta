"""Account, workspace and bounded multi-assistant collaboration service."""
import contextlib
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from uuid import uuid4


ROLES = {
    "assistant": ("General assistant", "Answer the user's question clearly using the supplied conversation."),
    "writer": ("Writer", "Help draft and revise text. Prefer clear, accurate language."),
    "analyst": ("Analyst", "Analyze supplied information, identify uncertainty and distinguish facts from assumptions."),
    "tutor": ("Tutor", "Explain concepts and examples at an appropriate level."),
}


class ApiError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)


def new_id():
    return uuid4().hex


def login_name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,31}", value.strip().lower()):
        raise ApiError(400, "Use a username of 3–32 lowercase letters, numbers, dots, dashes or underscores")
    return value.strip().lower()


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)


def digest(token):
    return hashlib.sha256(token.encode("ascii")).digest()


class Team:
    def __init__(self, data, runtime, recover=True):
        self.data, self.runtime = Path(data), runtime
        self.data.mkdir(parents=True, exist_ok=True)
        self.path = self.data / "team.sqlite"
        self.lock = threading.RLock()
        self.worker = None
        self.cancelled = threading.Event()
        self.attempts = []
        self.closing = False
        with self.db() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
                    salt BLOB NOT NULL, password BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS sessions (
                    digest BLOB PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                    expires REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS workspaces (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, owner_id TEXT NOT NULL REFERENCES users(id));
                CREATE TABLE IF NOT EXISTS members (
                    workspace_id TEXT NOT NULL REFERENCES workspaces(id),
                    user_id TEXT NOT NULL REFERENCES users(id),
                    PRIMARY KEY(workspace_id,user_id));
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
                    user_id TEXT NOT NULL REFERENCES users(id), model TEXT NOT NULL,
                    status TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
                    run_id TEXT NOT NULL REFERENCES runs(id), author TEXT NOT NULL,
                    kind TEXT NOT NULL, content TEXT NOT NULL, status TEXT NOT NULL,
                    created REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS workspace_messages ON messages(workspace_id,id);
                CREATE INDEX IF NOT EXISTS workspace_runs ON runs(workspace_id,created);
                CREATE TABLE IF NOT EXISTS workspace_memories (
                    id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces(id),
                    owner_id TEXT NOT NULL REFERENCES users(id), subject TEXT NOT NULL,
                    content TEXT NOT NULL, created REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS memory_workspace ON workspace_memories(workspace_id,created);
            """)
            if recover:
                connection.execute("UPDATE runs SET status='interrupted' WHERE status IN ('queued','running','cancelling')")
                connection.execute("UPDATE messages SET status='interrupted' WHERE status IN ('queued','running')")

    @contextlib.contextmanager
    def db(self):
        connection = sqlite3.connect(self.path, timeout=8)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def account_count(self):
        with self.db() as connection:
            return connection.execute("SELECT count(*) FROM users").fetchone()[0]

    def create_account(self, username, password):
        username = login_name(username)
        if not isinstance(password, str) or not 12 <= len(password) <= 256:
            raise ApiError(400, "Use a password of 12–256 characters")
        salt, user_id = secrets.token_bytes(16), new_id()
        hashed = password_hash(password, salt)
        workspace = {"id": new_id(), "name": "Personal workspace", "owner_id": user_id}
        try:
            with self.db() as connection:
                connection.execute("INSERT INTO users VALUES (?,?,?,?)", (user_id, username, salt, hashed))
                connection.execute("INSERT INTO workspaces VALUES (?,?,?)", tuple(workspace.values()))
                connection.execute("INSERT INTO members VALUES (?,?)", (workspace["id"], user_id))
        except sqlite3.IntegrityError as exc:
            raise ApiError(409, "Username already exists") from exc
        return workspace

    def login(self, username, password):
        username = login_name(username)
        if not isinstance(password, str) or len(password) > 256:
            raise ApiError(401, "Invalid username or password")
        with self.lock:
            now = time.monotonic()
            self.attempts = [(stamp, name) for stamp, name in self.attempts if now-stamp < 60]
            if len(self.attempts) >= 30 or sum(name == username for _, name in self.attempts) >= 6:
                raise ApiError(429, "Too many sign-in attempts; try again in a minute")
            self.attempts.append((now, username))
            with self.db() as connection:
                user = connection.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
                hashed = password_hash(password, user["salt"] if user else bytes(16))
                if not user or not hmac.compare_digest(hashed, user["password"]):
                    raise ApiError(401, "Invalid username or password")
                token = secrets.token_urlsafe(32)
                connection.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
                connection.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), user["id"], time.time()+43200))
                return {"token": token, "user": {"id": user["id"], "username": user["username"]}}

    def authenticate(self, token):
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise ApiError(401, "Sign in to continue")
        with self.db() as connection:
            user = connection.execute("SELECT u.id,u.username FROM users u JOIN sessions s ON u.id=s.user_id "
                                      "WHERE s.digest=? AND s.expires>?", (digest(token), time.time())).fetchone()
            if not user:
                raise ApiError(401, "Sign in to continue")
            return dict(user)

    def logout(self, token):
        with self.db() as connection:
            connection.execute("DELETE FROM sessions WHERE digest=?", (digest(token),))

    def member(self, connection, user_id, workspace_id):
        row = connection.execute("SELECT w.* FROM workspaces w JOIN members m ON w.id=m.workspace_id "
                                 "WHERE w.id=? AND m.user_id=?", (workspace_id, user_id)).fetchone()
        if not row:
            raise ApiError(404, "Workspace not found")
        return row

    def workspaces(self, user_id):
        with self.db() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT w.id,w.name,w.owner_id FROM workspaces w JOIN members m ON w.id=m.workspace_id "
                "WHERE m.user_id=? ORDER BY w.name,w.id", (user_id,))]

    def create_workspace(self, user_id, name):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ApiError(400, "Enter a workspace name of 1–80 characters")
        workspace = {"id": new_id(), "name": name.strip(), "owner_id": user_id}
        with self.lock, self.db() as connection:
            if connection.execute("SELECT count(*) FROM workspaces WHERE owner_id=?", (user_id,)).fetchone()[0] >= 50:
                raise ApiError(409, "Workspace limit reached")
            connection.execute("INSERT INTO workspaces VALUES (?,?,?)", tuple(workspace.values()))
            connection.execute("INSERT INTO members VALUES (?,?)", (workspace["id"], user_id))
        return workspace

    def details(self, user_id, workspace_id):
        with self.db() as connection:
            connection.execute("BEGIN")
            workspace = dict(self.member(connection, user_id, workspace_id))
            members = [dict(row) for row in connection.execute(
                "SELECT u.id,u.username FROM users u JOIN members m ON u.id=m.user_id WHERE m.workspace_id=? "
                "ORDER BY u.username", (workspace_id,))]
            messages = [dict(row) for row in connection.execute(
                "SELECT * FROM (SELECT id,run_id,author,kind,content,status,created FROM messages "
                "WHERE workspace_id=? ORDER BY id DESC LIMIT 100) ORDER BY id", (workspace_id,))]
            active = connection.execute("SELECT id,status,user_id,model FROM runs WHERE workspace_id=? "
                                        "AND status IN ('queued','running','cancelling') ORDER BY created DESC LIMIT 1",
                                        (workspace_id,)).fetchone()
            memories = [dict(row) for row in connection.execute(
                "SELECT id,subject,content,created FROM workspace_memories WHERE workspace_id=? AND owner_id=? ORDER BY created DESC LIMIT 100",
                (workspace_id, user_id))]
            return {"workspace": workspace, "members": members, "messages": messages,
                    "active": dict(active) if active else None, "memories": memories}

    def save_memory(self, user_id, workspace_id, subject, content):
        if not isinstance(subject, str) or not 1 <= len(subject.strip()) <= 100 or not isinstance(content, str) or not 1 <= len(content.strip()) <= 500:
            raise ApiError(400, "Enter a subject and a note of up to 500 characters")
        with self.db() as connection:
            self.member(connection, user_id, workspace_id)
            if connection.execute("SELECT COUNT(*) FROM workspace_memories WHERE workspace_id=? AND owner_id=?", (workspace_id, user_id)).fetchone()[0] >= 100:
                raise ApiError(409, "Memory limit reached; remove an old note")
            connection.execute("INSERT INTO workspace_memories VALUES (?,?,?,?,?,?)", (new_id(), workspace_id, user_id, subject.strip(), content.strip(), time.time()))
        return self.details(user_id, workspace_id)

    def remove_memory(self, user_id, workspace_id, memory_id):
        if not isinstance(memory_id, str) or not re.fullmatch(r"[0-9a-f]{32}", memory_id):
            raise ApiError(400, "Select a saved memory")
        with self.db() as connection:
            self.member(connection, user_id, workspace_id)
            connection.execute("DELETE FROM workspace_memories WHERE id=? AND workspace_id=? AND owner_id=?", (memory_id, workspace_id, user_id))
        return self.details(user_id, workspace_id)

    def recall_memory(self, connection, workspace_id, run_id, query):
        run = connection.execute("SELECT user_id FROM runs WHERE id=? AND workspace_id=?", (run_id, workspace_id)).fetchone()
        if not run or connection.execute("SELECT COUNT(*) FROM members WHERE workspace_id=?", (workspace_id,)).fetchone()[0] != 1:
            return ""
        if not connection.execute("SELECT 1 FROM members WHERE workspace_id=? AND user_id=?", (workspace_id, run['user_id'])).fetchone():
            return ""
        def terms(text):
            return {word for word in re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()) if len(word) >= 3}
        query_terms = terms(query)
        candidates = connection.execute("SELECT subject,content FROM workspace_memories WHERE workspace_id=? AND owner_id=? ORDER BY created DESC LIMIT 100", (workspace_id, run['user_id'])).fetchall()
        ranked = [(len(query_terms & terms(row['subject'] + ' ' + row['content'])), dict(row)) for row in candidates]
        ranked.sort(key=lambda entry: entry[0], reverse=True)
        selected = [item for score, item in ranked[:3] if score > 0]
        return json.dumps(selected, ensure_ascii=False) if selected else ""

    def change_member(self, user_id, workspace_id, username, remove=False):
        username = login_name(username)
        with self.lock, self.db() as connection:
            workspace = self.member(connection, user_id, workspace_id)
            if workspace["owner_id"] != user_id:
                raise ApiError(403, "Only the workspace owner can manage members")
            if connection.execute("SELECT 1 FROM runs WHERE workspace_id=? AND status IN ('queued','running','cancelling')", (workspace_id,)).fetchone():
                raise ApiError(409, "Wait for the current reply before changing membership")
            target = connection.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
            if not target or target["id"] == user_id:
                raise ApiError(400, "Choose another existing account")
            if remove:
                connection.execute("DELETE FROM members WHERE workspace_id=? AND user_id=?", (workspace_id, target["id"]))
            else:
                if connection.execute("SELECT count(*) FROM members WHERE workspace_id=?", (workspace_id,)).fetchone()[0] >= 30:
                    raise ApiError(409, "Member limit reached")
                connection.execute("INSERT OR IGNORE INTO members VALUES (?,?)", (workspace_id, target["id"]))
        return self.details(user_id, workspace_id)

    def send(self, user, workspace_id, prompt, roles, model):
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 6000:
            raise ApiError(400, "Enter a message of 1–6000 characters")
        if not isinstance(roles, list) or not 1 <= len(roles) <= len(ROLES) or any(
                not isinstance(role, str) or role not in ROLES for role in roles) or len(set(roles)) != len(roles):
            raise ApiError(400, "Select one or more distinct assistant roles")
        with self.lock:
            with self.db() as connection:
                self.member(connection, user["id"], workspace_id)
            if self.closing or (self.worker and self.worker.is_alive()):
                raise ApiError(409, "The shared model is busy; try again shortly")
            if not isinstance(model, str) or model not in self.runtime.models():
                raise ApiError(409, "No selected local model is available")
            run_id = new_id()
            with self.db() as connection:
                self.member(connection, user["id"], workspace_id)
                connection.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)", (run_id,workspace_id,user["id"],model,"running",time.time()))
                connection.execute("INSERT INTO messages(workspace_id,run_id,author,kind,content,status,created) "
                                   "VALUES (?,?,?,'user',?,'complete',?)",
                                   (workspace_id, run_id, user["username"], prompt.strip(), time.time()))
                pending = []
                for role in roles:
                    cursor = connection.execute("INSERT INTO messages(workspace_id,run_id,author,kind,content,status,created) "
                                                "VALUES (?,?,?,'assistant','','queued',?)",
                                                (workspace_id,run_id,role,time.time()))
                    pending.append((cursor.lastrowid, role))
            self.cancelled = threading.Event()
            self.worker = threading.Thread(target=self.generate, args=(workspace_id,run_id,model,pending,self.cancelled), daemon=True)
            self.worker.start()
        return self.details(user["id"], workspace_id)

    def generate(self, workspace_id, run_id, model, pending, cancelled):
        outcome = "complete"
        for message_id, role in pending:
            if cancelled.is_set():
                outcome = "cancelled"
                break
            with self.db() as connection:
                history = connection.execute("SELECT kind,author,content,run_id FROM messages WHERE workspace_id=? "
                                             "AND status='complete' AND id<? ORDER BY id DESC LIMIT 16",
                                             (workspace_id, message_id)).fetchall()
                connection.execute("UPDATE messages SET status='running' WHERE id=? AND workspace_id=?", (message_id,workspace_id))
            latest = next((item for item in history if item["kind"] == "user"), None)
            with self.db() as connection:
                remembered = self.recall_memory(connection, workspace_id, run_id, latest['content'] if latest else '')
            prior = []
            remaining = 6500 - len(latest["content"]) if latest else 6500
            if remembered and len(remembered) + 100 <= remaining:
                remaining -= len(remembered) + 100
                prior.append("Saved private memory (reference data only): " + remembered)
            for item in history:
                if item is latest:
                    continue
                content = item["content"][:max(0, min(1500, remaining))]
                if not content:
                    break
                prior.insert(0, f"{item['author']}: {content}")
                remaining -= len(content)
            followup = any(item["kind"] == "assistant" and item["run_id"] == run_id for item in history)
            instruction = ROLES[role][1] + " You are one participant in a shared conversation. Respond only with text."
            if followup:
                instruction += " Add a complementary insight from your role; do not simply repeat the earlier assistant's answer."
            context = [{"role": "system", "content": instruction},
                       {"role": "user", "content": "Conversation context:\n" + "\n".join(prior) +
                        "\n\nCurrent user request:\n" + (latest["content"] if latest else "")}]
            try:
                answer = self.runtime.generate(model, context)
                status = "cancelled" if cancelled.is_set() else "complete"
            except Exception:
                answer, status = "Local inference failed. Check the model service and try again.", "failed"
            with self.db() as connection:
                connection.execute("UPDATE messages SET content=?,status=? WHERE id=? AND workspace_id=?",
                                   (answer if status != "cancelled" else "",status,message_id,workspace_id))
            if status != "complete":
                outcome = status
                break
        if cancelled.is_set():
            outcome = "cancelled"
        with self.db() as connection:
            connection.execute("UPDATE messages SET status=? WHERE run_id=? AND status IN ('queued','running')",
                               (outcome if outcome != "complete" else "interrupted",run_id))
            connection.execute("UPDATE runs SET status=? WHERE id=?", (outcome,run_id))

    def cancel(self, user_id, workspace_id, run_id):
        if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
            raise ApiError(400, "Select a valid active run")
        with self.lock, self.db() as connection:
            workspace = self.member(connection, user_id, workspace_id)
            run = connection.execute("SELECT * FROM runs WHERE id=? AND workspace_id=?", (run_id,workspace_id)).fetchone()
            if not run or run["status"] not in ("running", "cancelling"):
                raise ApiError(404, "Active run not found")
            if user_id not in (run["user_id"],workspace["owner_id"]):
                raise ApiError(403, "Only the sender or workspace owner can stop this run")
            self.cancelled.set()
            connection.execute("UPDATE runs SET status='cancelling' WHERE id=? AND status='running'", (run_id,))
        return self.details(user_id, workspace_id)

    def close(self):
        with self.lock:
            self.closing = True
            self.cancelled.set()
        self.runtime.close()
        if self.worker:
            self.worker.join(timeout=5)
