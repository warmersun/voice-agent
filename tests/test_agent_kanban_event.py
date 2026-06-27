from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agent_config import load_agent_config


@pytest.fixture
def kanban_config():
    return load_agent_config(Path("agent-kanban-ops.toml"))


@pytest.fixture
def request_voice_session_module():
    script = (
        Path(__file__).resolve().parents[1]
        / "integrations/hermes/voice-kanban-human-gate/scripts/request_voice_session.py"
    )
    spec = importlib.util.spec_from_file_location("request_voice_session", script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_request_voice_session_resolves_room_from_session_env(
    request_voice_session_module, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("INBOUND_WEBHOOK_SECRET", "secret")
    voice_repo = tmp_path / "voice"
    voice_repo.mkdir()
    (voice_repo / ".kanban-ops-session.env").write_text(
        "VOICE_OPS_ROOM_NAME=session-room\n", encoding="utf-8"
    )
    monkeypatch.setenv("VOICE_REPO", str(voice_repo))
    monkeypatch.delenv("VOICE_OPS_ROOM_NAME", raising=False)

    with patch.object(
        request_voice_session_module,
        "post_kanban_human_gate_callback",
        return_value={"status": "ok", "http_status": 200},
    ) as mock_post:
        exit_code = request_voice_session_module.main(
            [
                "--board",
                "board-1",
                "--task-id",
                "t_abc123",
            ]
        )

    assert exit_code == 0
    mock_post.assert_called_once()
    assert mock_post.call_args.kwargs["room_name"] == "session-room"


def test_request_voice_session_success(
    request_voice_session_module, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INBOUND_WEBHOOK_SECRET", "secret")

    with patch.object(
        request_voice_session_module,
        "post_kanban_human_gate_callback",
        return_value={"status": "ok", "http_status": 200},
    ):
        exit_code = request_voice_session_module.main(
            [
                "--room-name",
                "room-1",
                "--board",
                "board-1",
                "--task-id",
                "t_abc123",
                "--summary",
                "Need approval.",
            ]
        )

    assert exit_code == 0


def test_request_voice_session_failure(
    request_voice_session_module, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setenv("INBOUND_WEBHOOK_SECRET", "secret")

    with patch.object(
        request_voice_session_module,
        "post_kanban_human_gate_callback",
        return_value={"status": "error", "http_status": 404, "error": "not found"},
    ):
        exit_code = request_voice_session_module.main(
            [
                "--room-name",
                "room-1",
                "--board",
                "board-1",
                "--task-id",
                "t_abc123",
            ]
        )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert "error" in captured.err


def test_handle_kanban_session_start_loads_task_and_replies(kanban_config) -> None:
    async def run() -> None:
        from agent import GrokVoiceAssistant

        room = MagicMock()
        assistant = GrokVoiceAssistant(room, config=kanban_config)
        assistant.emit_ui_event = AsyncMock()
        assistant.update_chat_ctx = AsyncMock()

        mock_session = MagicMock()
        mock_session.generate_reply = AsyncMock()
        assistant.bind_session(mock_session)

        task_result = {
            "board": "mkt-automation-everywhere",
            "task_id": "t_44f2bd9f",
            "task": "human_step: approve copy",
        }

        with patch("agent.load_kanban_task", return_value=task_result):
            await assistant._handle_kanban_session_start(
                {
                    "board": "mkt-automation-everywhere",
                    "task_id": "t_44f2bd9f",
                    "summary": "Approve the draft.",
                    "requester": "ops-bridge",
                }
            )

        assistant.emit_ui_event.assert_awaited_once()
        assistant.update_chat_ctx.assert_awaited_once()
        mock_session.generate_reply.assert_awaited_once()

    asyncio.run(run())


def test_handle_kanban_session_start_ignores_without_kanban_tools() -> None:
    async def run() -> None:
        from agent import GrokVoiceAssistant

        room = MagicMock()
        config = load_agent_config(Path("agent.toml"))
        assistant = GrokVoiceAssistant(room, config=config)
        assistant.emit_ui_event = AsyncMock()
        assistant.update_chat_ctx = AsyncMock()

        with patch("agent.load_kanban_task") as mock_load:
            await assistant._handle_kanban_session_start(
                {"board": "board-1", "task_id": "t_abc123"}
            )

        mock_load.assert_not_called()
        assistant.emit_ui_event.assert_not_called()

    asyncio.run(run())


def test_show_markdown_file_emits_ui_event(kanban_config) -> None:
    async def run() -> None:
        from agent import GrokVoiceAssistant

        room = MagicMock()
        assistant = GrokVoiceAssistant(room, config=kanban_config)
        assistant.emit_ui_event = AsyncMock()

        display = {
            "path": "campaign/ops/contact-map.md",
            "title": "contact-map.md",
            "content": "# Map",
            "truncated": False,
            "chars": 5,
            "asset_base_path": "campaign/ops/contact-map.md",
        }

        with patch("agent.prepare_markdown_display", return_value=display):
            result = await assistant.show_markdown_file(MagicMock(), "campaign/ops/contact-map.md")

        assert result["displayed"] is True
        assert result["path"] == "campaign/ops/contact-map.md"
        assert result["preview"] == "# Map"
        assert assistant.emit_ui_event.await_count == 2
        assistant.emit_ui_event.assert_any_await(
            "ui.markdown_display",
            {
                "path": display["path"],
                "title": display["title"],
                "content": display["content"],
                "truncated": display["truncated"],
                "chars": display["chars"],
                "asset_base_path": display["asset_base_path"],
            },
        )

    asyncio.run(run())


def test_show_markdown_file_returns_error_without_emit(kanban_config) -> None:
    async def run() -> None:
        from agent import GrokVoiceAssistant
        from kanban_ops_tools import KanbanOpsError

        room = MagicMock()
        assistant = GrokVoiceAssistant(room, config=kanban_config)
        assistant.emit_ui_event = AsyncMock()

        with patch(
            "agent.prepare_markdown_display",
            side_effect=KanbanOpsError("File does not exist"),
        ):
            result = await assistant.show_markdown_file(MagicMock(), "missing.md")

        assert result == {"error": "File does not exist"}
        assistant.emit_ui_event.assert_not_called()

    asyncio.run(run())


def test_kanban_config_includes_show_markdown_file() -> None:
    config = load_agent_config(Path("agent-kanban-ops.toml"))
    assert "show_markdown_file" in config.function_tools
