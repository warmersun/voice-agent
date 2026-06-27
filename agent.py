import os
from dotenv import load_dotenv
from pathlib import Path

_lessons_dir_from_shell = os.getenv("LESSONS_DIR")

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

import json
import uuid
import asyncio
from dataclasses import asdict
from datetime import datetime, UTC

from livekit import agents, rtc
from livekit.agents import Agent, AgentServer, AgentSession, RunContext, function_tool
from livekit.agents.log import logger
from livekit.plugins import xai
from livekit.plugins.xai.tools import WebSearch, XSearch

from agent_config import AgentConfig, bootstrap_agent_config, consume_config_arg
from adhoc_slides import adhoc_image_url, save_adhoc_image, slugify
from lessons_repo import (
    get_lesson_detail,
    get_next_slide_path,
    get_slide,
    lessons_dir_display,
    list_lesson_resources as list_lesson_resources_repo,
    list_lessons as list_lessons_repo,
    read_lesson_presenter_notes,
    read_lesson_resource as read_lesson_resource_repo,
    read_presenter_notes,
    serialize_slide,
)
from xai_image import XaiImageError, generate_grok_image
from kanban_ops_tools import (
    KanbanOpsError,
    add_contact_map_row,
    append_workspace_file,
    kanban_comment_task,
    kanban_unblock_task,
    load_kanban_task,
    prepare_markdown_display,
    read_workspace_file,
)

_cli_config = consume_config_arg()
if _cli_config is not None:
    os.environ["AGENT_CONFIG"] = str(_cli_config)
AGENT_CONFIG = bootstrap_agent_config(
    _cli_config,
    lessons_dir_from_shell=_lessons_dir_from_shell,
)

AGENT_NAME = os.getenv("LIVEKIT_AGENT_NAME", "grok-voice-app")
MODEL_NAME = os.getenv("XAI_REALTIME_MODEL", "grok-voice-think-fast-1.0")
VOICE_NAME = os.getenv("XAI_VOICE", "Ara")
LIVEKIT_URL = os.getenv("LIVEKIT_URL", "")

if "<your-livekit-host>" in LIVEKIT_URL or not LIVEKIT_URL.strip():
    raise RuntimeError(
        "LIVEKIT_URL is not configured correctly in .env. "
        "Set it to your real LiveKit Cloud URL."
    )


def load_system_prompt(config: AgentConfig = AGENT_CONFIG) -> str:
    template = config.system_prompt_path.read_text(encoding="utf-8").strip()
    return template.replace("{LESSONS_DIR}", lessons_dir_display())


def _build_provider_tools(config: AgentConfig) -> list:
    provider_tools = []
    for name in config.provider_tools:
        if name == "web_search":
            provider_tools.append(WebSearch())
        elif name == "x_search":
            provider_tools.append(XSearch())
        else:
            raise ValueError(f"Unsupported provider tool: {name!r}")
    return provider_tools


def _build_function_tools(agent: "GrokVoiceAssistant", config: AgentConfig) -> list:
    tools = []
    for name in config.function_tools:
        method = getattr(agent, name, None)
        if method is None:
            raise ValueError(f"Function tool {name!r} is not implemented on the agent")
        tools.append(function_tool(method, name=name))
    return tools


class GrokVoiceAssistant(Agent):
    def __init__(
        self,
        room: rtc.Room,
        config: AgentConfig = AGENT_CONFIG,
    ) -> None:
        self.room = room
        self.config = config
        self.current_lesson_path: str | None = None
        self.current_lesson_title: str | None = None
        self.current_lesson_notes: str | None = None
        self.current_slide_path: str | None = None
        self.shown_slide_paths: list[str] = []
        self.last_action_source = "agent"
        self.last_action_at = datetime.now(UTC).isoformat()
        self._session: AgentSession | None = None

        super().__init__(
            instructions=load_system_prompt(config),
            llm=xai.realtime.RealtimeModel(
                model=MODEL_NAME,
                voice=VOICE_NAME,
            ),
            tools=[
                *_build_function_tools(self, config),
                *_build_provider_tools(config),
            ],
        )

    async def emit_ui_event(self, event_type: str, payload: dict) -> None:
        message = {
            "event_id": uuid.uuid4().hex,
            "timestamp": datetime.now(UTC).isoformat(),
            "session_id": self.room.name,
            "type": event_type,
            "payload": payload,
        }
        await self.room.local_participant.publish_data(
            json.dumps(message).encode("utf-8"),
            reliable=True,
            topic="ui.event",
        )

    async def _broadcast_lesson_manifest(self) -> None:
        await self.emit_ui_event(
            "ui.lesson_selected",
            {
                "lesson_path": self.current_lesson_path,
                "title": self.current_lesson_title,
                "last_action_source": self.last_action_source,
                "last_action_at": self.last_action_at,
            },
        )

    async def _emit_presenter_update(
        self,
        *,
        presenter_notes: str,
        notes_path: str,
        current_slide_path: str,
        current_title: str,
        next_preview: dict | None = None,
    ) -> None:
        await self.emit_ui_event(
            "ui.presenter_update",
            {
                "lesson_path": self.current_lesson_path,
                "notes_path": notes_path,
                "presenter_notes": presenter_notes,
                "current": {
                    "slide_path": current_slide_path,
                    "title": current_title,
                },
                "next": next_preview,
            },
        )

    def _next_slide_preview(self, slide_path: str) -> dict | None:
        if not self.current_lesson_path:
            return None
        next_path = get_next_slide_path(self.current_lesson_path, slide_path)
        if next_path is None:
            return None
        next_slide = get_slide(self.current_lesson_path, next_path)
        next_payload = serialize_slide(
            self.current_lesson_path, next_slide, include_notes=False
        )
        return {
            "slide_path": next_payload["slide_path"],
            "title": next_payload["title"],
            "image_url": next_payload["image_url"],
            "caption": next_payload["caption"],
        }

    async def _append_slide_to_ui(self, slide_path: str) -> dict:
        if not self.current_lesson_path:
            raise ValueError("No lesson selected")

        slide = get_slide(self.current_lesson_path, slide_path)
        slide_payload = serialize_slide(
            self.current_lesson_path, slide, include_notes=True
        )
        ui_slide = {
            key: value
            for key, value in slide_payload.items()
            if key not in ("presenter_notes", "recommended_next", "branches")
        }

        if slide_path not in self.shown_slide_paths:
            self.shown_slide_paths.append(slide_path)

        self.current_slide_path = slide_path

        await self.emit_ui_event(
            "ui.lesson_resource_append",
            {
                "lesson_path": self.current_lesson_path,
                "title": self.current_lesson_title,
                "slide": ui_slide,
                "shown_paths": self.shown_slide_paths,
                "last_action_source": self.last_action_source,
                "last_action_at": self.last_action_at,
            },
        )
        await self._emit_presenter_update(
            presenter_notes=slide_payload.get("presenter_notes", ""),
            notes_path=slide.presenter_notes_path,
            current_slide_path=slide_path,
            current_title=slide.title,
            next_preview=self._next_slide_preview(slide_path),
        )
        return slide_payload

    async def _append_adhoc_slide_to_ui(
        self,
        adhoc_path: str,
        title: str,
        caption: str,
        visual_type: str,
        presenter_notes: str = "",
    ) -> None:
        if not self.current_lesson_path:
            raise ValueError("No lesson selected")

        if adhoc_path not in self.shown_slide_paths:
            self.shown_slide_paths.append(adhoc_path)

        ui_slide = {
            "slide_path": adhoc_path,
            "order": len(self.shown_slide_paths),
            "title": title,
            "caption": caption,
            "image_url": adhoc_image_url(self.current_lesson_path, adhoc_path),
            "visual_type": visual_type,
        }

        await self.emit_ui_event(
            "ui.lesson_resource_append",
            {
                "lesson_path": self.current_lesson_path,
                "title": self.current_lesson_title,
                "slide": ui_slide,
                "shown_paths": self.shown_slide_paths,
                "last_action_source": self.last_action_source,
                "last_action_at": self.last_action_at,
            },
        )
        await self._emit_presenter_update(
            presenter_notes=presenter_notes,
            notes_path="",
            current_slide_path=adhoc_path,
            current_title=title,
            next_preview=None,
        )

    async def _select_lesson_internal(self, lesson_path: str, source: str) -> None:
        detail = get_lesson_detail(lesson_path)
        notes = read_lesson_presenter_notes(lesson_path)
        self._set_current_lesson(lesson_path, detail.title, notes, source=source)
        self.shown_slide_paths = []
        self.current_slide_path = None

        if detail.default_sequence:
            await self._append_slide_to_ui(detail.default_sequence[0].folder_path)

        await self._broadcast_lesson_manifest()

    def _set_current_lesson(
        self,
        lesson_path: str,
        title: str,
        notes: str,
        source: str = "agent",
    ) -> None:
        self.current_lesson_path = lesson_path
        self.current_lesson_title = title
        self.current_lesson_notes = notes
        self.last_action_source = source
        self.last_action_at = datetime.now(UTC).isoformat()

    async def _refresh_lesson_list_ui(self) -> None:
        summaries = list_lessons_repo()
        lessons = [asdict(item) for item in summaries]
        await self.emit_ui_event("ui.lesson_list", {"lessons": lessons})

    async def list_lessons(self, context: RunContext) -> dict:
        """List available slide-deck lessons and publish them to the UI."""
        summaries = list_lessons_repo()
        lessons = [asdict(item) for item in summaries]

        await self.emit_ui_event("ui.lesson_list", {"lessons": lessons})
        await self.emit_ui_event(
            "ui.status",
            {"message": "Tell me which lesson you'd like to explore."},
        )
        return {"lessons": lessons}

    async def select_lesson(self, context: RunContext, lesson_path: str) -> dict:
        """Select a lesson by path (e.g. mongol-empire), reset the UI, and show the first slide."""
        await self._select_lesson_internal(lesson_path, source="agent")
        presenter_notes = ""
        if self.current_slide_path:
            presenter_notes = read_presenter_notes(
                self.current_lesson_path, self.current_slide_path
            )
        return {
            "selected_lesson": {
                "path": self.current_lesson_path,
                "title": self.current_lesson_title,
                "current_slide": self.current_slide_path,
            },
            "presenter_notes": presenter_notes,
        }

    async def list_slides(
        self,
        context: RunContext,
        lesson_path: str | None = None,
    ) -> dict:
        """List slides in the default sequence for the selected or provided lesson."""
        target_lesson_path = lesson_path or self.current_lesson_path
        if not target_lesson_path:
            return {
                "error": "No lesson selected. Call list_lessons and then select_lesson first."
            }

        detail = get_lesson_detail(target_lesson_path)
        slides = [
            {
                "slide_path": slide.folder_path,
                "order": slide.order,
                "title": slide.title,
            }
            for slide in detail.default_sequence
        ]
        return {
            "lesson_path": target_lesson_path,
            "title": detail.title,
            "slides": slides,
            "shown_paths": self.shown_slide_paths,
            "current_slide": self.current_slide_path,
        }

    async def show_slide(
        self,
        context: RunContext,
        slide_path: str,
        lesson_path: str | None = None,
    ) -> dict:
        """Show a slide by folder path (e.g. 01-slide-world-at-the-time). Appends the slide image to the UI and returns presenter notes for you to speak."""
        target_lesson_path = lesson_path or self.current_lesson_path
        if not target_lesson_path:
            return {
                "error": "No lesson selected. Call list_lessons and then select_lesson first."
            }

        if target_lesson_path != self.current_lesson_path:
            detail = get_lesson_detail(target_lesson_path)
            notes = read_lesson_presenter_notes(target_lesson_path)
            self._set_current_lesson(
                target_lesson_path,
                detail.title,
                notes,
                source="agent",
            )
            self.shown_slide_paths = []
            self.current_slide_path = None
            await self._broadcast_lesson_manifest()

        try:
            slide_payload = await self._append_slide_to_ui(slide_path)
        except KeyError:
            return {
                "error": f"Slide {slide_path!r} not found in lesson {target_lesson_path}"
            }

        return {
            "lesson_path": target_lesson_path,
            "slide": slide_payload,
            "shown_paths": self.shown_slide_paths,
            "presenter_notes": slide_payload.get("presenter_notes", ""),
            "recommended_next": slide_payload.get("recommended_next"),
            "branches": slide_payload.get("branches", []),
        }

    async def show_next_slide(self, context: RunContext) -> dict:
        """Advance to the recommended next slide, or the next slide in the default sequence."""
        if not self.current_lesson_path:
            return {
                "error": "No lesson selected. Call list_lessons and then select_lesson first."
            }

        next_path = get_next_slide_path(
            self.current_lesson_path, self.current_slide_path
        )
        if next_path is None:
            return {
                "message": "Already at the final slide",
                "shown_paths": self.shown_slide_paths,
                "current_slide": self.current_slide_path,
            }

        return await self.show_slide(context, slide_path=next_path)

    async def get_slide_branches(
        self,
        context: RunContext,
        slide_path: str | None = None,
        lesson_path: str | None = None,
    ) -> dict:
        """Return optional branch topics from the current or given slide's slide-meta."""
        target_lesson_path = lesson_path or self.current_lesson_path
        if not target_lesson_path:
            return {
                "error": "No lesson selected. Call list_lessons and then select_lesson first."
            }

        target_slide_path = slide_path or self.current_slide_path
        if not target_slide_path:
            return {"error": "No slide active. Call select_lesson or show_slide first."}

        slide = get_slide(target_lesson_path, target_slide_path)
        return {
            "lesson_path": target_lesson_path,
            "slide_path": target_slide_path,
            "title": slide.title,
            "recommended_next": slide.meta.recommended_next,
            "branches": [
                {
                    "topic": branch.topic,
                    "slide_path": branch.slide_path,
                    "notes": branch.notes,
                    "exists": branch.exists,
                }
                for branch in slide.meta.branches
            ],
        }

    async def list_lesson_resources(
        self,
        context: RunContext,
        lesson_path: str | None = None,
    ) -> dict:
        """List manifest-linked reference markdown under resources/ or references/."""
        target_lesson_path = lesson_path or self.current_lesson_path
        if not target_lesson_path:
            return {
                "error": "No lesson selected. Call list_lessons and then select_lesson first."
            }

        try:
            resources = list_lesson_resources_repo(target_lesson_path)
        except FileNotFoundError as exc:
            return {"error": str(exc)}

        return {
            "lesson_path": target_lesson_path,
            "resources": [
                {
                    "path": resource.path,
                    "label": resource.label,
                    "description": resource.description,
                }
                for resource in resources
            ],
        }

    async def read_lesson_resource(
        self,
        context: RunContext,
        resource_path: str,
        lesson_path: str | None = None,
    ) -> dict:
        """Read a manifest-linked reference markdown file (resources/ or references/)."""
        target_lesson_path = lesson_path or self.current_lesson_path
        if not target_lesson_path:
            return {
                "error": "No lesson selected. Call list_lessons and then select_lesson first."
            }

        try:
            content = read_lesson_resource_repo(target_lesson_path, resource_path)
        except (FileNotFoundError, KeyError, ValueError) as exc:
            return {"error": str(exc)}

        return {
            "lesson_path": target_lesson_path,
            "path": resource_path.strip().replace("\\", "/").lstrip("/"),
            "content": content,
        }

    async def read_lesson_content(
        self,
        context: RunContext,
        lesson_path: str | None = None,
    ) -> dict:
        """Read all presenter notes for the selected or provided lesson (for Q&A)."""
        target_lesson_path = lesson_path or self.current_lesson_path
        if not target_lesson_path:
            return {
                "error": "No lesson selected. Call list_lessons and then select_lesson first."
            }

        detail = get_lesson_detail(target_lesson_path)
        notes = read_lesson_presenter_notes(target_lesson_path)
        self._set_current_lesson(
            target_lesson_path,
            detail.title,
            notes,
            source="agent",
        )

        await self._broadcast_lesson_manifest()

        return {
            "lesson": {
                "path": self.current_lesson_path,
                "title": self.current_lesson_title,
                "presenter_notes": self.current_lesson_notes,
            }
        }

    async def _finalize_adhoc_slide(
        self,
        image_bytes: bytes,
        slug: str,
        title: str,
        caption: str,
        visual_type: str,
        presenter_notes: str,
    ) -> dict:
        adhoc_path = await asyncio.to_thread(
            save_adhoc_image,
            self.current_lesson_path,
            slug,
            image_bytes,
        )
        await self._append_adhoc_slide_to_ui(
            adhoc_path,
            title,
            caption,
            visual_type,
            presenter_notes,
        )
        return {
            "status": "created",
            "lesson_path": self.current_lesson_path,
            "title": title,
            "adhoc_path": adhoc_path,
            "image_url": adhoc_image_url(self.current_lesson_path, adhoc_path),
            "presenter_notes": presenter_notes,
        }

    async def create_slide(
        self,
        context: RunContext,
        title: str,
        presenter_notes: str,
        image_prompt: str,
        caption: str = "",
        topic: str = "",
        visual_type: str = "infographic",
    ) -> dict:
        """Generate an ad-hoc image slide via xAI Grok Imagine and show it immediately.

        Use for infographics, portraits, diagrams, maps, timelines, and illustrations.

        - title: Short heading shown in the UI.
        - presenter_notes: Spoken script you will deliver once the slide is visible.
        - image_prompt: Detailed visual brief for Grok Imagine (educational, readable
          labels, historically accurate, 16:9 presentation slide).
        - caption: Optional caption shown under the image.
        - topic: Optional filename slug (defaults from title).
        - visual_type: UI badge (e.g. infographic, portrait, diagram, map, timeline)."""
        if not self.current_lesson_path:
            return {"error": "No lesson selected. Call select_lesson first."}

        if not image_prompt.strip():
            return {"error": "image_prompt is required for create_slide."}

        slug = slugify(topic or title)

        try:
            image_bytes = await asyncio.to_thread(generate_grok_image, image_prompt)
        except XaiImageError as exc:
            return {"error": str(exc)}

        try:
            return await self._finalize_adhoc_slide(
                image_bytes, slug, title, caption, visual_type, presenter_notes
            )
        except (FileNotFoundError, ValueError) as exc:
            return {"error": str(exc)}

    async def kanban_load_task(
        self, context: RunContext, board: str = "", task_id: str = ""
    ) -> dict:
        """Load a blocked Hermes Kanban card. Omit task_id to auto-select when exactly one card is blocked."""
        try:
            result = load_kanban_task(board or None, task_id or None)
        except KanbanOpsError as exc:
            return {"error": str(exc)}
        if result.get("needs_selection"):
            await self.emit_ui_event(
                "ui.status",
                {
                    "message": (
                        f"Found {len(result['blocked_tasks'])} blocked cards on {result['board']}."
                    )
                },
            )
            return result
        await self.emit_ui_event(
            "ui.status",
            {"message": f"Loaded Kanban card {result['task_id']} on {result['board']}."},
        )
        return result

    async def kanban_read_file(self, context: RunContext, path: str) -> dict:
        """Read a file under the configured Kanban operations workspace root."""
        try:
            return read_workspace_file(path)
        except KanbanOpsError as exc:
            return {"error": str(exc)}

    async def show_markdown_file(self, context: RunContext, path: str) -> dict:
        """Display a markdown file on the human's screen (read-only).

        Use when the human should read or reference a document visually.
        For agent-only context, use kanban_read_file instead.
        """
        try:
            display = prepare_markdown_display(path)
        except KanbanOpsError as exc:
            return {"error": str(exc)}

        await self.emit_ui_event(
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
        await self.emit_ui_event(
            "ui.status",
            {"message": f"Showing {display['title']} on screen."},
        )
        preview = display["content"][:500]
        return {
            "path": display["path"],
            "displayed": True,
            "truncated": display["truncated"],
            "chars": display["chars"],
            "preview": preview,
        }

    async def kanban_append_file(self, context: RunContext, path: str, content: str) -> dict:
        """Append text to a file under the configured Kanban operations workspace root."""
        try:
            return append_workspace_file(path, content)
        except KanbanOpsError as exc:
            return {"error": str(exc)}

    async def ops_add_contact_to_map(
        self,
        context: RunContext,
        path: str,
        contact_id: str,
        name: str,
        relationship: str,
        fit_reason: str,
        status_sensitivity: str,
        contact_status: str,
        notes: str = "",
    ) -> dict:
        """Append one structured warm-contact row to an ops/contact-map.md table."""
        try:
            return add_contact_map_row(
                path,
                contact_id,
                name,
                relationship,
                fit_reason,
                status_sensitivity,
                contact_status,
                notes,
            )
        except KanbanOpsError as exc:
            return {"error": str(exc)}

    async def kanban_comment(
        self,
        context: RunContext,
        board: str,
        task_id: str,
        comment: str,
    ) -> dict:
        """Add a concise comment to a Hermes Kanban task after the human asks you to record it."""
        try:
            return kanban_comment_task(board, task_id, comment)
        except KanbanOpsError as exc:
            return {"error": str(exc)}

    async def kanban_unblock(
        self,
        context: RunContext,
        board: str,
        task_id: str,
        confirmation: str,
    ) -> dict:
        """Unblock a Hermes Kanban task only after explicit human confirmation."""
        try:
            return kanban_unblock_task(board, task_id, confirmation)
        except KanbanOpsError as exc:
            return {"error": str(exc)}

    def register_agent_event_listener(self) -> None:
        @self.room.on("data_received")
        def _on_data(data: rtc.DataPacket) -> None:
            if data.topic != "agent.event":
                return
            asyncio.create_task(self._handle_agent_event(data))

    def bind_session(self, session: AgentSession) -> None:
        self._session = session

    async def _handle_kanban_session_start(self, payload: dict) -> None:
        if "kanban_load_task" not in self.config.function_tools:
            logger.warning("Ignoring kanban.session.start: kanban tools not enabled")
            return

        board = str(payload.get("board", "")).strip()
        task_id = str(payload.get("task_id", "")).strip()
        summary = str(payload.get("summary", "")).strip()
        requester = str(payload.get("requester", "")).strip()

        if not board or not task_id:
            logger.warning("kanban.session.start missing board or task_id")
            return

        try:
            result = load_kanban_task(board, task_id)
        except KanbanOpsError as exc:
            logger.warning("kanban.session.start load failed: %s", exc)
            return

        if result.get("needs_selection"):
            logger.warning("kanban.session.start returned needs_selection unexpectedly")
            return

        await self.emit_ui_event(
            "ui.status",
            {
                "message": (
                    f"Hermes triggered voice gate for {result['task_id']} "
                    f"on {result['board']}."
                )
            },
        )

        system_parts = [
            "Hermes Kanban worker triggered a voice human gate for this card.",
            f"Board: {result['board']}. Task: {result['task_id']}.",
        ]
        if requester:
            system_parts.append(f"Requester: {requester}.")
        if summary:
            system_parts.append(f"Worker summary: {summary}")
        system_parts.append(
            "Run the context-loading pipeline for this card, then facilitate the step with the human. "
            "Do not ask the human for task_id."
        )

        chat_ctx = self.chat_ctx.copy()
        chat_ctx.add_message(role="system", content=" ".join(system_parts))
        await self.update_chat_ctx(chat_ctx)

        if self._session is None:
            logger.warning("No bound session for kanban.session.start reply")
            return

        await self._session.generate_reply(
            instructions=(
                "A Hermes worker triggered this voice human gate. "
                "Load the card context, explain the step briefly, and begin facilitating."
            ),
        )

    async def _handle_agent_event(self, data: rtc.DataPacket) -> None:
        try:
            message = json.loads(data.data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Ignoring malformed agent.event payload")
            return

        event_type = message.get("type")
        payload = message.get("payload") or {}

        if event_type == "kanban.session.start":
            await self._handle_kanban_session_start(dict(payload))
            return


server = AgentServer()


@server.rtc_session(agent_name=AGENT_NAME)
async def grok_voice_session(ctx: agents.JobContext) -> None:
    assistant = GrokVoiceAssistant(ctx.room)
    assistant.register_agent_event_listener()
    session = AgentSession()

    await session.start(
        room=ctx.room,
        agent=assistant,
    )
    assistant.bind_session(session)

    await session.generate_reply(
        instructions=assistant.config.greeting_instructions,
    )


if __name__ == "__main__":
    agents.cli.run_app(server)
