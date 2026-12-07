"""Pre-recorded phone prompts, like a classic IVR.

The greeting is fixed text per language, so it is rendered once with Gemini TTS and
cached as 24 kHz mono PCM. Playing it when the call connects is instant and identical
every time; asking the realtime model to say it cost a model round trip and, in tests,
sometimes came out garbled or paraphrased.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from loguru import logger

from .config import Settings
from .domain import Domain

SAMPLE_RATE = 24000


def greeting_text(domain: Domain, profile: dict) -> str:
    greetings = domain.config["greetings"]
    pref = profile.get("preferred_language")
    return greetings[pref] if profile.get("known") and pref in greetings else greetings["bilingual"]


def greeting_audio(settings: Settings, domain: Domain, text: str) -> bytes | None:
    """PCM for the greeting, from the cache or rendered once. None if TTS is unavailable."""
    voice = settings.gemini_voice or "Charon"
    key = hashlib.sha1(f"{settings.tts_model}|{voice}|{text}".encode()).hexdigest()[:16]
    path: Path = domain.root / "data" / "audio" / f"greeting-{key}.pcm"
    if path.exists():
        return path.read_bytes()
    if not settings.gemini_api_key:
        return None
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=settings.gemini_api_key,
                              http_options={"api_version": settings.gemini_api_version})
        response = client.models.generate_content(
            model=settings.tts_model,
            contents=text,                       # only the words to speak: an instruction here gets spoken too
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)))))
        pcm = response.candidates[0].content.parts[0].inline_data.data
    except Exception as exc:
        logger.warning(f"Could not render greeting audio ({exc}); the model will greet instead.")
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pcm)
    return pcm
