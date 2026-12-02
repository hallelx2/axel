#!/usr/bin/env bash
# The b-roll plate: every broll scene's clips, scaled to fill 1920x1080 and cut to the film's clock at 60 fps, with a
# still dark frame everywhere else. Plate frame N is film frame N (as with the speaker and screen plates), so
# src/broll.rs shows the frame the film is on. A clip shorter than its stretch holds its last frame.
#
#   tools/broll_plate.sh [out=runtime-media/broll.mp4]
#
# Rows come from tools/brolls.txt, which tools/voice.py writes from script.toml. With no broll scenes there is nothing
# to make, and a stale plate is removed. Runs on the build box (daytona.py plate), so only the clips travel.
# Each row's fields are checked and handed to Python as arguments, never pasted into its source; the plate is written
# beside OUT and renamed over it only once it is whole, so a failed run keeps the last good plate.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/runtime-media/broll.mp4}"
[ -f "$ROOT/tools/brolls.txt" ] || { rm -f "$OUT"; echo "no tools/brolls.txt: no b-roll plate" >&2; exit 0; }
mapfile -t ROWS < <(grep -v '^#' "$ROOT/tools/brolls.txt" | grep -v '^[[:space:]]*$')
if ! printf '%s\n' "${ROWS[@]}" | awk '$4 != "-" {found=1} END {exit !found}'; then
  rm -f "$OUT"; echo "no broll scenes: no b-roll plate" >&2; exit 0
fi
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
FILL="scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080,setsar=1"
NUM='^[0-9]+(\.[0-9]+)?$'
# Frames as src/lib.rs frames() counts them: f32::round, halves away from zero (Python's round() goes to even).
frames() { python3 -c 'import math, sys; a, b = map(float, sys.argv[1:3]); print(math.floor(b * 60 + 0.5) - math.floor(a * 60 + 0.5))' "$1" "$2"; }
calc() { python3 -c "import sys; a, b, i, h = map(float, sys.argv[1:5]); print($1)" "$2" "$3" "$4" "${5:-0}"; }
i=0
for r in "${ROWS[@]}"; do
  read -r a b in clip scene extra <<<"$r"
  [[ "$a" =~ $NUM && "$b" =~ $NUM && "$in" =~ $NUM && -n "${scene:-}" && -z "${extra:-}" ]] \
    || { echo "tools/brolls.txt: malformed row: $r" >&2; exit 1; }
  n=$(frames "$a" "$b")
  [ "$n" -gt 0 ] || continue
  if [ "$clip" = "-" ]; then
    ffmpeg -v error -y -f lavfi -i "color=c=0x0B0B0C:s=1920x1080:r=60" -frames:v "$n" \
      -c:v libx264 -preset veryfast -crf 30 -g 600 -pix_fmt yuv420p "$TMP/seg$i.mp4"
  else
    case "$clip" in runtime-media/broll/*) ;; *) echo "scene $scene: clip $clip is not in runtime-media/broll/" >&2; exit 1;; esac
    case "$clip" in *..*) echo "scene $scene: clip $clip climbs out of runtime-media/broll/" >&2; exit 1;; esac
    src="$ROOT/$clip"
    [ -f "$src" ] || { echo "scene $scene: clip $src not found" >&2; exit 1; }
    hold=$(calc 'max(0.0, round(b - a + 0.5, 3))' "$a" "$b" "$in")
    ffmpeg -v error -y -ss "$in" -i "$src" -an -vf "fps=60,$FILL,tpad=stop_mode=clone:stop_duration=$hold,format=yuv420p" \
      -frames:v "$n" -c:v libx264 -preset medium -crf 16 -g 60 -r 60 "$TMP/seg$i.mp4"
    have=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$src")
    [ "$(calc 'int(h - i >= b - a)' "$a" "$b" "$in" "$have")" = 1 ] \
      || echo "scene $scene: $(basename "$clip") has $(calc 'round(h - i, 2)' "$a" "$b" "$in" "$have") s from $in, held for the rest of $a-$b" >&2
    echo "broll $scene: $a-$b from $in of $(basename "$clip") ($n frames)" >&2
  fi
  echo "file '$TMP/seg$i.mp4'" >> "$TMP/list.txt"
  i=$((i+1))
done
mkdir -p "$(dirname "$OUT")"
PART="$(dirname "$OUT")/.$(basename "$OUT").part.mp4"
ffmpeg -v error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy "$PART"
# Whole means every frame the clock asks for: the film's last end, in frames.
want=$(frames 0 "$(printf '%s\n' "${ROWS[@]}" | awk 'END {print $2}')")
got=$(ffprobe -v error -count_frames -select_streams v -show_entries stream=nb_read_frames -of csv=p=0 "$PART")
[ "$got" = "$want" ] || { rm -f "$PART"; echo "b-roll plate has $got frames, the clock needs $want; kept the old plate" >&2; exit 1; }
mv -f "$PART" "$OUT"
ffprobe -v error -count_frames -show_entries stream=nb_read_frames,width,height,r_frame_rate -of csv=p=0 "$OUT"
