"""Narration clips for the demo video: one clip per caption line, synthesised offline.

    # Kokoro-82M (default; local neural TTS, Apache-2.0, hexgrad/Kokoro-82M)
    uv run --no-project --python 3.12 --with kokoro --with soundfile --with "misaki[en]" \
        --with imageio-ffmpeg python scripts/demo_video/audio.py WORK
    # macOS `say` fallback
    uv run --with imageio-ffmpeg python scripts/demo_video/audio.py WORK --engine say

Engine, voice and speed come from the flags, else env (TELLTALE_VIDEO_ENGINE, _VOICE, _SPEED),
else narration.json. A line in narration.json is either the caption text or
{"text": caption, "say": spoken text} (numbers and acronyms spelled out for the voice only).
Each clip is trimmed of leading/trailing silence, high-passed at 70 Hz and loudness-normalised
with two-pass linear loudnorm (-16 LUFS, true peak -1.5 dBTP) to 48 kHz mono.
Writes WORK/audio/<seg>-<n>.wav and WORK/durations.json, which
record.mjs reads to pace the browser session.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg

HERE = Path(__file__).resolve().parent
FF = imageio_ffmpeg.get_ffmpeg_exe()
TRIM = "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.03"
PRE = f"{TRIM},areverse,{TRIM},areverse,highpass=f=70"
LOUD = "loudnorm=I=-16:TP=-1.5:LRA=11"
# soxr isn't in the imageio-ffmpeg build: swr at its highest-quality settings
RESAMPLE = "aresample=48000:resampler=swr:filter_size=64:phase_shift=10:precision=28:cheby=1"


def clean(raw: Path, wav: Path) -> None:
    """Trim silence, 70 Hz high-pass, two-pass *linear* loudnorm (-16 LUFS), 48 kHz mono."""
    err = subprocess.run(
        [
            FF,
            "-hide_banner",
            "-i",
            str(raw),
            "-af",
            f"{PRE},{LOUD}:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stderr
    m = json.loads(err[err.rindex("{") : err.rindex("}") + 1])
    measured = (
        f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
        f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
    )
    subprocess.run(
        [FF, "-y", "-loglevel", "error", "-i", str(raw),
         "-af", f"{PRE},{LOUD}:{measured},{RESAMPLE}", "-ac", "1", "-c:a", "pcm_s24le", str(wav)],
        check=True,
    )  # fmt: skip


def kokoro_engine(voice: str, speed: float, lang: str):
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    pipe = KPipeline(lang_code=lang)

    def synth(text: str, out: Path) -> None:
        chunks = [a for _, _, a in pipe(text, voice=voice, speed=speed)]
        y = np.concatenate([c.numpy() if hasattr(c, "numpy") else np.asarray(c) for c in chunks])
        sf.write(str(out), y, 24000)

    return synth


def say_engine(voice: str, rate: float):
    def synth(text: str, out: Path) -> None:
        aiff = out.with_suffix(".aiff")
        subprocess.run(
            ["say", "-v", voice, "-r", str(int(rate)), "-o", str(aiff), text], check=True
        )
        subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(aiff), str(out)], check=True)

    return synth


def main() -> int:
    spec = json.loads((HERE / "narration.json").read_text())
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("work")
    ap.add_argument("--engine", default=os.environ.get("TELLTALE_VIDEO_ENGINE", spec["engine"]))
    ap.add_argument("--voice", default=os.environ.get("TELLTALE_VIDEO_VOICE"))
    ap.add_argument("--speed", type=float, default=os.environ.get("TELLTALE_VIDEO_SPEED"))
    args = ap.parse_args()
    work = Path(args.work)
    (work / "audio").mkdir(parents=True, exist_ok=True)

    if args.engine == "kokoro":
        cfg = spec["kokoro"]
        voice, speed = args.voice or cfg["voice"], float(args.speed or cfg["speed"])
        synth = kokoro_engine(voice, speed, cfg.get("lang_code", "a"))
        label = f"Kokoro-82M, voice {voice}, speed {speed}"
    elif args.engine == "say":
        cfg = spec["say"]
        voice, speed = args.voice or cfg["voice"], float(args.speed or cfg["rate"])
        synth = say_engine(voice, speed)
        label = f"macOS say -v {voice} -r {int(speed)}"
    else:
        raise SystemExit(f"unknown engine {args.engine!r} (kokoro | say)")

    out = {"engine": args.engine, "voice": voice, "speed": speed, "label": label, "segments": []}
    total = 0.0
    for seg in spec["segments"]:
        lines = []
        for i, line in enumerate(seg["lines"]):
            text = line if isinstance(line, str) else line["text"]
            spoken = text if isinstance(line, str) else line.get("say", text)
            raw = work / "audio" / f"{seg['id']}-{i}.raw.wav"
            wav = work / "audio" / f"{seg['id']}-{i}.wav"
            synth(spoken, raw)
            clean(raw, wav)
            with wave.open(str(wav)) as w:
                dur = w.getnframes() / w.getframerate()
            total += dur
            lines.append({"text": text, "say": spoken, "wav": str(wav), "dur": round(dur, 3)})
        out["segments"].append({"id": seg["id"], "title": seg["title"], "lines": lines})
        print(f"{seg['id']:18s} {sum(x['dur'] for x in lines):5.1f} s")
    (work / "durations.json").write_text(json.dumps(out, indent=2))
    print(f"{label}: speech total {total:.1f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
