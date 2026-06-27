from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = BASE_DIR / "agent.toml"

DEFAULT_FUNCTION_TOOLS: tuple[str, ...] = (
    "list_lessons",
    "select_lesson",
    "list_slides",
    "show_slide",
    "show_next_slide",
    "get_slide_branches",
    "read_lesson_content",
    "list_lesson_resources",
    "read_lesson_resource",
    "create_slide",
)

KANBAN_OPS_FUNCTION_TOOLS: tuple[str, ...] = (
    "kanban_load_task",
    "kanban_read_file",
    "show_markdown_file",
    "kanban_append_file",
    "ops_add_contact_to_map",
    "kanban_comment",
    "kanban_unblock",
)

DEFAULT_PROVIDER_TOOLS: tuple[str, ...] = ()

DEFAULT_GREETING = (
    "Greet the user warmly. "
    "Briefly explain that you deliver slide-based lessons by voice. "
    "Then call list_lessons and ask them to choose a lesson."
)

KNOWN_FUNCTION_TOOLS = frozenset(
    (*DEFAULT_FUNCTION_TOOLS, *KANBAN_OPS_FUNCTION_TOOLS)
)
KNOWN_PROVIDER_TOOLS = frozenset({"web_search", "x_search"})


@dataclass(frozen=True)
class AgentConfig:
    config_path: Path
    system_prompt_path: Path
    lessons_dir: str
    function_tools: tuple[str, ...]
    provider_tools: tuple[str, ...]
    greeting_instructions: str

    def apply(self, lessons_dir_from_shell: str | None = None) -> None:
        """Apply config. Shell LESSONS_DIR wins; otherwise config file wins over .env."""
        if lessons_dir_from_shell and lessons_dir_from_shell.strip():
            os.environ["LESSONS_DIR"] = (
                lessons_dir_from_shell.strip().rstrip("/").replace("\\", "/")
            )
        else:
            os.environ["LESSONS_DIR"] = self.lessons_dir


def bootstrap_agent_config(
    path: Path | None = None,
    *,
    lessons_dir_from_shell: str | None = None,
) -> AgentConfig:
    config = load_agent_config(path)
    config.apply(lessons_dir_from_shell)
    return config


def _resolve_path(raw: str, *, base: Path = BASE_DIR) -> Path:
    path = Path(raw.strip())
    if not path.is_absolute():
        path = (base / path).resolve()
    else:
        path = path.resolve()
    return path


def _tool_list(raw: object, *, field: str, known: frozenset[str]) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(f"{field} must be a list of tool names")

    names: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{field} entries must be non-empty strings")
        name = item.strip()
        if name not in known:
            raise ValueError(
                f"Unknown {field} tool {name!r}. "
                f"Known tools: {', '.join(sorted(known))}"
            )
        if name not in names:
            names.append(name)
    return tuple(names)


def consume_config_arg(argv: list[str] | None = None) -> Path | None:
    """Extract --config from argv and remove it so LiveKit's CLI can parse the rest."""
    args = argv if argv is not None else sys.argv
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--config":
            if i + 1 >= len(args):
                raise SystemExit("error: --config requires a path")
            path = Path(args[i + 1])
            del args[i : i + 2]
            return path
        if arg.startswith("--config="):
            path = Path(arg.split("=", 1)[1])
            del args[i]
            return path
        i += 1
    return None


def load_agent_config(path: Path | None = None) -> AgentConfig:
    config_path = path or Path(
        os.getenv("AGENT_CONFIG", str(DEFAULT_CONFIG_PATH))
    ).expanduser()
    if not config_path.is_absolute():
        config_path = (BASE_DIR / config_path).resolve()
    else:
        config_path = config_path.resolve()

    data: dict = {}
    if config_path.is_file():
        with config_path.open("rb") as handle:
            parsed = tomllib.load(handle)
        if not isinstance(parsed, dict):
            raise ValueError(f"{config_path} must contain a TOML table at the root")
        data = parsed

    system_prompt_raw = data.get("system_prompt", "system_prompt.md")
    if not isinstance(system_prompt_raw, str) or not system_prompt_raw.strip():
        raise ValueError("system_prompt must be a non-empty string")

    lessons_dir_raw = data.get("lessons_dir", "examples/learning")
    if not isinstance(lessons_dir_raw, str) or not lessons_dir_raw.strip():
        raise ValueError("lessons_dir must be a non-empty string")

    function_tools = _tool_list(
        data.get("tools", list(DEFAULT_FUNCTION_TOOLS)),
        field="tools",
        known=KNOWN_FUNCTION_TOOLS,
    )
    provider_tools = _tool_list(
        data.get("provider_tools", list(DEFAULT_PROVIDER_TOOLS)),
        field="provider_tools",
        known=KNOWN_PROVIDER_TOOLS,
    )

    greeting_raw = data.get("greeting", {})
    greeting_instructions = DEFAULT_GREETING
    if greeting_raw is not None:
        if not isinstance(greeting_raw, dict):
            raise ValueError("greeting must be a table")
        instructions = greeting_raw.get("instructions", DEFAULT_GREETING)
        if not isinstance(instructions, str) or not instructions.strip():
            raise ValueError("greeting.instructions must be a non-empty string")
        greeting_instructions = instructions.strip()

    return AgentConfig(
        config_path=config_path,
        system_prompt_path=_resolve_path(system_prompt_raw),
        lessons_dir=lessons_dir_raw.strip().rstrip("/").replace("\\", "/"),
        function_tools=function_tools,
        provider_tools=provider_tools,
        greeting_instructions=greeting_instructions,
    )