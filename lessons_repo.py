from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
import re


@dataclass(frozen=True)
class LessonSummary:
    path: str
    title: str
    manifest: str


@dataclass(frozen=True)
class SlideBranch:
    topic: str
    slide_path: str | None
    notes: str
    exists: bool


@dataclass(frozen=True)
class SlideMeta:
    title: str
    recommended_next: str | None
    branches: tuple[SlideBranch, ...]
    visual_file: str | None
    visual_type: str | None
    caption: str | None


@dataclass(frozen=True)
class Slide:
    order: int
    slug: str
    folder_path: str
    title: str
    meta: SlideMeta
    image_path: str | None
    presenter_notes_path: str


@dataclass(frozen=True)
class LessonDetail:
    path: str
    title: str
    default_sequence: tuple[Slide, ...]
    slides_by_path: dict[str, Slide]


@dataclass(frozen=True)
class ManifestResource:
    path: str
    label: str
    description: str


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_LESSONS_DIR = "examples/learning"


def lessons_dir_display() -> str:
    raw = os.getenv("LESSONS_DIR", DEFAULT_LESSONS_DIR).strip()
    if not raw:
        raw = DEFAULT_LESSONS_DIR
    return raw.rstrip("/").replace("\\", "/")


def get_lessons_dir() -> Path:
    raw = os.getenv("LESSONS_DIR", DEFAULT_LESSONS_DIR).strip()
    if not raw:
        raw = DEFAULT_LESSONS_DIR
    path = Path(raw)
    if not path.is_absolute():
        path = (BASE_DIR / path).resolve()
    else:
        path = path.resolve()
    return path
ORDER_SLIDE_DIR_PATTERN = re.compile(r"^(\d+)-slide-(.+)$")
BRANCH_SLIDE_DIR_PATTERN = re.compile(r"^slide-([a-z0-9-]+)$")
SLIDE_PATH_PATTERN = re.compile(r"(\d+-slide-[a-z0-9-]+)")
BRANCH_SLIDE_PATH_PATTERN = re.compile(r"(slide-[a-z0-9-]+)")
BACKTICK_PATH_PATTERN = re.compile(r"`([^`]+)`")
MARKDOWN_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
META_KEY_PATTERN = re.compile(r"^\*\*([^*]+)\*\*:\s*(.+)$")
RESOURCE_PATH_PREFIXES = ("resources/", "references/")
SLIDE_IMAGE_FILENAME_PATTERN = re.compile(
    r"(?:\d+-slide-image-|slide-image-)[a-z0-9.-]+\.(?:png|jpg|jpeg|webp)",
    re.IGNORECASE,
)
SLIDE_IMAGE_FILE_PATTERN = re.compile(
    r"^(?:\d+-slide-image-|slide-image-)[a-z0-9.-]+\.(?:png|jpg|jpeg|webp)$",
    re.IGNORECASE,
)
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")


def _lesson_path_relative(path: Path) -> str:
    return path.relative_to(get_lessons_dir()).as_posix()


def _validate_relative_path(relative_path: str) -> str:
    normalized = relative_path.strip().replace("\\", "/").lstrip("/")
    if not normalized:
        raise ValueError("Path must not be empty")
    parts = Path(normalized).parts
    if ".." in parts:
        raise ValueError(f"Invalid path: {relative_path}")
    return normalized.rstrip("/")


def _extract_title(markdown: str, fallback: str) -> str:
    for line in markdown.splitlines():
        if line.startswith("# "):
            return line[2:].strip() or fallback
    return fallback


def _is_slide_path(path: str) -> bool:
    return bool(
        ORDER_SLIDE_DIR_PATTERN.match(path) or BRANCH_SLIDE_DIR_PATTERN.match(path)
    )


def _parse_slide_folder(folder_name: str) -> tuple[int, str]:
    match = ORDER_SLIDE_DIR_PATTERN.match(folder_name)
    if match:
        return int(match.group(1)), match.group(2)
    match = BRANCH_SLIDE_DIR_PATTERN.match(folder_name)
    if match:
        return 0, match.group(1)
    raise ValueError(
        f"Slide folder must match NN-slide-<slug> or slide-<slug>: {folder_name}"
    )


def _parse_order_from_folder(folder_name: str) -> int:
    order, _ = _parse_slide_folder(folder_name)
    return order


def _slug_from_folder(folder_name: str) -> str:
    _, slug = _parse_slide_folder(folder_name)
    return slug


def _is_branch_slide_folder(folder_name: str) -> bool:
    return bool(BRANCH_SLIDE_DIR_PATTERN.match(folder_name))


def _discover_branch_slide_folders(lesson_dir: Path) -> list[str]:
    folders: list[str] = []
    for path in sorted(lesson_dir.iterdir()):
        if path.is_dir() and BRANCH_SLIDE_DIR_PATTERN.match(path.name):
            folders.append(path.name)
    return folders


def _normalize_slide_path(raw: str) -> str:
    cleaned = raw.strip().replace("\\", "/")
    cleaned = cleaned.removeprefix("../").strip("/")
    if cleaned.endswith("/"):
        cleaned = cleaned[:-1]
    return cleaned


def _extract_slide_paths_from_line(line: str) -> list[str]:
    paths: list[str] = []
    for match in BACKTICK_PATH_PATTERN.finditer(line):
        candidate = _normalize_slide_path(match.group(1))
        if _is_slide_path(candidate) and candidate not in paths:
            paths.append(candidate)
    for match in SLIDE_PATH_PATTERN.finditer(line):
        if match.group(1) not in paths:
            paths.append(match.group(1))
    for match in BRANCH_SLIDE_PATH_PATTERN.finditer(line):
        candidate = match.group(1)
        if candidate not in paths:
            paths.append(candidate)
    return paths


def _parse_default_sequence(index_markdown: str, lesson_dir: Path) -> list[str]:
    entries: list[str] = []
    in_section = False

    for line in index_markdown.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("## default sequence"):
            in_section = True
            continue
        if in_section and stripped.startswith("## "):
            break
        if not in_section:
            continue
        if not stripped or stripped.startswith("|"):
            continue
        for path in _extract_slide_paths_from_line(line):
            if path not in entries:
                entries.append(path)

    if entries:
        validated: list[str] = []
        for path in entries:
            slide_dir = lesson_dir / path
            if slide_dir.is_dir():
                validated.append(path)
        if validated:
            return validated

    discovered: list[tuple[int, str]] = []
    for path in sorted(lesson_dir.iterdir()):
        if not path.is_dir():
            continue
        try:
            order = _parse_order_from_folder(path.name)
        except ValueError:
            continue
        discovered.append((order, path.name))

    discovered.sort(key=lambda item: (item[0], item[1]))
    return [folder for _, folder in discovered]


def _section_content(text: str, heading: str) -> str:
    lines = text.splitlines()
    in_section = False
    collected: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.lower() == heading.lower():
            in_section = True
            continue
        if in_section and stripped.startswith("## "):
            break
        if in_section:
            collected.append(line)

    return "\n".join(collected).strip()


def _parse_meta_branches(section_text: str) -> tuple[SlideBranch, ...]:
    branches: list[SlideBranch] = []
    for line in section_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or stripped.startswith("|---"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 3:
            continue
        if cells[0].lower() in {"topic", "---"}:
            continue

        topic = cells[0]
        slide_cell = cells[1]
        notes = cells[2] if len(cells) > 2 else ""

        not_authored = "not yet authored" in slide_cell.lower()
        slide_path: str | None = None
        exists = False

        if not_authored:
            exists = False
        else:
            extracted = _extract_slide_paths_from_line(slide_cell)
            if extracted:
                slide_path = extracted[0]
                exists = True
            elif slide_cell.strip() and slide_cell.strip() != "*(not yet authored)*":
                slide_path = _normalize_slide_path(slide_cell)
                exists = bool(_is_slide_path(slide_path or ""))

        branches.append(
            SlideBranch(
                topic=topic,
                slide_path=slide_path,
                notes=notes,
                exists=exists,
            )
        )

    return tuple(branches)


def _parse_slide_meta(meta_text: str, fallback_title: str) -> SlideMeta:
    title = _extract_title(meta_text, fallback_title)

    recommended_next: str | None = None
    rec_section = _section_content(meta_text, "## Recommended next")
    if rec_section:
        paths = _extract_slide_paths_from_line(rec_section)
        if paths:
            recommended_next = paths[0]

    branches = _parse_meta_branches(
        _section_content(meta_text, "## Next topics (branches)")
    )

    visual_file: str | None = None
    visual_type: str | None = None
    caption: str | None = None
    visual_section = _section_content(meta_text, "## Visual")
    for line in visual_section.splitlines():
        stripped = line.strip().lstrip("-").strip()
        match = META_KEY_PATTERN.match(stripped)
        if not match:
            continue
        key, value = match.group(1).strip().lower(), match.group(2).strip()
        if key == "file":
            visual_file = value
        elif key == "type":
            visual_type = value
        elif key == "caption":
            caption = value

    return SlideMeta(
        title=title,
        recommended_next=recommended_next,
        branches=branches,
        visual_file=visual_file,
        visual_type=visual_type,
        caption=caption,
    )


def _slide_images_in_dir(slide_dir: Path) -> list[str]:
    names = [
        path.name
        for path in slide_dir.iterdir()
        if path.is_file() and SLIDE_IMAGE_FILE_PATTERN.match(path.name)
    ]
    return sorted(names)


def _image_names_from_visual_file(visual_file: str | None) -> list[str]:
    if not visual_file:
        return []
    return SLIDE_IMAGE_FILENAME_PATTERN.findall(visual_file)


def _resolve_slide_image(
    slide_dir: Path,
    slug: str,
    *,
    order: int = 0,
    is_branch_folder: bool = False,
    visual_file: str | None = None,
) -> str | None:
    if not is_branch_folder and order > 0:
        for ext in IMAGE_EXTENSIONS:
            numbered = slide_dir / f"{order:02d}-slide-image-{slug}{ext}"
            if numbered.is_file():
                return numbered.name

    for ext in IMAGE_EXTENSIONS:
        candidate = slide_dir / f"slide-image-{slug}{ext}"
        if candidate.is_file():
            return candidate.name

    for name in _image_names_from_visual_file(visual_file):
        if (slide_dir / name).is_file():
            return name

    available = _slide_images_in_dir(slide_dir)
    if available:
        return available[0]

    return None


def _build_slide(lesson_dir: Path, folder_path: str) -> Slide:
    slide_dir = lesson_dir / folder_path
    if not slide_dir.is_dir():
        raise FileNotFoundError(f"Slide folder not found: {folder_path}")

    order, slug = _parse_slide_folder(slide_dir.name)
    is_branch = _is_branch_slide_folder(slide_dir.name)

    meta_path = slide_dir / f"slide-meta-{slug}.md"
    notes_path = slide_dir / f"presenter-notes-{slug}.md"
    fallback_title = slug.replace("-", " ").title()

    if meta_path.is_file():
        meta = _parse_slide_meta(meta_path.read_text(encoding="utf-8"), fallback_title)
    else:
        meta = SlideMeta(
            title=fallback_title,
            recommended_next=None,
            branches=(),
            visual_file=None,
            visual_type=None,
            caption=None,
        )

    image_name = _resolve_slide_image(
        slide_dir,
        slug,
        order=order,
        is_branch_folder=is_branch,
        visual_file=meta.visual_file,
    )
    image_path = f"{folder_path}/{image_name}" if image_name else None

    presenter_notes_path = (
        f"{folder_path}/{notes_path.name}" if notes_path.is_file() else ""
    )

    return Slide(
        order=order,
        slug=slug,
        folder_path=folder_path,
        title=meta.title,
        meta=meta,
        image_path=image_path,
        presenter_notes_path=presenter_notes_path,
    )


def _resolve_lesson(lesson_path: str) -> Path:
    normalized = _validate_relative_path(lesson_path)
    lessons_root = get_lessons_dir()
    candidate = lessons_root / normalized

    try:
        candidate.relative_to(lessons_root)
    except ValueError:
        raise ValueError(f"Lesson path escapes lessons directory: {lesson_path}")

    if not candidate.is_dir():
        raise FileNotFoundError(f"Lesson not found: {lesson_path}")

    return candidate


def get_lesson_detail(lesson_path: str) -> LessonDetail:
    lesson_dir = _resolve_lesson(lesson_path)
    lesson_path_key = _lesson_path_relative(lesson_dir)

    index_path = lesson_dir / "index.md"
    if not index_path.exists():
        raise FileNotFoundError(f"Lesson manifest not found: {lesson_path_key}/index.md")

    index_markdown = index_path.read_text(encoding="utf-8")
    fallback_title = lesson_dir.name.replace("-", " ").title()
    title = _extract_title(index_markdown, fallback_title)

    folder_paths = _parse_default_sequence(index_markdown, lesson_dir)
    if not folder_paths:
        raise ValueError(
            f"No slide folders found in lesson {lesson_path_key}. "
            "Re-author as a slide deck (NN-slide-<slug>/ folders)."
        )

    slides = tuple(_build_slide(lesson_dir, path) for path in folder_paths)
    slides_by_path = {slide.folder_path: slide for slide in slides}
    for branch_folder in _discover_branch_slide_folders(lesson_dir):
        if branch_folder not in slides_by_path:
            slides_by_path[branch_folder] = _build_slide(lesson_dir, branch_folder)

    return LessonDetail(
        path=lesson_path_key,
        title=title,
        default_sequence=slides,
        slides_by_path=slides_by_path,
    )


def list_lessons() -> list[LessonSummary]:
    lessons_root = get_lessons_dir()
    if not lessons_root.exists():
        return []

    lessons: list[LessonSummary] = []

    for path in sorted(p for p in lessons_root.iterdir() if p.is_dir()):
        if not (path / "index.md").exists():
            continue
        has_slides = any(
            child.is_dir() and ORDER_SLIDE_DIR_PATTERN.match(child.name)
            for child in path.iterdir()
        )
        if not has_slides:
            continue
        try:
            detail = get_lesson_detail(_lesson_path_relative(path))
        except (FileNotFoundError, ValueError):
            continue
        lessons.append(
            LessonSummary(
                path=detail.path,
                title=detail.title,
                manifest="index.md",
            )
        )

    return sorted(lessons, key=lambda item: item.path)


def get_lesson_manifest_path(lesson_path: str) -> Path:
    lesson_dir = _resolve_lesson(lesson_path)
    index_path = lesson_dir / "index.md"
    if index_path.exists():
        return index_path
    raise FileNotFoundError(f"Lesson not found: {lesson_path}")


def get_slide(lesson_path: str, slide_path: str) -> Slide:
    normalized = _validate_relative_path(slide_path)
    detail = get_lesson_detail(lesson_path)
    slide = detail.slides_by_path.get(normalized)
    if slide is None:
        raise KeyError(f"Slide not found: {slide_path} in lesson {lesson_path}")
    return slide


def read_presenter_notes(lesson_path: str, slide_path: str) -> str:
    slide = get_slide(lesson_path, slide_path)
    if not slide.presenter_notes_path:
        return ""
    lesson_dir = _resolve_lesson(lesson_path)
    notes_file = lesson_dir / slide.presenter_notes_path
    if not notes_file.is_file():
        return ""
    return notes_file.read_text(encoding="utf-8")


def read_lesson_presenter_notes(lesson_path: str) -> str:
    detail = get_lesson_detail(lesson_path)
    parts: list[str] = []
    for slide in detail.default_sequence:
        content = read_presenter_notes(lesson_path, slide.folder_path)
        if content.strip():
            parts.append(content)
    return "\n\n".join(parts)


def get_next_slide_path(lesson_path: str, current_slide_path: str | None) -> str | None:
    detail = get_lesson_detail(lesson_path)
    sequence = detail.default_sequence
    if not sequence:
        return None

    if current_slide_path is None:
        return sequence[0].folder_path

    current = detail.slides_by_path.get(current_slide_path)
    if current is None:
        return sequence[0].folder_path

    if current.meta.recommended_next:
        recommended = current.meta.recommended_next
        if recommended in detail.slides_by_path:
            return recommended

    folder_paths = [slide.folder_path for slide in sequence]
    try:
        index = folder_paths.index(current_slide_path)
    except ValueError:
        return sequence[0].folder_path

    if index + 1 >= len(folder_paths):
        return None
    return folder_paths[index + 1]


def _is_allowed_resource_path(path: str) -> bool:
    normalized = path.strip().replace("\\", "/").lstrip("/")
    if not normalized.endswith(".md"):
        return False
    return any(normalized.startswith(prefix) for prefix in RESOURCE_PATH_PREFIXES)


def _description_after_link(line: str, link_end: int) -> str:
    after = line[link_end:].strip()
    if after.startswith("—"):
        return after[1:].strip()
    if after.startswith("-"):
        return after[1:].strip()
    return ""


def parse_manifest_resources(index_markdown: str) -> tuple[ManifestResource, ...]:
    seen: set[str] = set()
    resources: list[ManifestResource] = []

    for line in index_markdown.splitlines():
        for match in MARKDOWN_LINK_PATTERN.finditer(line):
            label = match.group(1).strip().strip("`")
            href = match.group(2).strip()
            if not _is_allowed_resource_path(href):
                continue
            try:
                path = _validate_relative_path(href)
            except ValueError:
                continue
            if path in seen:
                continue
            seen.add(path)
            resources.append(
                ManifestResource(
                    path=path,
                    label=label,
                    description=_description_after_link(line, match.end()),
                )
            )

    return tuple(resources)


def list_lesson_resources(lesson_path: str) -> list[ManifestResource]:
    lesson_dir = _resolve_lesson(lesson_path)
    index_path = lesson_dir / "index.md"
    if not index_path.is_file():
        raise FileNotFoundError(f"Lesson manifest not found: {lesson_path}/index.md")

    resources = parse_manifest_resources(index_path.read_text(encoding="utf-8"))
    return [resource for resource in resources if (lesson_dir / resource.path).is_file()]


def read_lesson_resource(lesson_path: str, resource_path: str) -> str:
    normalized = _validate_relative_path(resource_path)
    if not _is_allowed_resource_path(normalized):
        raise ValueError(f"Resource path not allowed: {resource_path}")

    lesson_dir = _resolve_lesson(lesson_path)
    index_path = lesson_dir / "index.md"
    if not index_path.is_file():
        raise FileNotFoundError(f"Lesson manifest not found: {lesson_path}/index.md")

    allowed = {resource.path for resource in parse_manifest_resources(
        index_path.read_text(encoding="utf-8")
    )}
    if normalized not in allowed:
        raise KeyError(f"Resource not listed in index.md: {resource_path}")

    file_path = lesson_dir / normalized
    if not file_path.is_file():
        raise FileNotFoundError(f"Resource file not found: {resource_path}")

    return file_path.read_text(encoding="utf-8")


def lesson_resource_url(lesson_path: str, relative_path: str) -> str:
    lesson = _validate_relative_path(lesson_path)
    resource = _validate_relative_path(relative_path)
    return f"/lessons/{lesson}/{resource}"


def serialize_slide(
    lesson_path: str,
    slide: Slide,
    *,
    include_notes: bool = False,
) -> dict:
    payload = {
        "slide_path": slide.folder_path,
        "order": slide.order,
        "title": slide.title,
        "caption": slide.meta.caption or "",
        "image_url": (
            lesson_resource_url(lesson_path, slide.image_path)
            if slide.image_path
            else ""
        ),
        "visual_type": slide.meta.visual_type or "",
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
    if include_notes:
        payload["presenter_notes"] = read_presenter_notes(lesson_path, slide.folder_path)
    return payload
