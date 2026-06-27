from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

DEFAULT_WORKSPACE_ROOT = Path(__file__).resolve().parent / "examples" / "kanban-workspace"
DEFAULT_BOARD = "mkt-automation-everywhere"
BOARD_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")
TASK_RE = re.compile(r"^t_[A-Za-z0-9]+$")


class KanbanOpsError(ValueError):
    """Raised when a Kanban ops tool request is unsafe or invalid."""


def workspace_root() -> Path:
    return _workspace_root()


def _workspace_root() -> Path:
    # Keep this helper import-free from dotenv; agent.py already loads .env.
    # The default intentionally points at the marketing campaign workspace root.
    raw = os.getenv("KANBAN_OPS_WORKSPACE_ROOT", str(DEFAULT_WORKSPACE_ROOT))
    return Path(raw).expanduser().resolve()


def _validate_board(board: str) -> str:
    board = (board or "").strip()
    if not BOARD_RE.fullmatch(board):
        raise KanbanOpsError("Board must be a simple board slug, e.g. mkt-automation-everywhere")
    return board


def _default_board() -> str:
    raw = os.getenv("KANBAN_OPS_BOARD", DEFAULT_BOARD)
    return _validate_board(raw.strip())


def _resolve_board(board: str | None) -> str:
    if board and board.strip():
        return _validate_board(board.strip())
    return _default_board()


def _validate_task_id(task_id: str) -> str:
    task_id = (task_id or "").strip()
    if not TASK_RE.fullmatch(task_id):
        raise KanbanOpsError("Task id must look like t_77b9ccf6")
    return task_id


def resolve_workspace_path(path: str) -> Path:
    raw = (path or "").strip()
    if not raw:
        raise KanbanOpsError("Path is required")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = _workspace_root() / candidate
    resolved = candidate.resolve()
    root = _workspace_root()
    if resolved != root and root not in resolved.parents:
        raise KanbanOpsError(
            f"Path must stay under Kanban ops workspace root: {root}"
        )
    return resolved


def run_kanban_command(args: list[str]) -> dict:
    try:
        completed = subprocess.run(
            ["hermes", "kanban", *args],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
        )
    except FileNotFoundError as exc:
        raise KanbanOpsError("hermes CLI not found on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise KanbanOpsError("hermes kanban command timed out") from exc

    output = completed.stdout.strip()
    error = completed.stderr.strip()
    if completed.returncode != 0:
        raise KanbanOpsError(error or output or "hermes kanban command failed")
    return {"output": output, "stderr": error, "exit_code": completed.returncode}


def kanban_show(board: str, task_id: str) -> dict:
    board = _resolve_board(board)
    task_id = _validate_task_id(task_id)
    result = run_kanban_command(["--board", board, "show", task_id])
    return {"board": board, "task_id": task_id, "task": result["output"]}


def kanban_list_blocked(board: str | None = None) -> dict:
    board = _resolve_board(board)
    result = run_kanban_command(
        ["--board", board, "list", "--status", "blocked", "--json"]
    )
    try:
        tasks = json.loads(result["output"] or "[]")
    except json.JSONDecodeError as exc:
        raise KanbanOpsError("Failed to parse blocked task list from hermes kanban") from exc
    if not isinstance(tasks, list):
        raise KanbanOpsError("Unexpected blocked task list format from hermes kanban")
    return {
        "board": board,
        "count": len(tasks),
        "tasks": [
            {
                "task_id": task.get("id"),
                "title": task.get("title"),
                "status": task.get("status"),
            }
            for task in tasks
            if isinstance(task, dict) and task.get("id")
        ],
    }


def load_kanban_task(board: str | None = None, task_id: str | None = None) -> dict:
    board = _resolve_board(board)
    tid = (task_id or "").strip()
    if not tid:
        listed = kanban_list_blocked(board)
        tasks = listed["tasks"]
        if len(tasks) == 0:
            raise KanbanOpsError(f"No blocked cards on board {board!r}.")
        if len(tasks) == 1:
            tid = tasks[0]["task_id"]
        else:
            return {
                "board": board,
                "needs_selection": True,
                "blocked_tasks": tasks,
                "message": (
                    "Multiple blocked cards. Ask the human which one to work on by title; "
                    "do not ask for task ids."
                ),
            }
    return kanban_show(board, tid)


def kanban_comment_task(board: str, task_id: str, comment: str) -> dict:
    board = _resolve_board(board)
    task_id = _validate_task_id(task_id)
    comment = (comment or "").strip()
    if not comment:
        raise KanbanOpsError("Comment text is required")
    result = run_kanban_command(["--board", board, "comment", task_id, comment])
    return {"board": board, "task_id": task_id, "commented": True, "output": result["output"]}


def kanban_unblock_task(board: str, task_id: str, confirmation: str) -> dict:
    confirmation = (confirmation or "").strip().lower()
    accepted = {
        "human confirmed unblock",
        "human confirmed done",
        "yes unblock",
        "yes, unblock",
    }
    if confirmation not in accepted:
        raise KanbanOpsError(
            "Refusing to unblock without explicit human confirmation. "
            "Ask the human to confirm, then pass confirmation='human confirmed unblock'."
        )
    board = _resolve_board(board)
    task_id = _validate_task_id(task_id)
    result = run_kanban_command(["--board", board, "unblock", task_id])
    return {"board": board, "task_id": task_id, "unblocked": True, "output": result["output"]}


def read_workspace_file(path: str, max_chars: int = 12000) -> dict:
    resolved = resolve_workspace_path(path)
    if not resolved.exists():
        raise KanbanOpsError(f"File does not exist: {resolved}")
    if not resolved.is_file():
        raise KanbanOpsError(f"Path is not a file: {resolved}")
    content = resolved.read_text(encoding="utf-8")
    truncated = len(content) > max_chars
    return {
        "path": str(resolved),
        "content": content[:max_chars],
        "truncated": truncated,
        "chars": len(content),
    }


def prepare_markdown_display(path: str, max_chars: int = 12000) -> dict:
    """Read a workspace file and shape payload for ui.markdown_display."""
    read_result = read_workspace_file(path, max_chars=max_chars)
    workspace_root = _workspace_root()
    resolved = Path(read_result["path"])
    relative_path = resolved.relative_to(workspace_root).as_posix()
    return {
        "path": relative_path,
        "title": Path(relative_path).name,
        "content": read_result["content"],
        "truncated": read_result["truncated"],
        "chars": read_result["chars"],
        "asset_base_path": relative_path,
    }


def append_workspace_file(path: str, content: str) -> dict:
    resolved = resolve_workspace_path(path)
    content = content or ""
    if not content.strip():
        raise KanbanOpsError("Append content is required")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    prefix = "" if not resolved.exists() or resolved.read_text(encoding="utf-8").endswith("\n") else "\n"
    with resolved.open("a", encoding="utf-8") as handle:
        handle.write(prefix + content.rstrip() + "\n")
    return {"path": str(resolved), "appended": True, "chars_added": len(content)}


def add_contact_map_row(
    path: str,
    contact_id: str,
    name: str,
    relationship: str,
    fit_reason: str,
    status_sensitivity: str,
    contact_status: str,
    notes: str = "",
) -> dict:
    contact_id = (contact_id or "").strip()
    name = (name or "").strip()
    relationship = (relationship or "").strip()
    fit_reason = (fit_reason or "").strip()
    status_sensitivity = (status_sensitivity or "").strip().lower()
    contact_status = (contact_status or "").strip().lower()
    notes = (notes or "").strip()

    if not re.fullmatch(r"c\d{3}", contact_id):
        raise KanbanOpsError("contact_id must look like c001, c002, ...")
    if not name or not relationship or not fit_reason:
        raise KanbanOpsError("name, relationship, and fit_reason are required")
    if status_sensitivity not in {"low", "med", "medium", "high"}:
        raise KanbanOpsError("status_sensitivity must be low, med/medium, or high")
    if contact_status not in {"yes", "no", "maybe", "pending-human", "do-not-contact"}:
        raise KanbanOpsError(
            "contact_status must be yes, no, maybe, pending-human, or do-not-contact"
        )
    if status_sensitivity == "medium":
        status_sensitivity = "med"

    def clean_cell(value: str) -> str:
        return value.replace("|", "/").replace("\n", " ").strip()

    row = (
        f"| {clean_cell(contact_id)} | {clean_cell(name)} | "
        f"{clean_cell(relationship)} | {clean_cell(fit_reason)} | "
        f"{clean_cell(status_sensitivity)} | {clean_cell(contact_status)} | "
        f"{clean_cell(notes)} |"
    )
    result = append_workspace_file(path, row)
    return {**result, "contact_id": contact_id, "name": name, "row": row}
