from __future__ import annotations

from pathlib import Path
import os

import pytest

from agent_config import bootstrap_agent_config, consume_config_arg, load_agent_config


def test_load_default_config() -> None:
    config = load_agent_config()
    assert config.system_prompt_path.name == "system_prompt.md"
    assert config.lessons_dir == "examples/learning"
    assert "list_lessons" in config.function_tools
    assert "create_slide" in config.function_tools
    assert "create_map_slide" not in config.function_tools
    assert config.provider_tools == ()
    assert "list_lessons" in config.greeting_instructions


def test_load_custom_config(tmp_path: Path) -> None:
    custom_prompt = tmp_path / "custom-prompt.md"
    custom_prompt.write_text("Hello {LESSONS_DIR}", encoding="utf-8")
    config_file = tmp_path / "agent.toml"
    config_file.write_text(
        f"""
system_prompt = "{custom_prompt.as_posix()}"
lessons_dir = "custom/lessons"
tools = ["list_lessons", "select_lesson"]
provider_tools = []
[greeting]
instructions = "Say hello."
""",
        encoding="utf-8",
    )

    config = load_agent_config(config_file)
    assert config.system_prompt_path == custom_prompt.resolve()
    assert config.lessons_dir == "custom/lessons"
    assert config.function_tools == ("list_lessons", "select_lesson")
    assert config.provider_tools == ()
    assert config.greeting_instructions == "Say hello."


def test_apply_sets_lessons_dir_from_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LESSONS_DIR", raising=False)
    config_file = tmp_path / "agent.toml"
    config_file.write_text('lessons_dir = "from/config"\n', encoding="utf-8")

    config = load_agent_config(config_file)
    config.apply()
    assert os.environ["LESSONS_DIR"] == "from/config"


def test_apply_config_overrides_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LESSONS_DIR", raising=False)
    monkeypatch.setenv("LESSONS_DIR", "from/dotenv")
    config_file = tmp_path / "agent.toml"
    config_file.write_text('lessons_dir = "from/config"\n', encoding="utf-8")

    config = load_agent_config(config_file)
    config.apply(lessons_dir_from_shell=None)
    assert os.environ["LESSONS_DIR"] == "from/config"


def test_apply_shell_lessons_dir_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file = tmp_path / "agent.toml"
    config_file.write_text('lessons_dir = "from/config"\n', encoding="utf-8")

    config = load_agent_config(config_file)
    config.apply(lessons_dir_from_shell="from/shell")
    assert os.environ["LESSONS_DIR"] == "from/shell"


def test_consume_config_arg_flag_form() -> None:
    argv = ["agent.py", "dev", "--config", "configs/custom.toml", "--reload"]
    path = consume_config_arg(argv)
    assert path == Path("configs/custom.toml")
    assert argv == ["agent.py", "dev", "--reload"]


def test_consume_config_arg_equals_form() -> None:
    argv = ["agent.py", "--config=configs/custom.toml", "dev"]
    path = consume_config_arg(argv)
    assert path == Path("configs/custom.toml")
    assert argv == ["agent.py", "dev"]


def test_consume_config_arg_before_subcommand() -> None:
    argv = ["agent.py", "--config", "agent.toml", "start"]
    path = consume_config_arg(argv)
    assert path == Path("agent.toml")
    assert argv == ["agent.py", "start"]


def test_consume_config_arg_missing_value() -> None:
    with pytest.raises(SystemExit, match="--config requires a path"):
        consume_config_arg(["agent.py", "dev", "--config"])


def test_consume_config_arg_absent() -> None:
    argv = ["agent.py", "dev"]
    assert consume_config_arg(argv) is None
    assert argv == ["agent.py", "dev"]


def test_unknown_tool_raises(tmp_path: Path) -> None:
    config_file = tmp_path / "agent.toml"
    config_file.write_text('tools = ["not_a_tool"]\n', encoding="utf-8")

    with pytest.raises(ValueError, match="Unknown tools tool"):
        load_agent_config(config_file)


def test_load_agent_cohost_config() -> None:
    config = load_agent_config(Path("agent-cohost.toml"))
    assert config.system_prompt_path.name == "system_prompt_cohost.md"
    assert config.lessons_dir == "examples/cohost"
    assert config.provider_tools == ("web_search", "x_search")
    assert "create_slide" in config.function_tools
    assert "co-host" in config.greeting_instructions.lower()


def test_load_agent_kanban_ops_config() -> None:
    config = load_agent_config(Path("agent-kanban-ops.toml"))
    assert config.system_prompt_path.name == "system_prompt_kanban_ops.md"
    assert config.provider_tools == ()
    assert "kanban_load_task" in config.function_tools
    assert "ops_add_contact_to_map" in config.function_tools
    assert "kanban_unblock" in config.function_tools
    assert "human-in-the-loop facilitator" in config.greeting_instructions.lower()