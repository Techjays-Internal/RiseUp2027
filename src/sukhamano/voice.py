"""Voice notes to text, on this machine (D-113).

WhatsApp sends a voice note as an OGG/Opus file. faster-whisper (Whisper "small", int8 on the CPU) turns
it into text here, so the audio never leaves the machine and there is no new API key. Hindi and
Hinglish notes are also translated to English, and the reader gets both: the red-flag keywords are
written in English and romanized Hindi, so "सीने में दर्द" alone would slip past them.

The text then goes through exactly the same path as a typed reply. A note with no clear speech is
"unclear": the agent asks again and never treats it as taken.
"""

import io
import os
import threading
import time

from . import trace

MODEL_NAME = os.getenv("SUKHAMANO_WHISPER_MODEL", "small")
NO_SPEECH = 0.6     # Whisper's own no-speech probability above which a segment is noise, not words
MIN_LOGPROB = -1.0  # average log-probability below which the words are a guess

_model = None
_lock = threading.Lock()


def _load():
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel  # imported here: loading takes ~2 s and 460 MB once

            _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")
    return _model


def _segments(source, task: str) -> tuple[list, object]:
    # The elder's name as a hotword: without it "Amma" came out as "Amart", and a family voice question on
    # a shared phone was routed as the elder's reply (D-113).
    from .graph import people

    segments, info = _load().transcribe(source, task=task, beam_size=5, condition_on_previous_text=False,
                                        vad_filter=True, hotwords=people()["elder"])
    return list(segments), info


def transcribe(audio: bytes | str) -> dict:
    """{"text", "english", "language", "unclear", "ms"} for a voice note (bytes or a file path).
    english is the English translation for a non-English note, else the text itself."""
    t0 = time.perf_counter()
    source = io.BytesIO(audio) if isinstance(audio, bytes) else audio
    segments, info = _segments(source, "transcribe")
    heard = [s for s in segments if s.no_speech_prob < NO_SPEECH and s.text.strip()]
    text = " ".join(s.text.strip() for s in heard).strip()
    unclear = not text or sum(s.avg_logprob for s in heard) / len(heard) < MIN_LOGPROB
    english = text
    if text and not unclear and info.language != "en":
        if isinstance(source, io.BytesIO):
            source.seek(0)
        english = " ".join(s.text.strip() for s in _segments(source, "translate")[0]).strip() or text
    out = {"text": text, "english": english, "language": info.language, "unclear": unclear,
           "ms": round((time.perf_counter() - t0) * 1000, 1)}
    trace.write("voice", "transcribe", model=MODEL_NAME, **out)
    return out


def reader_text(heard: dict) -> str:
    """What the reader sees: the words, plus the English translation when the note was not in English."""
    if heard["english"] and heard["english"] != heard["text"]:
        return f"{heard['text']} ({heard['english']})"
    return heard["text"]


def heard_line(heard: dict) -> str:
    """The line sent back first, so a wrong transcription is visible at once."""
    if heard["unclear"]:
        return "🎙️ Sorry, I couldn't hear that clearly. Please tap a button, type, or send the voice note again."
    return f"🎙️ I heard: “{heard['text']}”"
