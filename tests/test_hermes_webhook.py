from __future__ import annotations

import json

import pytest

from hermes_webhook import (
    build_create_slide_payload,
    build_kanban_human_gate_payload,
    build_slide_created_payload,
    kanban_human_gate_callback_url,
    parse_kanban_human_gate_event,
    parse_slide_created_event,
    post_create_slide_event,
    post_kanban_human_gate_callback,
    post_slide_created_callback,
    sign_payload,
    verify_payload,
)


def test_build_create_slide_payload_includes_session_and_callback() -> None:
    payload = build_create_slide_payload(
        "sparta-and-athens",
        "Persian Empire extent",
        "Learner asked how big Persia was; branch from slide 01.",
        room_name="grok-voice-room-abc123",
        callback_url="http://localhost:8000/webhooks/slide-created",
    )
    assert payload["event_type"] == "create-slide"
    assert payload["session"] == {"room_name": "grok-voice-room-abc123"}
    assert payload["callback"] == {"url": "http://localhost:8000/webhooks/slide-created"}
    assert payload["lesson"] == {"slug": "sparta-and-athens"}
    assert payload["slide"] == {
        "topic": "Persian Empire extent",
        "instructions": "Learner asked how big Persia was; branch from slide 01.",
    }


def test_sign_and_verify_round_trip() -> None:
    body = json.dumps(
        {"event_type": "slide-created", "slide": {"path": "03-slide-test"}}
    )
    secret = "test-secret"
    signature = sign_payload(secret, body)
    assert len(signature) == 64
    assert verify_payload(secret, body, signature)
    assert not verify_payload(secret, body, "bad-signature")
    assert not verify_payload(secret, body, None)


def test_sign_payload_known_vector() -> None:
    body = '{"event_type":"create-slide"}'
    assert (
        sign_payload("my-secret", body)
        == "979ee6a9772a15163fe7039f2a191ed167cd8a4cfd28d205cc3fe2c89e8eeb15"
    )


def test_parse_slide_created_event_valid() -> None:
    event = parse_slide_created_event(
        {
            "event_type": "slide-created",
            "session": {"room_name": "room-1"},
            "lesson": {"slug": "sparta-and-athens"},
            "slide": {
                "path": "03-slide-persian-empire",
                "topic": "Persian Empire extent",
            },
        }
    )
    assert event == {
        "room_name": "room-1",
        "lesson_slug": "sparta-and-athens",
        "slide_path": "03-slide-persian-empire",
        "slide_topic": "Persian Empire extent",
    }


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"event_type": "wrong"}, "event_type must be 'slide-created'"),
        (
            {"event_type": "slide-created", "session": {}, "lesson": {}, "slide": {}},
            "session.room_name is required",
        ),
        (
            {
                "event_type": "slide-created",
                "session": {"room_name": "room-1"},
                "lesson": {},
                "slide": {},
            },
            "lesson.slug is required",
        ),
        (
            {
                "event_type": "slide-created",
                "session": {"room_name": "room-1"},
                "lesson": {"slug": "sparta-and-athens"},
                "slide": {},
            },
            "slide.path is required",
        ),
        (
            {
                "event_type": "slide-created",
                "session": {"room_name": "room-1"},
                "lesson": {"slug": "sparta-and-athens"},
                "slide": {"path": "03-slide-test"},
            },
            "slide.topic is required",
        ),
    ],
)
def test_parse_slide_created_event_invalid(payload: dict, expected: str) -> None:
    with pytest.raises(ValueError, match=expected):
        parse_slide_created_event(payload)


def test_build_slide_created_payload() -> None:
    payload = build_slide_created_payload(
        room_name="room-1",
        lesson_slug="sparta-and-athens",
        slide_path="03-slide-persian-empire",
        slide_topic="Persian Empire extent",
    )
    assert payload["event_type"] == "slide-created"
    assert payload["session"] == {"room_name": "room-1"}
    assert payload["lesson"] == {"slug": "sparta-and-athens"}
    assert payload["slide"] == {
        "path": "03-slide-persian-empire",
        "topic": "Persian Empire extent",
    }


def test_post_slide_created_callback_missing_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("INBOUND_WEBHOOK_SECRET", raising=False)
    result = post_slide_created_callback(
        callback_url="http://localhost:8000/webhooks/slide-created",
        room_name="room-1",
        lesson_slug="sparta-and-athens",
        slide_path="03-slide-test",
        slide_topic="Test topic",
    )
    assert result["status"] == "error"
    assert "INBOUND_WEBHOOK_SECRET" in result["error"]


def test_post_create_slide_event_missing_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WEBHOOK_URL", raising=False)
    monkeypatch.delenv("WEBHOOK_SECRET", raising=False)
    result = post_create_slide_event(
        "sparta-and-athens",
        "Topic",
        "Instructions",
        room_name="room-1",
    )
    assert result["status"] == "error"
    assert "WEBHOOK_URL" in result["error"]


def test_build_kanban_human_gate_payload_minimal() -> None:
    payload = build_kanban_human_gate_payload(
        room_name="kanban-ops-demo",
        board="mkt-automation-everywhere",
        task_id="t_44f2bd9f",
    )
    assert payload["event_type"] == "kanban-human-gate"
    assert payload["session"] == {"room_name": "kanban-ops-demo"}
    assert payload["kanban"] == {
        "board": "mkt-automation-everywhere",
        "task_id": "t_44f2bd9f",
    }
    assert "context" not in payload


def test_build_kanban_human_gate_payload_with_context() -> None:
    payload = build_kanban_human_gate_payload(
        room_name="room-1",
        board="board-1",
        task_id="t_abc123",
        summary="Approve outreach draft.",
        requester="daily-operations-bridge",
    )
    assert payload["context"] == {
        "summary": "Approve outreach draft.",
        "requester": "daily-operations-bridge",
    }


def test_kanban_human_gate_callback_url_default() -> None:
    assert kanban_human_gate_callback_url() == (
        "http://localhost:8000/webhooks/kanban-human-gate"
    )


def test_parse_kanban_human_gate_event_valid() -> None:
    event = parse_kanban_human_gate_event(
        {
            "event_type": "kanban-human-gate",
            "session": {"room_name": "room-1"},
            "kanban": {
                "board": "mkt-automation-everywhere",
                "task_id": "t_44f2bd9f",
            },
            "context": {
                "summary": "Need copy approval.",
                "requester": "ops-bridge",
            },
        }
    )
    assert event == {
        "room_name": "room-1",
        "board": "mkt-automation-everywhere",
        "task_id": "t_44f2bd9f",
        "summary": "Need copy approval.",
        "requester": "ops-bridge",
    }


@pytest.mark.parametrize(
    "payload,expected",
    [
        ({"event_type": "wrong"}, "event_type must be 'kanban-human-gate'"),
        (
            {"event_type": "kanban-human-gate", "session": {}, "kanban": {}},
            "session.room_name is required",
        ),
        (
            {
                "event_type": "kanban-human-gate",
                "session": {"room_name": "room-1"},
                "kanban": {},
            },
            "kanban.board is required",
        ),
        (
            {
                "event_type": "kanban-human-gate",
                "session": {"room_name": "room-1"},
                "kanban": {"board": "board-1"},
            },
            "kanban.task_id is required",
        ),
    ],
)
def test_parse_kanban_human_gate_event_invalid(payload: dict, expected: str) -> None:
    with pytest.raises(ValueError, match=expected):
        parse_kanban_human_gate_event(payload)


def test_post_kanban_human_gate_callback_missing_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("INBOUND_WEBHOOK_SECRET", raising=False)
    result = post_kanban_human_gate_callback(
        callback_url="http://localhost:8000/webhooks/kanban-human-gate",
        room_name="room-1",
        board="board-1",
        task_id="t_abc123",
    )
    assert result["status"] == "error"
    assert "INBOUND_WEBHOOK_SECRET" in result["error"]
