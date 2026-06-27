from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

SKILL_ROOT = (
    Path(__file__).resolve().parents[1]
    / "integrations/hermes/voice-kanban-human-gate"
)
SKILL_SCRIPTS = SKILL_ROOT / "scripts"


def _load_voice_gate_client():
    path = SKILL_SCRIPTS / "voice_gate_client.py"
    spec = importlib.util.spec_from_file_location("voice_gate_client", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def client():
    return _load_voice_gate_client()


def test_resolve_from_skill_voice_session_toml(
    client, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    skill_dir = tmp_path / "installed-skill"
    scripts = skill_dir / "scripts"
    scripts.mkdir(parents=True)
    (skill_dir / "voice-session.toml").write_text(
        '[voice_session]\nroom_name = "portable-room"\n',
        encoding="utf-8",
    )
    monkeypatch.delenv("VOICE_OPS_ROOM_NAME", raising=False)
    monkeypatch.delenv("VOICE_REPO", raising=False)

    room = client.resolve_voice_ops_room_name(
        script_path=scripts / "request_voice_session.py"
    )
    assert room == "portable-room"


def test_resolve_from_voice_repo_session_env(
    client, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    skill_dir = tmp_path / "skill"
    scripts = skill_dir / "scripts"
    scripts.mkdir(parents=True)
    (skill_dir / "voice-session.toml").write_text(
        '[voice_session]\nroom_name = "toml-room"\n',
        encoding="utf-8",
    )

    voice_repo = tmp_path / "voice"
    voice_repo.mkdir()
    (voice_repo / ".kanban-ops-session.env").write_text(
        "VOICE_OPS_ROOM_NAME=live-session-room\n",
        encoding="utf-8",
    )

    monkeypatch.delenv("VOICE_OPS_ROOM_NAME", raising=False)
    monkeypatch.setenv("VOICE_REPO", str(voice_repo))

    room = client.resolve_voice_ops_room_name(
        script_path=scripts / "request_voice_session.py"
    )
    assert room == "live-session-room"


def test_resolve_env_overrides_toml(
    client, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    skill_dir = tmp_path / "skill"
    scripts = skill_dir / "scripts"
    scripts.mkdir(parents=True)
    (skill_dir / "voice-session.toml").write_text(
        '[voice_session]\nroom_name = "toml-room"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("VOICE_OPS_ROOM_NAME", "env-room")
    monkeypatch.delenv("VOICE_REPO", raising=False)

    room = client.resolve_voice_ops_room_name(
        script_path=scripts / "request_voice_session.py"
    )
    assert room == "env-room"


def test_post_missing_secret(client) -> None:
    result = client.post_kanban_human_gate_callback(
        callback_url="http://localhost:8000/webhooks/kanban-human-gate",
        room_name="room-1",
        board="board-1",
        task_id="t_abc123",
        secret="",
    )
    assert result["status"] == "error"
    assert "INBOUND_WEBHOOK_SECRET" in result["error"]
