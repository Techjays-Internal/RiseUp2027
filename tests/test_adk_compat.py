"""ADK 2.16 only knows the newer live protocol for `gemini-3.*-live` names, so it sent
gemini-4-live camera frames in the deprecated `media` field and the model never saw them
(live probe 2026-12-04: a frame of eggs and toast was described as chicken and broccoli)."""

from google.adk.models.gemini_llm_connection import GeminiLlmConnection
from google.adk.utils import model_name_utils
from google.genai import types

import forkcast.adk_compat  # noqa: F401  (applies the patch)


class FakeSession:
    def __init__(self):
        self.calls = []

    async def send_realtime_input(self, **kwargs):
        self.calls.append(kwargs)


async def test_gemini_4_live_frames_and_audio_use_the_new_fields():
    session = FakeSession()
    conn = GeminiLlmConnection(session, model_version="gemini-4-live")
    await conn.send_realtime(types.Blob(mime_type="image/jpeg", data=b"jpeg"))
    await conn.send_realtime(types.Blob(mime_type="audio/pcm;rate=16000", data=b"pcm"))
    assert list(session.calls[0]) == ["video"]
    assert list(session.calls[1]) == ["audio"]


def test_versioned_gemini_4_live_names_are_covered():
    assert GeminiLlmConnection(
        FakeSession(), model_version="gemini-4-live-preview-12-2025"
    )._is_gemini_3_x_live


def test_other_models_are_unchanged():
    assert not GeminiLlmConnection(
        FakeSession(), model_version="gemini-2.5-flash-native-audio"
    )._is_gemini_3_x_live
    assert not GeminiLlmConnection(FakeSession(), model_version="gemini-4-live-translate")._is_gemini_3_x_live


def test_server_import_applies_the_patch():
    import subprocess
    import sys

    code = (
        "import forkcast.server\n"
        "from google.adk.models.gemini_llm_connection import GeminiLlmConnection as G\n"
        "assert getattr(G, '_forkcast_patched', False)"
    )
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


def test_shared_name_check_is_untouched_so_proactivity_is_still_sent():
    # basic.py strips `proactivity` for models this returns True for.
    assert model_name_utils._is_gemini_3_x_live("gemini-4-live") is False
