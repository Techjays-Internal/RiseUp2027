"""Assemble the narrated demo video from record.mjs's output.

    uv run --with imageio-ffmpeg python scripts/demo_video/assemble.py WORK OUT.mp4 SCRIPT.md

Rebuilds a constant 30 fps stream from the CDP screencast frames, cuts the idle stretches
record.mjs logged (a page still working after its line was spoken), lays each narration clip at
its cue time (shifted by the cuts), muxes H.264 (x264 slow, CRF 12, stillimage) + AAC 256k at
1920x1080, 30 fps, checks the result (< 200 s, <= 80 MB, an audio stream), extracts a frame
every 5 s into <work_dir>/review/ and writes the timestamped narration script.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
MAX_S = 200.0
MAX_MB = 80.0


def media_duration(path: Path) -> float:
    err = subprocess.run([FF, "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if not m:
        raise SystemExit(f"no duration for {path}:\n{err[-800:]}")
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def merge(spans: list[list[float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def shift(t: float, skips: list[list[float]]) -> float:
    cut = 0.0
    for a, b in skips:
        if t >= b:
            cut += b - a
        elif t > a:
            cut += t - a
    return t - cut


def stamp(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def frame_list(work: Path, keeps: list[list[float]], total: float) -> Path:
    """Concat list of the screencast frames, each held until the next, cut to `keeps`."""
    fr = json.loads((work / "frames.json").read_text())["frames"]
    if not fr:
        raise SystemExit("no screencast frames")
    times = [max(0.0, f["t"]) for f in fr]
    times[0] = 0.0  # the first frame also covers the time before it
    ends = times[1:] + [max(times[-1], keeps[-1][1]) + 1.0]
    rows: list[str] = []
    last = fr[0]["file"]
    for f, a, b in zip(fr, times, ends, strict=True):
        for ka, kb in keeps:
            lo, hi = max(a, ka), min(b, kb)
            if hi - lo > 1e-4:
                rows += [f"file '{f['file']}'", f"duration {hi - lo:.4f}"]
                last = f["file"]
    rows.append(f"file '{last}'")  # concat demuxer: the last entry's duration needs a next file
    path = work / "frames.txt"
    path.write_text("\n".join(rows) + "\n")
    return path


def encode(work: Path, out: Path, keeps, cues, skips, total, crf: int) -> None:
    flist = frame_list(work, keeps, total)
    inputs = ["-f", "concat", "-safe", "0", "-i", str(flist)]
    aparts = ""
    for j, c in enumerate(cues):
        inputs += ["-i", c["wav"]]
        ms = int(round(shift(c["start"], skips) * 1000))
        aparts += f"[{j + 1}:a]adelay={ms}|{ms}[a{j}];"
    amix = (
        "".join(f"[a{j}]" for j in range(len(cues)))
        + f"amix=inputs={len(cues)}:normalize=0:dropout_transition=0,apad,atrim=0:{total:.3f}[a]"
    )
    # constant 30 fps from the timestamped frames; no scaling (the frames are 1920x1080)
    graph = (
        "[0:v]fps=30,scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709"
        f",format=yuv420p[v];{aparts}{amix}"
    )
    cmd = [
        FF, "-y", "-loglevel", "error", *inputs,
        "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-tune", "stillimage",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30", "-color_range", "tv",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "1", "-movflags", "+faststart",
        "-t", f"{total:.3f}", str(out),
    ]  # fmt: skip
    subprocess.run(cmd, check=True)


def main() -> int:
    work, out, script = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    tl = json.loads((work / "timeline.json").read_text())
    durs = json.loads((work / "durations.json").read_text())
    raw_len = float(json.loads((work / "frames.json").read_text())["total"])
    cues = tl["cues"]
    spans = [s for s in tl["skips"] if s[1] > s[0]]
    # also tighten any silence between lines that runs past ~1 s (a highlight still finishing)
    for prev, nxt in zip(cues, cues[1:], strict=False):
        a, b = prev["start"] + prev["dur"] + 0.45, nxt["start"] - 0.3
        if b - a > 0.3:
            spans.append([a, b])
    # end on the last line plus a short hold (drop the frames after the session closed)
    end = min(raw_len, cues[-1]["start"] + cues[-1]["dur"] + 1.2)
    spans.append([end, raw_len])
    skips = merge(spans)
    keeps, t = [], 0.0
    for a, b in skips:
        if a > t:
            keeps.append([t, a])
        t = b
    keeps.append([t, raw_len])
    total = sum(b - a for a, b in keeps if b > a)
    keeps = [k for k in keeps if k[1] - k[0] > 0.05]
    cut = raw_len - total
    print(f"raw {raw_len:.1f} s, cut {cut:.1f} s in {len(skips)} spans -> {total:.1f} s")
    if total >= MAX_S:
        raise SystemExit(f"too long: {total:.1f} s")

    out.parent.mkdir(parents=True, exist_ok=True)
    for crf in (12, 14, 16, 18):
        encode(work, out, keeps, cues, skips, total, crf)
        mb = out.stat().st_size / 1e6
        print(f"crf {crf}: {mb:.1f} MB")
        if mb < MAX_MB:
            break
    info = subprocess.run([FF, "-i", str(out)], capture_output=True, text=True).stderr
    streams = [ln.strip() for ln in info.splitlines() if "Stream #" in ln or "Duration" in ln]
    print("\n".join(streams))
    if not any("Audio" in s for s in streams):
        raise SystemExit("no audio stream")

    frames = work / "review"
    frames.mkdir(exist_ok=True)
    for f in frames.glob("*.png"):
        f.unlink()
    subprocess.run(
        [
            FF,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(out),
            "-vf",
            "fps=0.2",
            str(frames / "f%03d.png"),
        ],  # noqa: E501
        check=True,
    )

    # timestamped narration script
    titles = {s["id"]: s["title"] for s in durs["segments"]}
    marks = tl["marks"]
    lines = [
        "# Telltale narrated demo video: script",
        "",
        f"Video: [`assets/{out.name}`](assets/{out.name}) · {total:.1f} s · 1920×1080, 30 fps, "
        f"H.264 + AAC · voice: {durs['label']} · captions burned in.",
        "Recorded in one browser session on the real Telltale server in replay mode (offline). "
        "Regenerate with `scripts/demo_video/make_video.sh`.",
        "",
        "| Start | Segment | Narration |",
        "|---|---|---|",
    ]
    for m in marks:
        if m["id"] == "end":
            continue
        start = shift(m["start"], skips)
        text = " ".join(c["text"] for c in cues if c["seg"] == m["id"])
        lines.append(f"| {stamp(start)} | {titles.get(m['id'], m['id'])} | {text} |")
    lines += ["", f"End: {stamp(total)}.", ""]
    if durs.get("engine") == "kokoro":
        lines += [
            "Voice: [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (hexgrad, Apache-2.0), "
            "run locally and offline. Numbers and acronyms are spelled out for the voice only; "
            "the captions show the text as written (`say` fields in "
            "`scripts/demo_video/narration.json`).",
            "",
        ]
    lines += ["## Line by line", "", "| Time | Line |", "|---|---|"]
    for c in cues:
        lines.append(f"| {stamp(shift(c['start'], skips))} | {c['text']} |")
    lines.append("")
    lines.append("On-screen checks from the recording: " + json.dumps(tl["checks"]))
    lines.append("")
    script.write_text("\n".join(lines))
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {total:.1f} s) and {script}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
