"""Versioned, client-neutral contracts shared by every Paiesta adapter.

The contract describes capabilities and events. It deliberately does not
mirror one agent shell's internal API.
"""
from __future__ import annotations

import datetime
import re
import uuid

CONTRACT_VERSION = "1.0"
SUPPORTED_CONTRACT_VERSIONS = ("1.0",)
EVENT_SCHEMA_VERSION = "1.0"

EVENT_TYPES = (
    "user_request",
    "assistant_turn",
    "tool_request",
    "tool_result",
    "task_completed",
    "task_failed",
    "task_cancelled",
)

ERROR_CATEGORIES = ("recoverable", "permanent", "uncertain")
TOOL_PROFILES = ("memory-documents", "search", "scheduler", "agent", "full")

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class ContractError(ValueError):
    """A bounded, client-readable contract violation."""

    def __init__(self, code: str, message: str, category: str = "permanent", details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.category = category if category in ERROR_CATEGORIES else "permanent"
        self.details = details or {}

    def as_dict(self) -> dict:
        return standard_error(self.code, self.category, self.message, self.details)


def now_utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def valid_id(value: str) -> bool:
    return isinstance(value, str) and bool(_ID_RE.match(value))


def standard_error(code: str, category: str, message: str, details=None, retryable=None) -> dict:
    category = category if category in ERROR_CATEGORIES else "permanent"
    if retryable is None:
        retryable = category == "recoverable"
    return {
        "ok": False,
        "error": {
            "code": str(code),
            "category": category,
            "message": str(message),
            "retryable": bool(retryable),
            "details": details or {},
        },
    }


def negotiate(contract_version: str, capabilities=None) -> dict:
    """Negotiate a client contract version and report unsupported versions clearly."""
    capabilities = capabilities or {}
    if contract_version not in SUPPORTED_CONTRACT_VERSIONS:
        raise ContractError(
            "unsupported_contract_version",
            f"Unsupported client contract version {contract_version!r}; "
            f"supported versions: {', '.join(SUPPORTED_CONTRACT_VERSIONS)}",
            details={"requested": contract_version, "supported": list(SUPPORTED_CONTRACT_VERSIONS)},
        )
    if not isinstance(capabilities, dict):
        raise ContractError("invalid_capabilities", "capabilities must be an object")
    return {
        "contract_version": CONTRACT_VERSION,
        "supported_contract_versions": list(SUPPORTED_CONTRACT_VERSIONS),
        "accepted_capabilities": sorted(str(k) for k in capabilities),
        "negotiated_utc": now_utc(),
    }


def client_integration_contract() -> dict:
    return {
        "contract": "paiesta-client-integration",
        "version": CONTRACT_VERSION,
        "transport": {
            "core_api": "loopback HTTP/JSON",
            "default_bind": "127.0.0.1:8892",
            "authentication": "Bearer token from data/core-token; health is unauthenticated",
        },
        "identity": {
            "client_id": "stable identifier chosen by the client or adapter",
            "adapter_id": "opencode | openclaw | openai-compatible | custom",
            "session_id": "Core-issued session identifier",
        },
        "capabilities": [
            "contract_negotiation",
            "session_context",
            "tool_discovery",
            "tool_invocation",
            "event_ingestion",
            "task_continuity",
            "adapter_diagnostics",
            "cancellation",
            "approvals",
            "context_assembly",
            "durable_worker",
        ],
        "endpoints": {
            "health": "GET /health",
            "contract": "GET /v1/contract",
            "clients_register": "POST /v1/clients/register",
            "sessions_create": "POST /v1/sessions",
            "session_get": "GET /v1/sessions/{session_id}",
            "session_close": "DELETE /v1/sessions/{session_id}",
            "tools_discover": "GET /v1/tools?session_id=...",
            "tools_call": "POST /v1/tools/call",
            "tools_cancel": "POST /v1/tools/cancel and POST /v1/operations/{operation_id}/cancel",
            "events_ingest": "POST /v1/events",
            "context_assemble": "POST /v1/context/assemble",
            "approvals": "GET /v1/approvals and POST /v1/approvals/{approval_id}/decision",
            "tasks": "GET|POST /v1/tasks and /v1/tasks/{task_id}/...",
            "adapters": "GET /v1/adapters and POST /v1/adapters/{adapter_id}/{connect|disconnect|health}",
            "model_hub": "GET /v1/models, /v1/models/hardware, /v1/models/storage, /v1/models/search, /v1/models/repository; POST /v1/models/import; GET|POST /v1/models/downloads",
            "mind_status": "GET /v1/mind/status",
            "native_chat": "GET /v1/chat/runtime; GET|POST /v1/chat/conversations; GET /v1/chat/conversations/{id}; POST /v1/chat/conversations/{id}/{send|cancel}",
            "modules": "GET /v1/modules",
        },
        "errors": {
            "categories": list(ERROR_CATEGORIES),
            "shape": {
                "ok": False,
                "error": {
                    "code": "bounded machine code",
                    "category": "recoverable | permanent | uncertain",
                    "message": "human-readable message",
                    "retryable": "boolean; uncertain outcomes are never blindly retryable",
                    "details": "object",
                },
            },
        },
        "event_schema": agent_event_schema(),
        "session_context": session_context_contract(),
    }


def session_context_contract() -> dict:
    return {
        "version": CONTRACT_VERSION,
        "tool_profile": {
            "type": "string",
            "allowed": list(TOOL_PROFILES),
            "default": "memory-documents",
        },
        "memory": {
            "recall_k_max": 5,
            "recall_budget_tokens_max": 600,
            "automatic_recall_per_turn": 1,
        },
        "policy": {
            "permissions": ["read", "write", "network"],
            "approval_required_for": ["side_effects", "external_submission"],
            "approval_enforcement": "set session policy require_approval=true (or list "
                                    "side_effects) to require a recorded approval before high-impact tools run",
            "least_privilege": True,
        },
        "task_continuity": {
            "durable": True,
            "uncertain_retry": "blocked_until_inspected",
        },
    }


def agent_event_schema() -> dict:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "paiesta:agent-event:1.0",
        "title": "Paiesta client-neutral Agent Event",
        "type": "object",
        "additionalProperties": False,
        "required": [
            "schema_version",
            "event_id",
            "event_type",
            "occurred_utc",
            "client",
            "session_id",
            "correlation_id",
            "payload",
        ],
        "properties": {
            "schema_version": {"const": EVENT_SCHEMA_VERSION},
            "event_id": {"type": "string", "minLength": 1, "maxLength": 128},
            "event_type": {"type": "string", "enum": list(EVENT_TYPES)},
            "occurred_utc": {"type": "string", "format": "date-time"},
            "client": {
                "type": "object",
                "additionalProperties": False,
                "required": ["client_id", "adapter_id"],
                "properties": {
                    "client_id": {"type": "string", "minLength": 1, "maxLength": 128},
                    "adapter_id": {"type": "string", "minLength": 1, "maxLength": 64},
                    "name": {"type": "string", "maxLength": 128},
                    "version": {"type": "string", "maxLength": 64},
                },
            },
            "session_id": {"type": "string", "minLength": 1, "maxLength": 128},
            "correlation_id": {"type": "string", "minLength": 1, "maxLength": 128},
            "task_id": {"type": ["string", "null"], "maxLength": 128},
            "payload": {
                "type": "object",
                "description": "Portable task facts only: text, tool, digest, outcome, error.",
                "additionalProperties": True,
            },
            "metadata": {
                "type": "object",
                "description": "Client-specific metadata; never required for Core learning.",
                "additionalProperties": True,
            },
        },
    }


def validate_agent_event(event: dict) -> dict:
    if not isinstance(event, dict):
        raise ContractError("invalid_event", "event must be a JSON object")
    allowed = {
        "schema_version", "event_id", "event_type", "occurred_utc", "client",
        "session_id", "correlation_id", "task_id", "payload", "metadata",
    }
    extra = set(event) - allowed
    if extra:
        raise ContractError("invalid_event", f"unknown event fields: {sorted(extra)}")
    required = {
        "schema_version", "event_id", "event_type", "occurred_utc", "client",
        "session_id", "correlation_id", "payload",
    }
    missing = required - set(event)
    if missing:
        raise ContractError("invalid_event", f"missing event fields: {sorted(missing)}")
    if event["schema_version"] != EVENT_SCHEMA_VERSION:
        raise ContractError(
            "unsupported_event_schema",
            f"unsupported event schema {event['schema_version']!r}",
            details={"supported": EVENT_SCHEMA_VERSION},
        )
    if event["event_type"] not in EVENT_TYPES:
        raise ContractError("invalid_event", f"unknown event_type {event['event_type']!r}")
    for field in ("event_id", "session_id", "correlation_id"):
        if not valid_id(event[field]):
            raise ContractError("invalid_event", f"{field} is not a valid identifier")
    client = event["client"]
    if not isinstance(client, dict) or not valid_id(client.get("client_id", "")) or not valid_id(
            client.get("adapter_id", "")):
        raise ContractError("invalid_event", "client.client_id and client.adapter_id are required")
    if not isinstance(event["payload"], dict):
        raise ContractError("invalid_event", "payload must be an object")
    if "metadata" in event and not isinstance(event["metadata"], dict):
        raise ContractError("invalid_event", "metadata must be an object")
    try:
        datetime.datetime.fromisoformat(str(event["occurred_utc"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractError("invalid_event", "occurred_utc must be ISO-8601") from exc
    return event


def new_id(prefix: str = "") -> str:
    value = uuid.uuid4().hex
    return f"{prefix}{value}" if prefix else value
