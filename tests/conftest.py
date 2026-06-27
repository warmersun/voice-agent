import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def _test_env() -> None:
    os.environ.setdefault("LIVEKIT_URL", "wss://test.livekit.cloud")
    os.environ.setdefault("LIVEKIT_API_KEY", "test-key")
    os.environ.setdefault("LIVEKIT_API_SECRET", "test-secret")
    os.environ.setdefault("XAI_API_KEY", "test-xai-key")