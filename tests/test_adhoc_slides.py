from __future__ import annotations

from pathlib import Path
import shutil
import sys

import pytest

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
LESSON_PATH = "sample-deck"


@pytest.fixture
def lessons_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "lessons"
    shutil.copytree(FIXTURES_DIR, root)
    monkeypatch.setenv("LESSONS_DIR", str(root))

    import importlib

    import adhoc_slides
    import lessons_repo

    importlib.reload(lessons_repo)
    importlib.reload(adhoc_slides)
    sys.modules["lessons_repo"] = lessons_repo
    sys.modules["adhoc_slides"] = adhoc_slides
    return root


@pytest.fixture
def adhoc(lessons_root: Path):
    import adhoc_slides

    return adhoc_slides


@pytest.fixture
def repo(lessons_root: Path):
    import lessons_repo

    return lessons_repo


def test_slugify(adhoc) -> None:
    assert adhoc.slugify("Persian Empire Extent") == "persian-empire-extent"
    assert adhoc.slugify("  ") == "slide"


def test_image_extension_detects_png(adhoc) -> None:
    assert adhoc.image_extension(b"\x89PNG\r\n\x1a\nrest") == ".png"


def test_image_extension_detects_jpeg(adhoc) -> None:
    assert adhoc.image_extension(b"\xff\xd8\xffrest") == ".jpg"


def test_save_adhoc_image_writes_png(adhoc, lessons_root: Path) -> None:
    image_bytes = b"\x89PNG\r\n\x1a\nfake-png"
    relative_path = adhoc.save_adhoc_image(
        LESSON_PATH,
        "custom-map",
        image_bytes,
    )

    assert relative_path == "ad-hoc/custom-map.png"
    saved = lessons_root / LESSON_PATH / relative_path
    assert saved.is_file()
    assert saved.read_bytes() == image_bytes


def test_save_adhoc_image_writes_under_adhoc_folder(adhoc, repo, lessons_root: Path) -> None:
    lesson_dir = lessons_root / LESSON_PATH
    index_before = (lesson_dir / "index.md").read_text(encoding="utf-8")
    sequence_before = [
        slide.folder_path for slide in repo.get_lesson_detail(LESSON_PATH).default_sequence
    ]

    image_bytes = b"\xff\xd8\xfftest-image"
    relative_path = adhoc.save_adhoc_image(
        LESSON_PATH,
        "persian-empire",
        image_bytes,
    )

    assert relative_path == "ad-hoc/persian-empire.jpg"
    saved = lesson_dir / relative_path
    assert saved.is_file()
    assert saved.read_bytes() == image_bytes

    assert (lesson_dir / "index.md").read_text(encoding="utf-8") == index_before
    sequence_after = [
        slide.folder_path for slide in repo.get_lesson_detail(LESSON_PATH).default_sequence
    ]
    assert sequence_after == sequence_before


def test_save_adhoc_image_avoids_filename_collision(adhoc) -> None:
    image_bytes = b"\xff\xd8\xfftest-image"
    first = adhoc.save_adhoc_image(LESSON_PATH, "collision-test", image_bytes)
    second = adhoc.save_adhoc_image(LESSON_PATH, "collision-test", image_bytes)

    assert first == "ad-hoc/collision-test.jpg"
    assert second == "ad-hoc/collision-test-2.jpg"


def test_adhoc_image_url(adhoc) -> None:
    url = adhoc.adhoc_image_url(LESSON_PATH, "ad-hoc/example.jpg")
    assert url == "/lessons/sample-deck/ad-hoc/example.jpg"
