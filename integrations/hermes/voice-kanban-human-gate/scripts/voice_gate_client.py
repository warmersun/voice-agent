"""Portable client for Kanban ops voice human-gate webhooks (stdlib only)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_VOICE_OPS_ROOM_NAME = "kanban-ops-demo"


def skill_root(script_path: Path | None = None) -> Path:
    """Skill root directory (parent of scripts/)."""
    scripts_dir = (script_path or Path(__file__)).resolve().parent
    return scripts_dir.parent


def voice_repo_root() -> Path | None:
    raw = os.getenv("VOICE_REPO", "").strip()
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def find_voice_repo_from_skill(skill_dir: Path) -> Path | None:
    for parent in skill_dir.parents:
        if (parent / "hermes_webhook.py").is_file():
            return parent
    return None


def parse_dotenv_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}

    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def room_name_from_toml(path: Path) -> str | None:
    if not path.is_file():
        return None
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    if not isinstance(data, dict):
        return None
    voice_session = data.get("voice_session")
    if not isinstance(voice_session, dict):
        return None
    room_name = voice_session.get("room_name")
    if not isinstance(room_name, str) or not room_name.strip():
        return None
    return room_name.strip()


def session_env_candidates(skill_dir: Path) -> list[Path]:
    candidates: list[Path] = []
    repo = voice_repo_root()
    if repo is not None:
        candidates.append(repo / ".kanban-ops-session.env")

    monorepo_repo = find_voice_repo_from_skill(skill_dir)
    if monorepo_repo is not None:
        session_path = monorepo_repo / ".kanban-ops-session.env"
        if session_path not in candidates:
            candidates.append(session_path)

    local_session = skill_dir / ".kanban-ops-session.env"
    if local_session not in candidates:
        candidates.append(local_session)
    return candidates


def config_candidates(skill_dir: Path) -> list[Path]:
    candidates: list[Path] = [skill_dir / "voice-session.toml"]

    repo = voice_repo_root()
    if repo is not None:
        candidates.append(repo / "agent-kanban-ops.toml")

    monorepo_repo = find_voice_repo_from_skill(skill_dir)
    if monorepo_repo is not None:
        config_path = monorepo_repo / "agent-kanban-ops.toml"
        if config_path not in candidates:
            candidates.append(config_path)
    return candidates


def resolve_voice_ops_room_name(
    *,
    override: str | None = None,
    script_path: Path | None = None,
) -> str:
    if override and override.strip():
        return override.strip()

    from_env = os.getenv("VOICE_OPS_ROOM_NAME", "").strip()
    if from_env:
        return from_env

    root = skill_root(script_path)
    for path in session_env_candidates(root):
        room = parse_dotenv_file(path).get("VOICE_OPS_ROOM_NAME", "").strip()
        if room:
            return room

    for path in config_candidates(root):
        room = room_name_from_toml(path)
        if room:
            return room

    return DEFAULT_VOICE_OPS_ROOM_NAME


def kanban_human_gate_callback_url(base_url: str | None = None) -> str:
    base = (base_url or os.getenv("VOICE_APP_BASE_URL") or "http://localhost:8000").rstrip(
        "/"
    )
    return f"{base}/webhooks/kanban-human-gate"


def build_kanban_human_gate_payload(
    *,
    room_name: str,
    board: str,
    task_id: str,
    summary: str = "",
    requester: str = "",
) -> dict[str, Any]:
    context: dict[str, str] = {}
    if summary.strip():
        context["summary"] = summary.strip()
    if requester.strip():
        context["requester"] = requester.strip()
    payload: dict[str, Any] = {
        "event_type": "kanban-human-gate",
        "session": {"room_name": room_name},
        "kanban": {"board": board, "task_id": task_id},
    }
    if context:
        payload["context"] = context
    return payload


def sign_payload(secret: str, body: str) -> str:
    return hmac.new(
        secret.encode(),
        body.encode(),
        hashlib.sha256,
    ).hexdigest()


def post_webhook_event(
    *,
    url: str,
    secret: str,
    event_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    body_obj = {**payload, "event_type": event_type}
    body = json.dumps(body_obj, separators=(",", ":"), ensure_ascii=False)
    signature = sign_payload(secret, body)
    req = urllib.request.Request(
        url,
        data=body.encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Signature": signature,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            response_body = resp.read().decode("utf-8")
            return {
                "status": "ok",
                "http_status": resp.status,
                "event_type": event_type,
                "response": response_body,
            }
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        return {
            "status": "error",
            "http_status": exc.code,
            "event_type": event_type,
            "error": detail or exc.reason,
        }
    except urllib.error.URLError as exc:
        return {
            "status": "error",
            "http_status": None,
            "event_type": event_type,
            "error": str(exc.reason),
        }


def post_kanban_human_gate_callback(
    *,
    callback_url: str,
    room_name: str,
    board: str,
    task_id: str,
    summary: str = "",
    requester: str = "",
    secret: str | None = None,
) -> dict[str, Any]:
    callback_secret = (secret or os.getenv("INBOUND_WEBHOOK_SECRET", "")).strip()
    if not callback_secret:
        return {
            "status": "error",
            "error": "INBOUND_WEBHOOK_SECRET is not configured.",
        }

    payload = build_kanban_human_gate_payload(
        room_name=room_name,
        board=board,
        task_id=task_id,
        summary=summary,
        requester=requester,
    )
    return post_webhook_event(
        url=callback_url,
        secret=callback_secret,
        event_type="kanban-human-gate",
        payload={k: v for k, v in payload.items() if k != "event_type"},
    )
