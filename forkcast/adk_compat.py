"""Compatibility shim: run gemini-4-live on ADK's newer live protocol.

ADK 2.16 decides the live wire protocol from the model name and only recognises
`gemini-3.*-live`. For `gemini-4-live` it fell back to the pre-3.x protocol, which sends
camera frames and audio in the deprecated `media` field (the model never saw the frames)
and holds tool calls until the turn ends.

This flips the per-connection flag for gemini-4 live models only. It deliberately does NOT
patch `model_name_utils._is_gemini_3_x_live`, because ADK also uses that check to strip
`proactivity` from the request, which would switch proactive video off.

Remove once ADK recognises gemini-4 live models (google-adk is pinned in pyproject.toml).
"""

from google.adk.models.gemini_llm_connection import GeminiLlmConnection


def is_gemini_4_live(model_version: str | None) -> bool:
    name = (model_version or "").rsplit("/", 1)[-1]
    return name.startswith("gemini-4") and "-live" in name and "translate" not in name


if not getattr(GeminiLlmConnection, "_forkcast_patched", False):
    _original_init = GeminiLlmConnection.__init__

    def _init(self, *args, **kwargs):
        _original_init(self, *args, **kwargs)
        if is_gemini_4_live(getattr(self, "_model_version", None)):
            self._is_gemini_3_x_live = True

    GeminiLlmConnection.__init__ = _init
    GeminiLlmConnection._forkcast_patched = True
