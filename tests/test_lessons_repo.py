from __future__ import annotations

from pathlib import Path
import sys

import pytest

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
LESSON_PATH = "sample-deck"


@pytest.fixture(autouse=True)
def use_fixture_lessons(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LESSONS_DIR", str(FIXTURES_DIR))
    import lessons_repo

    sys.modules["lessons_repo"] = lessons_repo


@pytest.fixture
def repo():
    import lessons_repo

    return lessons_repo


def test_list_lessons(repo) -> None:
    lessons = repo.list_lessons()
    assert len(lessons) == 1
    assert lessons[0].path == LESSON_PATH
    assert lessons[0].title == "Sample History Deck"


def test_default_sequence_from_index(repo) -> None:
    detail = repo.get_lesson_detail(LESSON_PATH)
    paths = [slide.folder_path for slide in detail.default_sequence]
    assert paths == ["01-slide-intro", "02-slide-main", "03-slide-branch"]


def test_slide_meta_recommended_next_and_branches(repo) -> None:
    slide = repo.get_slide(LESSON_PATH, "01-slide-intro")
    assert slide.meta.recommended_next == "02-slide-main"
    assert slide.meta.caption == "Opening diagram for the sample lesson"
    assert slide.meta.visual_type == "diagram"

    assert len(slide.meta.branches) == 2
    branch, future = slide.meta.branches
    assert branch.topic == "Side story"
    assert branch.slide_path == "03-slide-branch"
    assert branch.exists is True
    assert future.topic == "Future topic"
    assert future.exists is False


def test_read_presenter_notes(repo) -> None:
    notes = repo.read_presenter_notes(LESSON_PATH, "01-slide-intro")
    assert "Welcome to the sample lesson" in notes


def test_serialize_slide_url(repo) -> None:
    slide = repo.get_slide(LESSON_PATH, "03-slide-branch")
    payload = repo.serialize_slide(LESSON_PATH, slide)
    assert payload["image_url"] == "/lessons/sample-deck/03-slide-branch/slide-image-branch.jpg"
    assert payload["visual_type"] == "portrait"


def test_get_next_slide_follows_recommended_next(repo) -> None:
    assert repo.get_next_slide_path(LESSON_PATH, None) == "01-slide-intro"
    assert repo.get_next_slide_path(LESSON_PATH, "01-slide-intro") == "02-slide-main"


def test_get_next_slide_fallback_when_recommended_missing(repo) -> None:
    # 02-slide-main recommends 99-slide-missing which does not exist
    assert repo.get_next_slide_path(LESSON_PATH, "02-slide-main") == "03-slide-branch"


def test_get_next_slide_at_end(repo) -> None:
    assert repo.get_next_slide_path(LESSON_PATH, "03-slide-branch") == "02-slide-main"


def test_get_slide_unknown_raises(repo) -> None:
    with pytest.raises(KeyError):
        repo.get_slide(LESSON_PATH, "99-slide-nope")


def test_default_sequence_skips_missing_slide_folders(
    repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson_dir = tmp_path / "partial-deck"
    lesson_dir.mkdir()
    (lesson_dir / "index.md").write_text(
        "# Partial Deck\n\n## Default sequence\n\n"
        "1. `01-slide-intro/`\n"
        "2. `02-slide-missing/`\n"
        "3. `03-slide-main/`\n",
        encoding="utf-8",
    )
    for folder in ("01-slide-intro", "03-slide-main"):
        slide_dir = lesson_dir / folder
        slide_dir.mkdir()
        (slide_dir / f"presenter-notes-{folder.split('-', 2)[2]}.md").write_text(
            "Notes.", encoding="utf-8"
        )
        (slide_dir / f"slide-meta-{folder.split('-', 2)[2]}.md").write_text(
            f"# {folder}\n", encoding="utf-8"
        )

    monkeypatch.setenv("LESSONS_DIR", str(tmp_path))
    detail = repo.get_lesson_detail("partial-deck")
    assert [slide.folder_path for slide in detail.default_sequence] == [
        "01-slide-intro",
        "03-slide-main",
    ]


def test_list_lessons_follows_symlinked_deck(
    repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "target-deck"
    target.mkdir()
    (target / "index.md").write_text(
        "# Linked Deck\n\n## Default sequence\n\n- `01-slide-intro/`\n",
        encoding="utf-8",
    )
    slide_dir = target / "01-slide-intro"
    slide_dir.mkdir()
    (slide_dir / "presenter-notes-intro.md").write_text("Notes.", encoding="utf-8")
    (slide_dir / "slide-meta-intro.md").write_text("# Intro\n", encoding="utf-8")

    lessons_root = tmp_path / "lessons"
    lessons_root.mkdir()
    (lessons_root / "linked-deck").symlink_to(target)

    monkeypatch.setenv("LESSONS_DIR", str(lessons_root))
    lessons = repo.list_lessons()
    assert len(lessons) == 1
    assert lessons[0].path == "linked-deck"
    assert lessons[0].title == "Linked Deck"


def test_parse_manifest_resources(repo) -> None:
    lesson_dir = repo.get_lesson_manifest_path(LESSON_PATH).parent
    index_markdown = (lesson_dir / "index.md").read_text(encoding="utf-8")
    resources = repo.parse_manifest_resources(index_markdown)
    paths = [resource.path for resource in resources]
    assert paths == ["resources/background.md", "references/legacy.md"]


def test_list_lesson_resources(repo) -> None:
    resources = repo.list_lesson_resources(LESSON_PATH)
    assert [resource.path for resource in resources] == [
        "resources/background.md",
        "references/legacy.md",
    ]
    assert resources[0].label == "Background reading"
    assert resources[0].description == "supporting context for presenters"


def test_read_lesson_resource(repo) -> None:
    content = repo.read_lesson_resource(LESSON_PATH, "resources/background.md")
    assert "Synthetic background material" in content


def test_read_lesson_resource_rejects_unlisted_path(repo) -> None:
    with pytest.raises(KeyError):
        repo.read_lesson_resource(LESSON_PATH, "resources/not-in-manifest.md")


def test_read_lesson_resource_rejects_disallowed_prefix(repo) -> None:
    with pytest.raises(ValueError):
        repo.read_lesson_resource(LESSON_PATH, "ad-hoc/notes.md")


def test_numbered_slide_image_resolves(
    repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson_dir = tmp_path / "numbered-images"
    lesson_dir.mkdir()
    (lesson_dir / "index.md").write_text(
        "# Numbered Images\n\n## Default sequence\n\n- `01-slide-intro/`\n",
        encoding="utf-8",
    )
    slide_dir = lesson_dir / "01-slide-intro"
    slide_dir.mkdir()
    (slide_dir / "01-slide-image-intro.png").write_bytes(b"png")
    (slide_dir / "presenter-notes-intro.md").write_text("Notes.", encoding="utf-8")
    (slide_dir / "slide-meta-intro.md").write_text("# Intro\n", encoding="utf-8")

    monkeypatch.setenv("LESSONS_DIR", str(tmp_path))
    slide = repo.get_slide("numbered-images", "01-slide-intro")
    assert slide.image_path == "01-slide-intro/01-slide-image-intro.png"


def test_branch_slide_folder_loadable(
    repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson_dir = tmp_path / "branch-deck"
    lesson_dir.mkdir()
    (lesson_dir / "index.md").write_text(
        "# Branch Deck\n\n## Default sequence\n\n- `01-slide-intro/`\n",
        encoding="utf-8",
    )
    main_dir = lesson_dir / "01-slide-intro"
    main_dir.mkdir()
    (main_dir / "presenter-notes-intro.md").write_text("Notes.", encoding="utf-8")
    (main_dir / "slide-meta-intro.md").write_text("# Intro\n", encoding="utf-8")
    (main_dir / "slide-image-intro.png").write_bytes(b"png")

    branch_dir = lesson_dir / "slide-extra"
    branch_dir.mkdir()
    (branch_dir / "slide-image-extra.jpg").write_bytes(b"jpeg")
    (branch_dir / "presenter-notes-extra.md").write_text(
        "Branch notes.", encoding="utf-8"
    )
    (branch_dir / "slide-meta-extra.md").write_text("# Extra\n", encoding="utf-8")

    monkeypatch.setenv("LESSONS_DIR", str(tmp_path))
    detail = repo.get_lesson_detail("branch-deck")
    assert "slide-extra" not in [s.folder_path for s in detail.default_sequence]
    branch = repo.get_slide("branch-deck", "slide-extra")
    assert branch.image_path == "slide-extra/slide-image-extra.jpg"
    assert branch.order == 0


def test_branch_slide_path_in_meta_branches(
    repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson_dir = tmp_path / "branch-meta"
    lesson_dir.mkdir()
    (lesson_dir / "index.md").write_text(
        "# Branch Meta\n\n## Default sequence\n\n- `01-slide-intro/`\n",
        encoding="utf-8",
    )
    intro_dir = lesson_dir / "01-slide-intro"
    intro_dir.mkdir()
    (intro_dir / "presenter-notes-intro.md").write_text("Notes.", encoding="utf-8")
    (intro_dir / "slide-meta-intro.md").write_text(
        "# Intro\n\n## Next topics (branches)\n\n"
        "| Topic | Slide (if exists) | Notes |\n"
        "|-------|-------------------|-------|\n"
        "| Side story | `../slide-side-story/` | Optional |\n",
        encoding="utf-8",
    )
    (intro_dir / "slide-image-intro.png").write_bytes(b"png")

    side_dir = lesson_dir / "slide-side-story"
    side_dir.mkdir()
    (side_dir / "slide-image-side-story.png").write_bytes(b"png")
    (side_dir / "presenter-notes-side-story.md").write_text("Side.", encoding="utf-8")
    (side_dir / "slide-meta-side-story.md").write_text("# Side\n", encoding="utf-8")

    monkeypatch.setenv("LESSONS_DIR", str(tmp_path))
    intro = repo.get_slide("branch-meta", "01-slide-intro")
    branch = intro.meta.branches[0]
    assert branch.slide_path == "slide-side-story"
    assert branch.exists is True
