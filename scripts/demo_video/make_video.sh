#!/usr/bin/env bash
# The narrated Telltale demo video (docs/demo/assets/telltale-demo-narrated.mp4) and its
# timestamped script (docs/demo/VIDEO_SCRIPT.md). Offline: Kokoro-82M (or macOS `say`) for the
# voice; the real Telltale server in replay mode (local runtime, throwaway data dir, free port)
# driven by Playwright and captured frame by frame with the CDP screencast (JPEG q95, 1920x1080);
# encoded x264 slow CRF 12 + AAC 256k with a self-contained ffmpeg from imageio-ffmpeg.
#   scripts/demo_video/make_video.sh [work_dir]
set -euo pipefail
cd "$(dirname "$0")/../.."
WORK="${1:-${TMPDIR:-/tmp}/telltale-video}"
rm -rf "$WORK" && mkdir -p "$WORK"
[ -d dashboard/node_modules ] || npm ci --prefix dashboard --no-audit --no-fund >/dev/null
uv run python scripts/fetch_targets.py || echo "make_video: could not fetch every target source; continuing"
(cd dashboard && npx vite build --logLevel warn)               # dashboard into server/static
# voice clips + durations: Kokoro-82M af_heart at 0.95 (local, Apache-2.0); ENGINE=say for macOS say
if [ "${ENGINE:-kokoro}" = "kokoro" ]; then
  uv run --no-project --python 3.12 --with kokoro --with soundfile --with "misaki[en]" \
    --with imageio-ffmpeg python scripts/demo_video/audio.py "$WORK" --engine kokoro \
    --voice "${VOICE:-af_heart}" --speed "${SPEED:-0.95}"
else
  uv run --with imageio-ffmpeg python scripts/demo_video/audio.py "$WORK" --engine say
fi
node scripts/demo_video/record.mjs "$WORK"                                 # one continuous session
uv run --with imageio-ffmpeg python scripts/demo_video/assemble.py "$WORK" \
  docs/demo/assets/telltale-demo-narrated.mp4 docs/demo/VIDEO_SCRIPT.md
echo "frames for review: $WORK/review/"
