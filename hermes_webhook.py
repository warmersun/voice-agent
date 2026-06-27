from __future__ import annotations

import hashlib
import hmac
import json
import os
import urllib.error
import urllib.request
import uuid
from typing import Any


def sign_payload(secret: str, body: str) -> str:
    return hmac.new(
        secret.encode(),
        body.encode(),
        hashlib.sha256,
    ).hexdigest()


def verify_payload(secret: str, body: str, signature: str | None) -> bool:
    if not signature:
        return False
    expected = sign_payload(secret, body)
    return hmac.compare_digest(expected, signature.strip())


def slide_created_callback_url(base_url: str | None = None) -> str:
    base = (base_url or os.getenv("VOICE_APP_BASE_URL") or "http://localhost:8000").rstrip(
        "/"
    )
    return f"{base}/webhooks/slide-created"


def kanban_human_gate_callback_url(base_url: str | None = None) -> str:
    base = (base_url or os.getenv("VOICE_APP_BASE_URL") or "http://localhost:8000").rstrip(
        "/"
    )
    return f"{base}/webhooks/kanban-human-gate"


def build_create_slide_payload(
    lesson_slug: str,
    topic: str,
    instructions: str,
    *,
    room_name: str,
    callback_url: str,
    event_type: str = "create-slide",
) -> dict[str, Any]:
    return {
        "event_type": event_type,
        "session": {"room_name": room_name},
        "callback": {"url": callback_url},
        "lesson": {"slug": lesson_slug},
        "slide": {"topic": topic, "instructions": instructions},
    }


def build_slide_created_payload(
    *,
    room_name: str,
    lesson_slug: str,
    slide_path: str,
    slide_topic: str,
) -> dict[str, Any]:
    return {
        "event_type": "slide-created",
        "session": {"room_name": room_name},
        "lesson": {"slug": lesson_slug},
        "slide": {"path": slide_path, "topic": slide_topic},
    }


def post_slide_created_callback(
    *,
    callback_url: str,
    room_name: str,
    lesson_slug: str,
    slide_path: str,
    slide_topic: str,
    secret: str | None = None,
) -> dict[str, Any]:
    callback_secret = (secret or os.getenv("INBOUND_WEBHOOK_SECRET", "")).strip()
    if not callback_secret:
        return {
            "status": "error",
            "error": "INBOUND_WEBHOOK_SECRET is not configured.",
        }

    payload = build_slide_created_payload(
        room_name=room_name,
        lesson_slug=lesson_slug,
        slide_path=slide_path,
        slide_topic=slide_topic,
    )
    return post_webhook_event(
        url=callback_url,
        secret=callback_secret,
        event_type="slide-created",
        payload={k: v for k, v in payload.items() if k != "event_type"},
    )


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


def parse_kanban_human_gate_event(data: dict[str, Any]) -> dict[str, str]:
    if data.get("event_type") != "kanban-human-gate":
        raise ValueError("event_type must be 'kanban-human-gate'")

    session = data.get("session")
    if not isinstance(session, dict):
        raise ValueError("session must be an object")

    kanban = data.get("kanban")
    if not isinstance(kanban, dict):
        raise ValueError("kanban must be an object")

    room_name = session.get("room_name")
    board = kanban.get("board")
    task_id = kanban.get("task_id")

    if not isinstance(room_name, str) or not room_name.strip():
        raise ValueError("session.room_name is required")
    if not isinstance(board, str) or not board.strip():
        raise ValueError("kanban.board is required")
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("kanban.task_id is required")

    context = data.get("context")
    summary = ""
    requester = ""
    if isinstance(context, dict):
        raw_summary = context.get("summary")
        raw_requester = context.get("requester")
        if isinstance(raw_summary, str):
            summary = raw_summary.strip()
        if isinstance(raw_requester, str):
            requester = raw_requester.strip()

    return {
        "room_name": room_name.strip(),
        "board": board.strip(),
        "task_id": task_id.strip(),
        "summary": summary,
        "requester": requester,
    }


def parse_slide_created_event(data: dict[str, Any]) -> dict[str, str]:
    if data.get("event_type") != "slide-created":
        raise ValueError("event_type must be 'slide-created'")

    session = data.get("session")
    if not isinstance(session, dict):
        raise ValueError("session must be an object")

    lesson = data.get("lesson")
    if not isinstance(lesson, dict):
        raise ValueError("lesson must be an object")

    slide = data.get("slide")
    if not isinstance(slide, dict):
        raise ValueError("slide must be an object")

    room_name = session.get("room_name")
    lesson_slug = lesson.get("slug")
    slide_path = slide.get("path")
    slide_topic = slide.get("topic")

    if not isinstance(room_name, str) or not room_name.strip():
        raise ValueError("session.room_name is required")
    if not isinstance(lesson_slug, str) or not lesson_slug.strip():
        raise ValueError("lesson.slug is required")
    if not isinstance(slide_path, str) or not slide_path.strip():
        raise ValueError("slide.path is required")
    if not isinstance(slide_topic, str) or not slide_topic.strip():
        raise ValueError("slide.topic is required")

    return {
        "room_name": room_name.strip(),
        "lesson_slug": lesson_slug.strip(),
        "slide_path": slide_path.strip(),
        "slide_topic": slide_topic.strip(),
    }


def post_webhook_event(
    *,
    url: str,
    secret: str,
    event_type: str,
    payload: dict[str, Any],
    request_id: str | None = None,
) -> dict[str, Any]:
    body_obj = {**payload, "event_type": event_type}
    body = json.dumps(body_obj, separators=(",", ":"), ensure_ascii=False)
    signature = sign_payload(secret, body)
    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Signature": signature,
    }
    if request_id:
        headers["X-Request-ID"] = request_id

    req = urllib.request.Request(
        url,
        data=body.encode("utf-8"),
        headers=headers,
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


def post_create_slide_event(
    lesson_slug: str,
    topic: str,
    instructions: str,
    *,
    room_name: str,
    url: str | None = None,
    secret: str | None = None,
    callback_url: str | None = None,
    event_type: str = "create-slide",
) -> dict[str, Any]:
    webhook_url = url or os.getenv("WEBHOOK_URL", "").strip()
    webhook_secret = secret or os.getenv("WEBHOOK_SECRET", "").strip()
    if not webhook_url:
        return {
            "status": "error",
            "error": "WEBHOOK_URL is not configured.",
        }
    if not webhook_secret:
        return {
            "status": "error",
            "error": "WEBHOOK_SECRET is not configured.",
        }

    payload = build_create_slide_payload(
        lesson_slug,
        topic,
        instructions,
        room_name=room_name,
        callback_url=callback_url or slide_created_callback_url(),
        event_type=event_type,
    )
    return post_webhook_event(
        url=webhook_url,
        secret=webhook_secret,
        event_type=event_type,
        payload={k: v for k, v in payload.items() if k != "event_type"},
        request_id=uuid.uuid4().hex,
    )
