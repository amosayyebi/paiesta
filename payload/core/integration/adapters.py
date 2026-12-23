"""Replaceable client adapters for Paiesta Core.

OpenCode and OpenClaw are optional adapters. Core never imports either
client's modules and never requires either client to start.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import urllib.error
import urllib.parse
import urllib.request

from .contracts import ContractError, now_utc, valid_id


def _root() -> pathlib.Path:
    configured = os.environ.get("PAYESTA_ROOT")
    if configured:
        return pathlib.Path(configured)
    return pathlib.Path(__file__).resolve().parents[3]


def _data_dir() -> pathlib.Path:
    if os.environ.get("PAYESTA_DATA_DIR"):
        return pathlib.Path(os.environ["PAYESTA_DATA_DIR"])
    return _root() / "data"


def _home() -> pathlib.Path:
    return pathlib.Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or str(pathlib.Path.home()))


def _read_json(path: pathlib.Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _loopback(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
        return parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "localhost", "::1")
    except ValueError:
        return False


def _state_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("PAIESTA_ADAPTER_STATE", str(_data_dir() / "adapters.json")))


def _load_state() -> dict:
    return _read_json(_state_path()) or {"version": 1, "adapters": {}}


def _save_state(state: dict) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


class BaseAdapter:
    adapter_id = "base"
    label = "Base adapter"
    kind = "custom"
    optional = True

    def __init__(self, root: pathlib.Path | None = None, config: dict | None = None):
        self.root = pathlib.Path(root) if root else _root()
        self.config = config or {}

    def detect(self) -> dict:
        return {"detected": False, "detail": "not implemented"}

    def capabilities(self) -> list[str]:
        return []

    def health(self, probe: bool = False) -> dict:
        detected = self.detect()
        return {
            "adapter_id": self.adapter_id,
            "label": self.label,
            "kind": self.kind,
            "optional": self.optional,
            "healthy": bool(detected.get("detected")),
            "detected": bool(detected.get("detected")),
            "detail": detected.get("detail", ""),
            "capabilities": self.capabilities(),
            "checked_utc": now_utc(),
        }

    def export_skill(self, skill: dict) -> dict:
        raise ContractError("skill_export_unsupported", f"{self.adapter_id} does not support skill export")


class OpenCodeAdapter(BaseAdapter):
    adapter_id = "opencode"
    label = "OpenCode"
    kind = "opencode"

    def _config_path(self) -> pathlib.Path:
        for candidate in (
            self.root / "opencode.json",
            self.root / ".opencode" / "opencode.json",
        ):
            if candidate.is_file():
                return candidate
        return self.root / "opencode.json"

    def detect(self) -> dict:
        path = self._config_path()
        if not path.is_file():
            return {"detected": False, "detail": "opencode.json not found (adapter is optional)"}
        cfg = _read_json(path)
        if cfg is None:
            return {"detected": True, "valid": False, "detail": "opencode.json is invalid JSON"}
        provider = cfg.get("providers", {}).get("paiesta-local", {})
        return {
            "detected": True,
            "valid": bool(provider),
            "path": str(path),
            "detail": "Paiesta-managed provider present" if provider else "Paiesta-managed provider missing",
        }

    def capabilities(self) -> list[str]:
        return ["mcp_stdio", "openai_compatible", "skill_export", "optional"]

    def health(self, probe: bool = False) -> dict:
        out = super().health(probe)
        detected = self.detect()
        out["healthy"] = bool(detected.get("detected") and detected.get("valid"))
        out["detail"] = detected.get("detail", "")
        out["endpoint"] = "http://127.0.0.1:9931/v1"
        return out

    def export_skill(self, skill: dict) -> dict:
        configured = (os.environ.get("PAIESTA_OPENCODE_SKILLS_DIR")
                      or os.environ.get("PAIESTA_LEARNED_SKILLS_DIR"))
        base = pathlib.Path(configured or str(
            _home() / ".config" / "opencode" / "skills" / "learned"
        ))
        return _write_skill_md(base, skill, "opencode")


class OpenClawAdapter(BaseAdapter):
    adapter_id = "openclaw"
    label = "OpenClaw"
    kind = "openclaw"

    def _config_candidates(self) -> list[pathlib.Path]:
        candidates = []
        if os.environ.get("PAIESTA_OPENCLAW_CONFIG"):
            candidates.append(pathlib.Path(os.environ["PAIESTA_OPENCLAW_CONFIG"]))
        candidates.extend([
            _home() / ".openclaw" / "config.json",
            _home() / ".config" / "openclaw" / "config.json",
            self.root / "openclaw.json",
        ])
        return candidates

    def _config_path(self) -> pathlib.Path | None:
        for candidate in self._config_candidates():
            if candidate.is_file():
                return candidate
        return None

    def detect(self) -> dict:
        path = self._config_path()
        executable = shutil.which("openclaw")
        if path is None:
            return {
                "detected": bool(executable),
                "valid": False,
                "executable": executable,
                "detail": "OpenClaw config not found (adapter is optional)",
            }
        cfg = _read_json(path)
        if cfg is None:
            return {"detected": True, "valid": False, "path": str(path),
                    "detail": "OpenClaw config is invalid JSON"}
        return {
            "detected": True,
            "valid": True,
            "path": str(path),
            "executable": executable,
            "detail": "OpenClaw config found; adapter contract is validated separately",
        }

    def capabilities(self) -> list[str]:
        # Deliberately separate from OpenCode: no assumption of identical lifecycle hooks.
        return ["mcp_stdio", "openai_compatible", "skill_export", "optional", "separate_conformance"]

    def health(self, probe: bool = False) -> dict:
        out = super().health(probe)
        detected = self.detect()
        out["healthy"] = bool(detected.get("detected") and detected.get("valid"))
        out["detail"] = detected.get("detail", "")
        out["config_path"] = detected.get("path")
        return out

    def export_skill(self, skill: dict) -> dict:
        base = pathlib.Path(os.environ.get(
            "PAIESTA_OPENCLAW_SKILLS_DIR",
            str(_home() / ".openclaw" / "skills"),
        ))
        return _write_skill_md(base, skill, "openclaw")


class OpenAICompatibleAdapter(BaseAdapter):
    adapter_id = "openai-compatible"
    label = "Generic local OpenAI-compatible API"
    kind = "openai-compatible"

    def _config(self) -> dict:
        cfg = _read_json(_data_dir() / "openai-compatible.json") or {}
        if os.environ.get("PAIESTA_OPENAI_BASE_URL"):
            cfg = dict(cfg, base_url=os.environ["PAIESTA_OPENAI_BASE_URL"])
        cfg.setdefault("base_url", "http://127.0.0.1:9931/v1")
        cfg.setdefault("model", "paiesta-local")
        cfg.setdefault("streaming", True)
        return cfg

    def detect(self) -> dict:
        cfg = self._config()
        url = str(cfg.get("base_url", ""))
        ok = _loopback(url)
        return {
            "detected": True,
            "valid": ok,
            "base_url": url,
            "detail": "loopback OpenAI-compatible endpoint configured" if ok
            else "managed endpoint must be loopback-only",
        }

    def capabilities(self) -> list[str]:
        cfg = self._config()
        caps = ["chat_completions", "models", "tools_via_mcp", "local_only"]
        if cfg.get("streaming", True):
            caps.append("streaming")
        return caps

    def health(self, probe: bool = False) -> dict:
        out = super().health(probe)
        cfg = self._config()
        out["base_url"] = cfg.get("base_url")
        out["model"] = cfg.get("model")
        out["supported_subset"] = [
            "GET /v1/models", "POST /v1/chat/completions", "stream=true SSE",
            "tool execution through Paiesta MCP, not OpenAI function-calling assumptions",
        ]
        out["limitations"] = [
            "loopback endpoints only",
            "no remote cloud endpoint validation",
            "no claim of OpenAI function-calling compatibility",
        ]
        if not probe:
            return out
        if not _loopback(str(cfg.get("base_url", ""))):
            out["healthy"] = False
            out["probe"] = {"ok": False, "detail": "non-loopback endpoint blocked"}
            return out
        url = str(cfg["base_url"]).rstrip("/") + "/models"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Paiesta-Core/2.0"})
            with urllib.request.urlopen(req, timeout=2) as response:
                body = response.read(65536).decode("utf-8", errors="replace")
                data = json.loads(body)
            out["healthy"] = isinstance(data, dict) and "data" in data
            out["probe"] = {"ok": out["healthy"], "url": url, "models": len(data.get("data", []))}
        except Exception as exc:
            out["healthy"] = False
            out["probe"] = {"ok": False, "url": url, "detail": f"{type(exc).__name__}: {exc}"}
        return out


class CustomAdapter(BaseAdapter):
    def __init__(self, root, config):
        super().__init__(root, config)
        self.adapter_id = str(config.get("adapter_id", ""))
        self.label = str(config.get("label", self.adapter_id))
        self.kind = "custom"

    def detect(self) -> dict:
        return {"detected": True, "valid": True, "detail": "registered custom adapter"}

    def capabilities(self) -> list[str]:
        return list(self.config.get("capabilities", ["contract_only"]))

    def health(self, probe: bool = False) -> dict:
        out = super().health(probe)
        out["healthy"] = True
        out["detail"] = "registered custom adapter"
        return out


def _write_skill_md(base: pathlib.Path, skill: dict, adapter_id: str) -> dict:
    name = str(skill.get("name") or "")
    if not valid_id(name):
        raise ContractError("invalid_skill_name", "skill name is not safe for export")
    description = str(skill.get("description") or "").replace("\n", " ").strip()
    body = str(skill.get("body_md") or "")
    target_dir = base / name
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "SKILL.md"
    content = (
        "---\n"
        f"name: {name}\n"
        f"description: {json.dumps(description, ensure_ascii=False)}\n"
        f"version: {int(skill.get('version', 1))}\n"
        f"source: paiesta-skillbook\n"
        "---\n\n"
        f"{body.rstrip()}\n"
    )
    temp = target.with_suffix(".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(target)
    return {
        "adapter_id": adapter_id,
        "skill_id": skill.get("id"),
        "name": name,
        "version": skill.get("version"),
        "path": str(target),
        "format": "SKILL.md",
    }


def _export_generic(skill: dict) -> dict:
    base = _data_dir() / "skill-exports" / "openai-compatible"
    base.mkdir(parents=True, exist_ok=True)
    target = base / (str(skill.get("name") or "skill") + ".json")
    payload = {
        "format": "paiesta-skillbook-json-v1",
        "name": skill.get("name"),
        "version": skill.get("version"),
        "description": skill.get("description"),
        "body": skill.get("body_md"),
    }
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(target)
    return {
        "adapter_id": "openai-compatible",
        "skill_id": skill.get("id"),
        "name": skill.get("name"),
        "version": skill.get("version"),
        "path": str(target),
        "format": "paiesta-skillbook-json-v1",
    }


class AdapterRegistry:
    """Registration, health, connect/disconnect, capability reporting and export."""

    def __init__(self, root: pathlib.Path | None = None):
        self.root = pathlib.Path(root) if root else _root()
        self._builtins = {
            "opencode": OpenCodeAdapter(self.root),
            "openclaw": OpenClawAdapter(self.root),
            "openai-compatible": OpenAICompatibleAdapter(self.root),
        }

    def _adapters(self) -> dict[str, BaseAdapter]:
        adapters = dict(self._builtins)
        state = _load_state()
        for adapter_id, cfg in state.get("adapters", {}).items():
            if adapter_id in adapters:
                adapters[adapter_id].config = cfg
            elif cfg.get("custom"):
                adapters[adapter_id] = CustomAdapter(self.root, dict(cfg, adapter_id=adapter_id))
        return adapters

    def register_custom(self, adapter_id: str, label: str, capabilities=None, config=None) -> dict:
        if not valid_id(adapter_id) or adapter_id in self._builtins:
            raise ContractError("invalid_adapter_id", "adapter_id must be a new valid identifier")
        state = _load_state()
        state.setdefault("adapters", {})[adapter_id] = {
            "custom": True,
            "label": label,
            "capabilities": list(capabilities or ["contract_only"]),
            "config": config or {},
            "registered_utc": now_utc(),
        }
        _save_state(state)
        return self.list()[adapter_id]

    def list(self) -> dict[str, dict]:
        state = _load_state().get("adapters", {})
        out = {}
        for adapter_id, adapter in self._adapters().items():
            health = adapter.health(probe=False)
            entry = state.get(adapter_id, {})
            health["enabled"] = bool(entry.get("enabled", adapter_id != "openclaw"))
            health["connected"] = bool(entry.get("connected", False))
            health["managed"] = bool(entry.get("managed", False))
            out[adapter_id] = health
        return out

    def get(self, adapter_id: str) -> BaseAdapter:
        adapter = self._adapters().get(adapter_id)
        if adapter is None:
            raise ContractError("unknown_adapter", f"adapter {adapter_id!r} is not registered")
        return adapter

    def connect(self, adapter_id: str) -> dict:
        self.get(adapter_id)
        state = _load_state()
        entry = state.setdefault("adapters", {}).setdefault(adapter_id, {})
        entry.update(enabled=True, connected=True, managed=True, connected_utc=now_utc())
        _save_state(state)
        return self.list()[adapter_id]

    def disconnect(self, adapter_id: str) -> dict:
        self.get(adapter_id)
        state = _load_state()
        entry = state.setdefault("adapters", {}).setdefault(adapter_id, {})
        entry.update(enabled=False, connected=False, managed=True, disconnected_utc=now_utc())
        _save_state(state)
        return self.list()[adapter_id]

    def health(self, adapter_id: str, probe: bool = False) -> dict:
        return self.get(adapter_id).health(probe=probe)

    def diagnostics(self) -> dict:
        return {
            "adapters": self.list(),
            "core_requires_specific_client": False,
            "checked_utc": now_utc(),
        }

    def export_skill(self, skill: dict, adapter_id: str) -> dict:
        if adapter_id == "openai-compatible":
            return _export_generic(skill)
        return self.get(adapter_id).export_skill(skill)


def list_adapters(root: pathlib.Path | None = None) -> dict:
    return AdapterRegistry(root).list()
