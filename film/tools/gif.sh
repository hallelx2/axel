#!/usr/bin/env bash
# A GIF of a film or a stretch of it, with a palette built from the clip itself so gradients and skin stay clean.
#
#   tools/gif.sh <in.mp4> <out.gif> [width=640] [fps=12] [start] [length]     (COLORS=128 for a smaller file)
#
# Two passes: palettegen (stats_mode=diff favours what moves) then paletteuse with light Bayer dithering, which
# keeps the file small and avoids the crawling noise of error diffusion. Prints the size; aim for a few MB.
set -euo pipefail
IN="${1:?in}"; OUT="${2:?out}"; W="${3:-640}"; FPS="${4:-12}"; SS="${5:-}"; T="${6:-}"
PAL="$(mktemp --suffix=.png)"; trap 'rm -f "$PAL"' EXIT
CUT=(); [ -n "$SS" ] && CUT+=(-ss "$SS"); [ -n "$T" ] && CUT+=(-t "$T")
F="fps=$FPS,scale=$W:-2:flags=lanczos"
ffmpeg -v error -y "${CUT[@]}" -i "$IN" -vf "$F,palettegen=max_colors=${COLORS:-192}:stats_mode=diff" "$PAL"
ffmpeg -v error -y "${CUT[@]}" -i "$IN" -i "$PAL" -lavfi "$F[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" -loop 0 "$OUT"
echo "$OUT: $(du -h "$OUT" | cut -f1), $(ffprobe -v error -show_entries stream=width,height -of csv=p=0:s=x "$OUT")"
