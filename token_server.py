import json
import logging
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv

_lessons_dir_from_shell = os.getenv("LESSONS_DIR")

load_dotenv(override=True)

from agent_config import bootstrap_agent_config

bootstrap_agent_config(lessons_dir_from_shell=_lessons_dir_from_shell)

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google.protobuf.json_format import ParseDict
from livekit import api
from livekit.api import TwirpError
from livekit.protocol.models import DataPacket

from hermes_webhook import (
    parse_kanban_human_gate_event,
    parse_slide_created_event,
    verify_payload,
)
from lessons_repo import get_lessons_dir
from kanban_ops_tools import workspace_root

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

app = FastAPI(title="Grok Voice Think Fast App")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

if get_lessons_dir().exists():
    _lessons_static_dir = get_lessons_dir()
    app.mount("/lessons", StaticFiles(directory=_lessons_static_dir), name="lessons")

_workspace_dir = workspace_root()
if _workspace_dir.exists():
    app.mount("/workspace", StaticFiles(directory=_workspace_dir), name="workspace")

if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="frontend-assets")


def _parse_room_config(data: dict) -> api.RoomConfiguration:
    """Convert JSON room_config from the client into a protobuf RoomConfiguration."""
    config = api.RoomConfiguration()
    ParseDict(data, config, ignore_unknown_fields=True)
    return config


def _env_required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise HTTPException(status_code=500, detail=f"Missing required env var: {name}")
    if name == "LIVEKIT_URL" and "<your-livekit-host>" in value:
        raise HTTPException(
            status_code=500,
            detail="LIVEKIT_URL is still placeholder text; update your .env",
        )
    return value


@app.get("/")
async def index() -> FileResponse:
    if (FRONTEND_DIST / "index.html").exists():
        return FileResponse(FRONTEND_DIST / "index.html")
    if (STATIC_DIR / "index.html").exists():
        return FileResponse(STATIC_DIR / "index.html")
    raise HTTPException(status_code=404, detail="Frontend not built. Run: cd frontend && npm run build")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhooks/slide-created")
async def slide_created_webhook(request: Request) -> JSONResponse:
    secret = os.getenv("INBOUND_WEBHOOK_SECRET", "").strip()
    if not secret:
        raise HTTPException(
            status_code=500,
            detail="INBOUND_WEBHOOK_SECRET is not configured",
        )

    body = await request.body()
    body_text = body.decode("utf-8")
    signature = request.headers.get("X-Webhook-Signature")
    if not verify_payload(secret, body_text, signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        data = json.loads(body_text)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Malformed JSON body") from exc

    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="JSON body must be an object")

    try:
        event = parse_slide_created_event(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    agent_message = {
        "type": "slide.created",
        "payload": {
            "lesson_slug": event["lesson_slug"],
            "slide_path": event["slide_path"],
            "topic": event["slide_topic"],
            "room_name": event["room_name"],
        },
    }
    message_bytes = json.dumps(agent_message).encode("utf-8")

    livekit_url = _env_required("LIVEKIT_URL")
    livekit_api_key = _env_required("LIVEKIT_API_KEY")
    livekit_api_secret = _env_required("LIVEKIT_API_SECRET")

    try:
        async with api.LiveKitAPI(
            url=livekit_url,
            api_key=livekit_api_key,
            api_secret=livekit_api_secret,
        ) as lkapi:
            await lkapi.room.send_data(
                api.SendDataRequest(
                    room=event["room_name"],
                    data=message_bytes,
                    kind=DataPacket.Kind.RELIABLE,
                    topic="agent.event",
                )
            )
    except TwirpError as exc:
        logger.warning(
            "Failed to deliver slide-created to room %s: %s", event["room_name"], exc
        )
        if exc.code == "not_found":
            raise HTTPException(status_code=404, detail="LiveKit room not found") from exc
        raise HTTPException(status_code=502, detail="Failed to notify voice agent") from exc
    except Exception as exc:
        logger.exception("Unexpected error delivering slide-created webhook")
        raise HTTPException(status_code=502, detail="Failed to notify voice agent") from exc

    return JSONResponse(status_code=200, content={"status": "ok"})


@app.post("/webhooks/kanban-human-gate")
async def kanban_human_gate_webhook(request: Request) -> JSONResponse:
    secret = os.getenv("INBOUND_WEBHOOK_SECRET", "").strip()
    if not secret:
        raise HTTPException(
            status_code=500,
            detail="INBOUND_WEBHOOK_SECRET is not configured",
        )

    body = await request.body()
    body_text = body.decode("utf-8")
    signature = request.headers.get("X-Webhook-Signature")
    if not verify_payload(secret, body_text, signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        data = json.loads(body_text)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Malformed JSON body") from exc

    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="JSON body must be an object")

    try:
        event = parse_kanban_human_gate_event(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    agent_message = {
        "type": "kanban.session.start",
        "payload": {
            "board": event["board"],
            "task_id": event["task_id"],
            "room_name": event["room_name"],
            "summary": event["summary"],
            "requester": event["requester"],
        },
    }
    message_bytes = json.dumps(agent_message).encode("utf-8")

    livekit_url = _env_required("LIVEKIT_URL")
    livekit_api_key = _env_required("LIVEKIT_API_KEY")
    livekit_api_secret = _env_required("LIVEKIT_API_SECRET")

    try:
        async with api.LiveKitAPI(
            url=livekit_url,
            api_key=livekit_api_key,
            api_secret=livekit_api_secret,
        ) as lkapi:
            await lkapi.room.send_data(
                api.SendDataRequest(
                    room=event["room_name"],
                    data=message_bytes,
                    kind=DataPacket.Kind.RELIABLE,
                    topic="agent.event",
                )
            )
    except TwirpError as exc:
        logger.warning(
            "Failed to deliver kanban-human-gate to room %s: %s",
            event["room_name"],
            exc,
        )
        if exc.code == "not_found":
            raise HTTPException(status_code=404, detail="LiveKit room not found") from exc
        raise HTTPException(status_code=502, detail="Failed to notify voice agent") from exc
    except Exception as exc:
        logger.exception("Unexpected error delivering kanban-human-gate webhook")
        raise HTTPException(status_code=502, detail="Failed to notify voice agent") from exc

    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "board": event["board"],
            "task_id": event["task_id"],
        },
    )


@app.post("/getToken")
async def get_token(request: Request) -> JSONResponse:
    """LiveKit standardized token endpoint (POST /getToken).

    Accepts: room_name, participant_identity, participant_name,
             participant_metadata, participant_attributes, room_config.
    Returns: server_url, participant_token.
    """
    livekit_api_key = _env_required("LIVEKIT_API_KEY")
    livekit_api_secret = _env_required("LIVEKIT_API_SECRET")
    livekit_url = _env_required("LIVEKIT_URL")
    agent_name = os.getenv("LIVEKIT_AGENT_NAME", "grok-voice-app")

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    room_name = body.get("room_name") or f"grok-voice-room-{uuid.uuid4().hex[:8]}"
    participant_identity = body.get("participant_identity") or f"user-{uuid.uuid4().hex[:8]}"
    participant_name = body.get("participant_name") or participant_identity

    token = api.AccessToken(livekit_api_key, livekit_api_secret)
    token = token.with_identity(participant_identity)
    token = token.with_name(participant_name)
    token = token.with_grants(
        api.VideoGrants(
            room_join=True,
            room=room_name,
            can_publish=True,
            can_subscribe=True,
            can_publish_data=True,
        )
    )

    if body.get("participant_metadata"):
        token = token.with_metadata(body["participant_metadata"])
    if body.get("participant_attributes"):
        token = token.with_attributes(body["participant_attributes"])

    if body.get("room_config"):
        room_config_raw = body["room_config"]
        if not isinstance(room_config_raw, dict):
            raise HTTPException(status_code=400, detail="room_config must be an object")
        token = token.with_room_config(_parse_room_config(room_config_raw))
    else:
        token = token.with_room_config(
            api.RoomConfiguration(
                agents=[api.RoomAgentDispatch(agent_name=agent_name)]
            )
        )

    return JSONResponse(
        status_code=201,
        content={
            "server_url": livekit_url,
            "participant_token": token.to_jwt(),
        },
    )


# Legacy GET endpoint for backwards compat with old static frontend
@app.get("/token")
async def create_token_legacy(
    room: str = Query(default="grok-voice-room", min_length=1, max_length=128),
    identity: str = Query(default="", max_length=128),
) -> dict[str, str]:
    livekit_api_key = _env_required("LIVEKIT_API_KEY")
    livekit_api_secret = _env_required("LIVEKIT_API_SECRET")
    livekit_url = _env_required("LIVEKIT_URL")
    agent_name = os.getenv("LIVEKIT_AGENT_NAME", "grok-voice-app")

    participant_identity = identity.strip() or f"user-{uuid.uuid4().hex[:8]}"

    token = (
        api.AccessToken(livekit_api_key, livekit_api_secret)
        .with_identity(participant_identity)
        .with_name(participant_identity)
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=True,
            )
        )
        .with_room_config(
            api.RoomConfiguration(
                agents=[api.RoomAgentDispatch(agent_name=agent_name)]
            )
        )
        .to_jwt()
    )

    return {
        "url": livekit_url,
        "room": room,
        "identity": participant_identity,
        "token": token,
    }
