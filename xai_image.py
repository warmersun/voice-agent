from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

XAI_IMAGES_URL = "https://api.x.ai/v1/images/generations"
DEFAULT_MODEL = "grok-imagine-image"
DEFAULT_ASPECT_RATIO = "16:9"
DEFAULT_RESOLUTION = "1k"


class XaiImageError(Exception):
    """Raised when xAI image generation fails."""


def _env(name: str, default: str) -> str:
    value = os.getenv(name, default).strip()
    return value or default


def generate_grok_image(
    prompt: str,
    *,
    model: str | None = None,
    aspect_ratio: str | None = None,
    resolution: str | None = None,
) -> bytes:
    """Generate an image with xAI Grok Imagine (Fast mode by default)."""
    api_key = os.getenv("XAI_API_KEY", "").strip()
    if not api_key:
        raise XaiImageError("XAI_API_KEY is not configured.")

    cleaned_prompt = prompt.strip()
    if not cleaned_prompt:
        raise XaiImageError("Image prompt must not be empty.")

    payload = {
        "model": model or _env("XAI_IMAGE_MODEL", DEFAULT_MODEL),
        "prompt": cleaned_prompt,
        "aspect_ratio": aspect_ratio or _env("XAI_IMAGE_ASPECT_RATIO", DEFAULT_ASPECT_RATIO),
        "resolution": resolution or _env("XAI_IMAGE_RESOLUTION", DEFAULT_RESOLUTION),
        "response_format": "b64_json",
        "n": 1,
    }

    request = urllib.request.Request(
        XAI_IMAGES_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise XaiImageError(f"xAI image API HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise XaiImageError(f"xAI image API request failed: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise XaiImageError("xAI image API returned invalid JSON.") from exc

    data = body.get("data")
    if not isinstance(data, list) or not data:
        raise XaiImageError("xAI image API returned no image data.")

    first = data[0]
    if not isinstance(first, dict):
        raise XaiImageError("xAI image API returned malformed image data.")

    b64_json = first.get("b64_json")
    if not isinstance(b64_json, str) or not b64_json.strip():
        raise XaiImageError("xAI image API returned no b64_json image payload.")

    try:
        return base64.b64decode(b64_json, validate=True)
    except ValueError as exc:
        raise XaiImageError("xAI image API returned invalid base64 image data.") from exc
