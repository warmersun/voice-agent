from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_KANBAN_OPS_CONFIG = BASE_DIR / "agent-kanban-ops.toml"
SESSION_ENV_PATH = BASE_DIR / ".kanban-ops-session.env"
DEFAULT_VOICE_OPS_ROOM_NAME = "kanban-ops-demo"
_SKILL_SCRIPTS = (
    BASE_DIR / "integrations" / "hermes" / "voice-kanban-human-gate" / "scripts"
)


def _resolve_config_path(config_path: Path | None = None) -> Path:
    raw = config_path
    if raw is None:
        raw = Path(os.getenv("AGENT_CONFIG", str(DEFAULT_KANBAN_OPS_CONFIG)))
    path = raw.expanduser()
    if not path.is_absolute():
        path = (BASE_DIR / path).resolve()
    else:
        path = path.resolve()
    return path


def voice_session_room_from_config(config_path: Path | None = None) -> str:
    path = _resolve_config_path(config_path)
    if not path.is_file():
        return DEFAULT_VOICE_OPS_ROOM_NAME

    with path.open("rb") as handle:
        data = tomllib.load(handle)
    if not isinstance(data, dict):
        return DEFAULT_VOICE_OPS_ROOM_NAME

    voice_session = data.get("voice_session")
    if not isinstance(voice_session, dict):
        return DEFAULT_VOICE_OPS_ROOM_NAME

    room_name = voice_session.get("room_name")
    if not isinstance(room_name, str) or not room_name.strip():
        return DEFAULT_VOICE_OPS_ROOM_NAME
    return room_name.strip()


def parse_session_env_file(path: Path | None = None) -> dict[str, str]:
    target = path or SESSION_ENV_PATH
    if not target.is_file():
        return {}

    values: dict[str, str] = {}
    for line in target.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def write_session_env(config_path: Path | None = None) -> Path:
    """Write runtime session env for CLI/skill after start-kanban-ops.sh."""
    path = _resolve_config_path(config_path)
    room_name = voice_session_room_from_config(path)
    content = (
        "# Written by start-kanban-ops.sh — active Kanban ops voice session\n"
        f"VOICE_OPS_ROOM_NAME={room_name}\n"
        f"VOICE_REPO={BASE_DIR}\n"
        f"AGENT_CONFIG={path.name}\n"
    )
    SESSION_ENV_PATH.write_text(content, encoding="utf-8")
    return SESSION_ENV_PATH


def clear_session_env() -> None:
    if SESSION_ENV_PATH.is_file():
        SESSION_ENV_PATH.unlink()


def _resolve_via_skill_client(*, override: str | None = None) -> str | None:
    if not _SKILL_SCRIPTS.is_dir():
        return None

    scripts_path = str(_SKILL_SCRIPTS)
    if scripts_path not in sys.path:
        sys.path.insert(0, scripts_path)

    os.environ.setdefault("VOICE_REPO", str(BASE_DIR))

    from voice_gate_client import resolve_voice_ops_room_name as resolve_portable

    return resolve_portable(
        override=override,
        script_path=_SKILL_SCRIPTS / "request_voice_session.py",
    )


def resolve_voice_ops_room_name(*, override: str | None = None) -> str:
    resolved = _resolve_via_skill_client(override=override)
    if resolved:
        return resolved

    if override and override.strip():
        return override.strip()

    from_env = os.getenv("VOICE_OPS_ROOM_NAME", "").strip()
    if from_env:
        return from_env

    from_file = parse_session_env_file().get("VOICE_OPS_ROOM_NAME", "").strip()
    if from_file:
        return from_file

    return voice_session_room_from_config()
