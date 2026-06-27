from __future__ import annotations

import re
from datetime import datetime, UTC
from pathlib import Path

from lessons_repo import get_lessons_dir, lesson_resource_url

ADHOC_DIR = "ad-hoc"
SLUG_PATTERN = re.compile(r"[^a-z0-9]+")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"


def slugify(text: str) -> str:
    slug = SLUG_PATTERN.sub("-", text.strip().lower()).strip("-")
    return slug or "slide"


def _resolve_lesson_dir(lesson_path: str) -> Path:
    normalized = lesson_path.strip().replace("\\", "/").lstrip("/")
    if not normalized or ".." in Path(normalized).parts:
        raise ValueError(f"Invalid lesson path: {lesson_path}")

    lessons_root = get_lessons_dir()
    candidate = (lessons_root / normalized).resolve()
    if lessons_root not in candidate.parents and candidate != lessons_root:
        raise ValueError(f"Lesson path escapes lessons directory: {lesson_path}")
    if not candidate.is_dir():
        raise FileNotFoundError(f"Lesson not found: {lesson_path}")
    return candidate


def image_extension(image_bytes: bytes) -> str:
    if image_bytes.startswith(PNG_MAGIC):
        return ".png"
    if image_bytes.startswith(JPEG_MAGIC):
        return ".jpg"
    return ".jpg"


def _unique_filename(adhoc_dir: Path, slug: str, extension: str) -> str:
    candidate = f"{slug}{extension}"
    if not (adhoc_dir / candidate).exists():
        return candidate

    suffix = 2
    while (adhoc_dir / f"{slug}-{suffix}{extension}").exists():
        suffix += 1
        if suffix > 99:
            break

    if suffix <= 99:
        return f"{slug}-{suffix}{extension}"

    timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"{timestamp}-{slug}{extension}"


def save_adhoc_image(lesson_path: str, slug: str, image_bytes: bytes) -> str:
    """Save image bytes under `<lesson>/ad-hoc/` and return the relative path."""
    if not image_bytes:
        raise ValueError("Image bytes must not be empty.")

    lesson_dir = _resolve_lesson_dir(lesson_path)
    adhoc_dir = lesson_dir / ADHOC_DIR
    adhoc_dir.mkdir(parents=True, exist_ok=True)

    extension = image_extension(image_bytes)
    filename = _unique_filename(adhoc_dir, slugify(slug), extension)
    target = adhoc_dir / filename
    target.write_bytes(image_bytes)
    return f"{ADHOC_DIR}/{filename}"


def adhoc_image_url(lesson_path: str, relative_path: str) -> str:
    return lesson_resource_url(lesson_path, relative_path)
