#!/usr/bin/env bash
# The screen plate: every screen scene's recording, fitted to the window's 16:9 content box and cut to the film's
# clock at 60 fps, with a still dark frame everywhere else. Plate frame N is film frame N (as with the speaker plate),
# so src/screen.rs shows the frame the film is on. A recording shorter than its scene holds its last frame.
#
#   tools/screen_plate.sh [out=runtime-media/screen.mp4]
#
# Rows come from tools/screens.txt, which tools/voice.py writes from script.toml. With no screen scenes there is
# nothing to make, and a stale plate is removed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/runtime-media/screen.mp4}"
mapfile -t ROWS < <(grep -v '^#' "$ROOT/tools/screens.txt" | grep -v '^[[:space:]]*$')
if ! printf '%s\n' "${ROWS[@]}" | awk '$4 != "-" {found=1} END {exit !found}'; then
  rm -f "$OUT"; echo "no screen scenes: no screen plate" >&2; exit 0
fi
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
# Stored at 1920x1080 (a recording's own size), drawn into the 1600x900 box: the camera's zoom then has every source
# pixel to work with. SCREEN_SIZE=2560x1440 for recordings made larger than the frame.
SIZE="${SCREEN_SIZE:-1920x1080}"; SW="${SIZE%x*}"; SH="${SIZE#*x}"
FIT="scale=$SW:$SH:force_original_aspect_ratio=decrease:flags=lanczos,pad=$SW:$SH:(ow-iw)/2:(oh-ih)/2:color=0xFFFFFF,setsar=1"
i=0
for r in "${ROWS[@]}"; do
  read -r a b in rec scene <<<"$r"
  n=$(python3 -c "print(round($b*60)-round($a*60))")
  if [ "$rec" = "-" ]; then
    ffmpeg -v error -y -f lavfi -i "color=c=0x131314:s=${SW}x${SH}:r=60" -frames:v "$n" \
      -c:v libx264 -preset veryfast -crf 30 -g 600 -pix_fmt yuv420p "$TMP/seg$i.mp4"
  else
    src="$rec"; [ "${src:0:1}" = "/" ] || src="$ROOT/$src"
    [ -f "$src" ] || { echo "scene $scene: recording $src not found" >&2; exit 1; }
    hold=$(python3 -c "print(max(0.0, round($b-$a+0.5, 3)))")
    ffmpeg -v error -y -ss "$in" -i "$src" -an -vf "fps=60,$FIT,tpad=stop_mode=clone:stop_duration=$hold,format=yuv420p" \
      -frames:v "$n" -c:v libx264 -preset medium -crf 14 -g 60 -r 60 "$TMP/seg$i.mp4"
    echo "screen $scene: $a-$b from $in of $(basename "$src") ($n frames)" >&2
  fi
  echo "file '$TMP/seg$i.mp4'" >> "$TMP/list.txt"
  i=$((i+1))
done
mkdir -p "$(dirname "$OUT")"
ffmpeg -v error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy "$OUT"
ffprobe -v error -count_frames -show_entries stream=nb_read_frames,width,height,r_frame_rate -of csv=p=0 "$OUT"
