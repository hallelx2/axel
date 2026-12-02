#!/usr/bin/env bash
# The speaker plate: the take (keyed onto the cyc backdrop, or as shot), cut to the film's own clock at 60 fps.
# Plate frame N is shown on film frame N, so each layout (full, tall PiP, corner PiP) only crops it.
# Segments (film start, film end, source in-point, scene) are read from tools/segments.txt. An in-point of -1 marks a
# scene that does not draw the presenter (code or b-roll, with a synthesized voice): the plate is the backdrop there.
set -euo pipefail
SRC="$1"; OUT="$2"; TMP="$(mktemp -d)"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Scene boundaries come from tools/segments.txt, which tools/voice.py writes from the voice (with src/cues.rs).
# The key line says how the take becomes a plate: "green <colour>" keys a green-screen take onto the cyc backdrop;
# "none" uses your own footage as shot (scaled to fill 1920x1080), for a take recorded in a real room.
read -r KEY KEY_COLOUR < <(sed -n 's/^# key: //p' "$ROOT/tools/segments.txt"; echo "green 0x66DD09")
KEY_COLOUR="${KEY_COLOUR:-0x66DD09}"
if [ "$KEY" = "none" ]; then
  GRAPH="[0:v]fps=60,scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,format=yuv420p[v]"
  BG=()
else
  GRAPH="[0:v]fps=60,format=rgba,colorkey=$KEY_COLOUR:0.28:0.07,despill=type=green:mix=0.35:expand=0[k];[1:v]fps=60,format=rgba[bg];[bg][k]overlay=0:0:shortest=1,format=yuv420p[v]"
  BG=(-loop 1 -i "$ROOT/media/cyc.png")
fi
echo "plate: key $KEY${KEY_COLOUR:+ $KEY_COLOUR}" >&2
mapfile -t SEGS < <(grep -v '^#' "$ROOT/tools/segments.txt" | grep -v '^[[:space:]]*$')
i=0
for s in "${SEGS[@]}"; do
  read -r a b in scene <<<"$s"
  # A lip-synced scene (lipsync/merge.py: the take at 60 fps with the mouth re-driven to the voice) replaces the take.
  src_file="$SRC"
  # A scene with no presenter (in-point below 0) stays blank, whatever an earlier lip-sync run left behind.
  blank=$(python3 -c 'import sys; print(1 if float(sys.argv[1]) < 0 else 0)' "$in")
  if [ "$blank" = 0 ] && [ -n "${scene:-}" ] && [ -f "$ROOT/lipsync/out/$scene.60.mp4" ]; then
    src_file="$ROOT/lipsync/out/$scene.60.mp4"; in=0
  fi
  # Frames as src/lib.rs frames() counts them (f32::round: halves away from zero), from arguments, never from source.
  n=$(python3 -c 'import math, sys; a, b = map(float, sys.argv[1:3]); print(math.floor(b * 60 + 0.5) - math.floor(a * 60 + 0.5))' "$a" "$b")
  if [ "$blank" = 1 ]; then
    nice ffmpeg -v error -y -f lavfi -i "color=c=0x0B0B0C:s=1920x1080:r=60" -frames:v "$n" \
      -c:v libx264 -preset veryfast -crf 30 -g 600 -pix_fmt yuv420p "$TMP/seg$i.mp4"
    echo "file '$TMP/seg$i.mp4'" >> "$TMP/list.txt"
    echo "seg$i: $a-$b ${scene:-} blank (no presenter in this scene) ($n frames)"
    i=$((i+1)); continue
  fi
  nice ffmpeg -v error -y -threads 8 -ss "$in" -i "$src_file" "${BG[@]}" -filter_complex "$GRAPH" \
    -map "[v]" -frames:v "$n" -c:v libx264 -preset medium -crf 12 -g 60 -r 60 -an "$TMP/seg$i.mp4"
  echo "file '$TMP/seg$i.mp4'" >> "$TMP/list.txt"
  echo "seg$i: $a-$b ${scene:-} from $in of $(basename "$src_file") ($n frames)"
  i=$((i+1))
done
ffmpeg -v error -y -f concat -safe 0 -i "$TMP/list.txt" -c copy "$OUT"
rm -rf "$TMP"
ffprobe -v error -count_frames -show_entries stream=nb_read_frames,r_frame_rate:format=duration -of csv=p=0 "$OUT"
