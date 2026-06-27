from __future__ import annotations

from pathlib import Path

import pytest

from kanban_ops_tools import (
    KanbanOpsError,
    add_contact_map_row,
    append_workspace_file,
    kanban_list_blocked,
    kanban_unblock_task,
    load_kanban_task,
    prepare_markdown_display,
    read_workspace_file,
    resolve_workspace_path,
)


def test_resolve_workspace_path_stays_under_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KANBAN_OPS_WORKSPACE_ROOT", str(tmp_path))
    target = resolve_workspace_path("campaign/ops/contact-map.md")
    assert target == (tmp_path / "campaign/ops/contact-map.md").resolve()


def test_resolve_workspace_path_rejects_outside_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KANBAN_OPS_WORKSPACE_ROOT", str(tmp_path))
    with pytest.raises(KanbanOpsError, match="workspace root"):
        resolve_workspace_path("/etc/passwd")


def test_append_and_read_workspace_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KANBAN_OPS_WORKSPACE_ROOT", str(tmp_path))
    result = append_workspace_file("campaign/ops/notes.md", "hello")
    assert result["appended"] is True
    read = read_workspace_file("campaign/ops/notes.md")
    assert read["content"] == "hello\n"


def test_add_contact_map_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KANBAN_OPS_WORKSPACE_ROOT", str(tmp_path))
    result = add_contact_map_row(
        "campaign/ops/contact-map.md",
        "c001",
        "Jane Doe",
        "former colleague",
        "AI-exposed role and thoughtful peer",
        "medium",
        "maybe",
        "ask softly",
    )
    content = (tmp_path / "campaign/ops/contact-map.md").read_text(encoding="utf-8")
    assert "| c001 | Jane Doe | former colleague |" in content
    assert result["row"].endswith("ask softly |")


def test_add_contact_map_row_rejects_missing_fit_reason(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KANBAN_OPS_WORKSPACE_ROOT", str(tmp_path))
    with pytest.raises(KanbanOpsError, match="required"):
        add_contact_map_row("contact.md", "c001", "Jane", "friend", "", "low", "maybe")


def test_unblock_requires_explicit_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_run(*_args, **_kwargs):
        raise AssertionError("should not call hermes without confirmation")

    monkeypatch.setattr("kanban_ops_tools.run_kanban_command", fail_run)
    with pytest.raises(KanbanOpsError, match="explicit human confirmation"):
        kanban_unblock_task("mkt-automation-everywhere", "t_77b9ccf6", "sure")


def test_kanban_list_blocked_parses_json(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(args: list[str], **_kwargs):
        assert args == [
            "--board",
            "mkt-automation-everywhere",
            "list",
            "--status",
            "blocked",
            "--json",
        ]
        return {
            "output": '[{"id":"t_abc123","title":"[Ops Human] Fill map","status":"blocked"}]',
            "stderr": "",
            "exit_code": 0,
        }

    monkeypatch.setattr("kanban_ops_tools.run_kanban_command", fake_run)
    result = kanban_list_blocked()
    assert result["count"] == 1
    assert result["tasks"] == [
        {
            "task_id": "t_abc123",
            "title": "[Ops Human] Fill map",
            "status": "blocked",
        }
    ]


def test_load_kanban_task_auto_selects_single_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_kwargs):
        calls.append(args)
        if "list" in args:
            return {
                "output": '[{"id":"t_abc123","title":"Only blocked card","status":"blocked"}]',
                "stderr": "",
                "exit_code": 0,
            }
        assert args == ["--board", "mkt-automation-everywhere", "show", "t_abc123"]
        return {"output": "task details", "stderr": "", "exit_code": 0}

    monkeypatch.setattr("kanban_ops_tools.run_kanban_command", fake_run)
    result = load_kanban_task()
    assert result == {
        "board": "mkt-automation-everywhere",
        "task_id": "t_abc123",
        "task": "task details",
    }
    assert len(calls) == 2


def test_load_kanban_task_returns_selection_when_multiple_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run(args: list[str], **_kwargs):
        assert "list" in args
        return {
            "output": (
                '[{"id":"t_one","title":"First card","status":"blocked"},'
                '{"id":"t_two","title":"Second card","status":"blocked"}]'
            ),
            "stderr": "",
            "exit_code": 0,
        }

    monkeypatch.setattr("kanban_ops_tools.run_kanban_command", fake_run)
    result = load_kanban_task()
    assert result["needs_selection"] is True
    assert len(result["blocked_tasks"]) == 2
    assert "do not ask for task ids" in result["message"]


def test_load_kanban_task_errors_when_no_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(args: list[str], **_kwargs):
        assert "list" in args
        return {"output": "[]", "stderr": "", "exit_code": 0}

    monkeypatch.setattr("kanban_ops_tools.run_kanban_command", fake_run)
    with pytest.raises(KanbanOpsError, match="No blocked cards"):
        load_kanban_task()


def test_prepare_markdown_display_returns_relative_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KANBAN_OPS_WORKSPACE_ROOT", str(tmp_path))
    file_path = tmp_path / "campaign/ops/contact-map.md"
    file_path.parent.mkdir(parents=True)
    file_path.write_text("# Contact map\n| c001 | Jane |", encoding="utf-8")

    result = prepare_markdown_display("campaign/ops/contact-map.md")
    assert result["path"] == "campaign/ops/contact-map.md"
    assert result["title"] == "contact-map.md"
    assert result["content"] == "# Contact map\n| c001 | Jane |"
    assert result["truncated"] is False
    assert result["chars"] == len("# Contact map\n| c001 | Jane |")
    assert result["asset_base_path"] == "campaign/ops/contact-map.md"


def test_prepare_markdown_display_truncates_large_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KANBAN_OPS_WORKSPACE_ROOT", str(tmp_path))
    file_path = tmp_path / "large.md"
    file_path.write_text("x" * 50, encoding="utf-8")

    result = prepare_markdown_display("large.md", max_chars=10)
    assert result["truncated"] is True
    assert result["chars"] == 50
    assert len(result["content"]) == 10


def test_prepare_markdown_display_rejects_outside_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KANBAN_OPS_WORKSPACE_ROOT", str(tmp_path))
    with pytest.raises(KanbanOpsError, match="workspace root"):
        prepare_markdown_display("/etc/passwd")
