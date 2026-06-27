from __future__ import annotations

from pathlib import Path

import pytest

from kanban_ops_config import (
    SESSION_ENV_PATH,
    clear_session_env,
    parse_session_env_file,
    resolve_voice_ops_room_name,
    voice_session_room_from_config,
    write_session_env,
)


def test_voice_session_room_from_config() -> None:
    assert voice_session_room_from_config(Path("agent-kanban-ops.toml")) == (
        "kanban-ops-demo"
    )


def test_write_and_resolve_session_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    session_file = tmp_path / ".kanban-ops-session.env"
    monkeypatch.setattr("kanban_ops_config.SESSION_ENV_PATH", session_file)
    monkeypatch.delenv("VOICE_OPS_ROOM_NAME", raising=False)

    write_session_env(Path("agent-kanban-ops.toml"))
    assert session_file.is_file()
    parsed = parse_session_env_file(session_file)
    assert parsed["VOICE_OPS_ROOM_NAME"] == "kanban-ops-demo"
    assert "VOICE_REPO=" in session_file.read_text(encoding="utf-8")
    assert resolve_voice_ops_room_name() == "kanban-ops-demo"


def test_resolve_voice_ops_room_name_override_and_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "kanban_ops_config.SESSION_ENV_PATH", tmp_path / "missing.env"
    )
    monkeypatch.delenv("VOICE_OPS_ROOM_NAME", raising=False)

    assert resolve_voice_ops_room_name(override="cli-room") == "cli-room"

    monkeypatch.setenv("VOICE_OPS_ROOM_NAME", "env-room")
    assert resolve_voice_ops_room_name() == "env-room"


def test_clear_session_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    session_file = tmp_path / ".kanban-ops-session.env"
    session_file.write_text("VOICE_OPS_ROOM_NAME=test\n", encoding="utf-8")
    monkeypatch.setattr("kanban_ops_config.SESSION_ENV_PATH", session_file)

    clear_session_env()
    assert not session_file.exists()
