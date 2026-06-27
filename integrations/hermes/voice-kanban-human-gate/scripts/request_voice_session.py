#!/usr/bin/env python3
"""Trigger the Kanban human-in-the-loop facilitator for a blocked human gate."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from voice_gate_client import (  # noqa: E402
    build_kanban_human_gate_payload,
    kanban_human_gate_callback_url,
    post_kanban_human_gate_callback,
    resolve_voice_ops_room_name,
    sign_payload,
)


def _load_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: JSON root must be an object")
    return data


def _args_from_json(data: dict) -> dict[str, str]:
    session = data.get("session")
    if not isinstance(session, dict):
        raise ValueError("session must be an object")
    room_name = session.get("room_name")
    if not isinstance(room_name, str) or not room_name.strip():
        raise ValueError("session.room_name is required")

    kanban = data.get("kanban")
    if not isinstance(kanban, dict):
        raise ValueError("kanban must be an object")
    board = kanban.get("board")
    task_id = kanban.get("task_id")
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

    callback = data.get("callback")
    callback_url = ""
    if isinstance(callback, dict):
        raw_url = callback.get("url")
        if isinstance(raw_url, str):
            callback_url = raw_url.strip()

    return {
        "room_name": room_name.strip(),
        "board": board.strip(),
        "task_id": task_id.strip(),
        "summary": summary,
        "requester": requester,
        "callback_url": callback_url,
    }


def main(argv: list[str] | None = None) -> int:
    script_path = Path(__file__)
    parser = argparse.ArgumentParser(
        description="POST a signed kanban-human-gate event to the voice app.",
    )
    parser.add_argument(
        "--callback-url",
        help="Voice app webhook URL (default: VOICE_APP_BASE_URL/webhooks/kanban-human-gate)",
    )
    parser.add_argument(
        "--room-name",
        help=(
            "LiveKit room override. Default: VOICE_OPS_ROOM_NAME, then "
            "VOICE_REPO/.kanban-ops-session.env, then skill voice-session.toml"
        ),
    )
    parser.add_argument("--board", help="Hermes Kanban board slug")
    parser.add_argument("--task-id", help="Hermes Kanban task id, e.g. t_44f2bd9f")
    parser.add_argument(
        "--summary",
        default="",
        help="Optional one-paragraph handoff for the human-in-the-loop facilitator",
    )
    parser.add_argument(
        "--requester",
        default="",
        help="Optional Hermes profile or bridge name",
    )
    parser.add_argument(
        "--from-json",
        type=Path,
        metavar="FILE",
        help="Read session, kanban, context, and optional callback.url from JSON",
    )
    parser.add_argument(
        "--secret",
        help="Override INBOUND_WEBHOOK_SECRET (default: environment)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the JSON body and signature without sending",
    )
    args = parser.parse_args(argv)

    if args.from_json:
        try:
            fields = _args_from_json(_load_json(args.from_json))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        callback_url = args.callback_url or fields["callback_url"]
        room_name = args.room_name or fields["room_name"] or resolve_voice_ops_room_name(
            script_path=script_path
        )
        board = args.board or fields["board"]
        task_id = args.task_id or fields["task_id"]
        summary = args.summary or fields["summary"]
        requester = args.requester or fields["requester"]
    else:
        callback_url = args.callback_url or kanban_human_gate_callback_url()
        room_name = resolve_voice_ops_room_name(
            override=args.room_name,
            script_path=script_path,
        )
        board = args.board
        task_id = args.task_id
        summary = args.summary
        requester = args.requester

    missing = [
        name
        for name, value in (
            ("--board", board),
            ("--task-id", task_id),
        )
        if not value
    ]
    if not room_name:
        missing.append(
            "--room-name (or set VOICE_OPS_ROOM_NAME / skill voice-session.toml)"
        )
    if missing:
        print(f"error: required arguments missing: {', '.join(missing)}", file=sys.stderr)
        return 1

    if args.dry_run:
        payload = build_kanban_human_gate_payload(
            room_name=room_name,
            board=board,
            task_id=task_id,
            summary=summary,
            requester=requester,
        )
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        secret = (args.secret or os.getenv("INBOUND_WEBHOOK_SECRET", "")).strip()
        if not secret:
            print("error: INBOUND_WEBHOOK_SECRET is not configured.", file=sys.stderr)
            return 1
        print(body)
        print(f"X-Webhook-Signature: {sign_payload(secret, body)}")
        print(f"POST {callback_url}")
        return 0

    result = post_kanban_human_gate_callback(
        callback_url=callback_url,
        room_name=room_name,
        board=board,
        task_id=task_id,
        summary=summary,
        requester=requester,
        secret=args.secret,
    )

    if result.get("status") != "ok":
        print(json.dumps(result, indent=2), file=sys.stderr)
        return 1

    output = {
        "status": "ok",
        "http_status": result.get("http_status"),
        "board": board,
        "task_id": task_id,
        "room_name": room_name,
    }
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
