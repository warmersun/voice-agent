from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from xai_image import XaiImageError, generate_grok_image


def test_generate_grok_image_decodes_b64_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    image_bytes = b"\xff\xd8\xfffake-jpeg"
    payload = {
        "data": [{"b64_json": base64.b64encode(image_bytes).decode("ascii")}],
    }

    response = MagicMock()
    response.read.return_value = json.dumps(payload).encode("utf-8")
    response.__enter__.return_value = response
    response.__exit__.return_value = False

    monkeypatch.setenv("XAI_API_KEY", "test-key")
    monkeypatch.setenv("XAI_IMAGE_MODEL", "grok-imagine-image")
    monkeypatch.setenv("XAI_IMAGE_ASPECT_RATIO", "16:9")
    monkeypatch.setenv("XAI_IMAGE_RESOLUTION", "1k")

    with patch("xai_image.urllib.request.urlopen", return_value=response) as urlopen:
        result = generate_grok_image("Educational map of the Persian Empire")

    assert result == image_bytes
    request = urlopen.call_args.args[0]
    body = json.loads(request.data.decode("utf-8"))
    assert request.get_header("Authorization") == "Bearer test-key"
    assert body["model"] == "grok-imagine-image"
    assert body["aspect_ratio"] == "16:9"
    assert body["resolution"] == "1k"
    assert body["response_format"] == "b64_json"
    assert body["n"] == 1
    assert body["prompt"] == "Educational map of the Persian Empire"


def test_generate_grok_image_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    with pytest.raises(XaiImageError, match="XAI_API_KEY"):
        generate_grok_image("test prompt")


def test_generate_grok_image_requires_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XAI_API_KEY", "test-key")
    with pytest.raises(XaiImageError, match="prompt"):
        generate_grok_image("   ")


def test_generate_grok_image_missing_data(monkeypatch: pytest.MonkeyPatch) -> None:
    response = MagicMock()
    response.read.return_value = json.dumps({"data": []}).encode("utf-8")
    response.__enter__.return_value = response
    response.__exit__.return_value = False

    monkeypatch.setenv("XAI_API_KEY", "test-key")
    with patch("xai_image.urllib.request.urlopen", return_value=response):
        with pytest.raises(XaiImageError, match="no image data"):
            generate_grok_image("test prompt")
