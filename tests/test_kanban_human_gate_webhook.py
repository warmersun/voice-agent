from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from hermes_webhook import build_kanban_human_gate_payload, sign_payload


@pytest.fixture
def webhook_secret(monkeypatch: pytest.MonkeyPatch) -> str:
    secret = "test-inbound-secret"
    monkeypatch.setenv("INBOUND_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "secret")
    return secret


def _signed_body(payload: dict, secret: str) -> tuple[bytes, str]:
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    return body.encode("utf-8"), sign_payload(secret, body)


def test_kanban_human_gate_webhook_rejects_bad_signature(
    webhook_secret: str,
) -> None:
    with patch("token_server.bootstrap_agent_config"):
        import token_server

        client = TestClient(token_server.app)
        payload = build_kanban_human_gate_payload(
            room_name="room-1",
            board="board-1",
            task_id="t_abc123",
        )
        body_bytes, _ = _signed_body(payload, webhook_secret)
        response = client.post(
            "/webhooks/kanban-human-gate",
            content=body_bytes,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Signature": "bad-signature",
            },
        )
        assert response.status_code == 401


def test_kanban_human_gate_webhook_sends_agent_event(
    webhook_secret: str,
) -> None:
    with patch("token_server.bootstrap_agent_config"):
        import token_server

        client = TestClient(token_server.app)
        payload = build_kanban_human_gate_payload(
            room_name="kanban-ops-room",
            board="mkt-automation-everywhere",
            task_id="t_44f2bd9f",
            summary="Approve copy.",
            requester="ops-bridge",
        )
        body_bytes, signature = _signed_body(payload, webhook_secret)

        mock_lkapi = MagicMock()
        mock_lkapi.room.send_data = AsyncMock()
        mock_cm = MagicMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_lkapi)
        mock_cm.__aexit__ = AsyncMock(return_value=False)

        with patch("token_server.api.LiveKitAPI", return_value=mock_cm):
            response = client.post(
                "/webhooks/kanban-human-gate",
                content=body_bytes,
                headers={
                    "Content-Type": "application/json",
                    "X-Webhook-Signature": signature,
                },
            )

        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "board": "mkt-automation-everywhere",
            "task_id": "t_44f2bd9f",
        }
        mock_lkapi.room.send_data.assert_awaited_once()
        request = mock_lkapi.room.send_data.await_args.args[0]
        agent_message = json.loads(request.data.decode("utf-8"))
        assert agent_message["type"] == "kanban.session.start"
        assert agent_message["payload"]["board"] == "mkt-automation-everywhere"
        assert agent_message["payload"]["task_id"] == "t_44f2bd9f"
        assert request.topic == "agent.event"
