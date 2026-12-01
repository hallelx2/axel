#!/usr/bin/env bash
# Record what the film shows on a screen scene: your desktop, a region of it, or a scripted browser demo.
#
#   tools/record.sh screen <out.mp4> [seconds]          the whole monitor (Ctrl-C to stop when no length is given)
#   tools/record.sh region <out.mp4> [seconds]          drag a box with slurp first
#   tools/record.sh window <out.mp4> [seconds]          the focused window
#   tools/record.sh browser <out.mp4> <url> [steps.json] a real Chrome window driven step by step (tools/browser)
#
# Every recording is normalised to what a screen scene expects: H.264, 60 fps constant, even size, no audio
# (the film's voice is the only sound). Desktop capture uses gpu-screen-recorder on Wayland or X11 and falls back
# to wf-recorder (Wayland) or ffmpeg x11grab. Nothing is recorded until you run this yourself.
set -euo pipefail
MODE="${1:-}"; OUT="${2:-}"
[ -n "$MODE" ] && [ -n "$OUT" ] || { sed -n '2,12p' "$0"; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$(dirname "$OUT")"
RAW="$(mktemp --suffix=.mp4)"
trap 'rm -f "$RAW"' EXIT

normalise() {
  ffmpeg -v error -y -i "$1" -an -vf "fps=60,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p" \
    -c:v libx264 -preset medium -crf 16 -g 60 -movflags +faststart "$2"
  ffprobe -v error -show_entries stream=width,height,r_frame_rate:format=duration -of csv=p=0 "$2"
}

capture() { # capture <gpu-screen-recorder -w value> [extra args...]
  local secs="$SECS" target="$1"; shift
  if command -v gpu-screen-recorder >/dev/null; then
    local cmd=(gpu-screen-recorder -w "$target" "$@" -f 60 -fm cfr -cursor yes -o "$RAW")
  elif command -v wf-recorder >/dev/null; then
    local cmd=(wf-recorder -r 60 -f "$RAW")
    [ "$target" = region ] && cmd+=(-g "$GEOM")
  elif [ -n "${DISPLAY:-}" ]; then
    local cmd=(ffmpeg -v error -y -f x11grab -framerate 60 -i "$DISPLAY" "$RAW")
  else
    echo "no screen recorder found: install gpu-screen-recorder or wf-recorder" >&2; exit 1
  fi
  echo "recording ${secs:+for $secs s }(Ctrl-C to stop)..." >&2
  if [ -n "$secs" ]; then timeout -s INT "$secs" "${cmd[@]}" || true; else "${cmd[@]}" || true; fi
}

SECS=""
case "$MODE" in
  screen) SECS="${3:-}"; capture screen ;;
  window) SECS="${3:-}"; capture focused ;;
  region)
    SECS="${3:-}"
    GEOM="$(slurp)"                       # "X,Y WxH"
    read -r XY WH <<<"$GEOM"; X="${XY%,*}"; Y="${XY#*,}"
    capture region -region "${WH}+${X}+${Y}" ;;
  browser)
    URL="${3:?url}"; STEPS="${4:-}"
    [ -d "$HERE/browser/node_modules" ] || (cd "$HERE/browser" && npm install --no-fund --no-audit --silent)
    node "$HERE/browser/record.mjs" "$URL" "$RAW" ${STEPS:+"$STEPS"} ;;
  *) sed -n '2,12p' "$0"; exit 2 ;;
esac
[ -s "$RAW" ] || { echo "nothing was recorded" >&2; exit 1; }
normalise "$RAW" "$OUT"
echo "$OUT"
