#!/usr/bin/env bash
# The hook's own clips (scripts/hook.toml), made from what is in this repository, so the hook runs from a clean
# checkout once tools/stock.py has fetched scripts/hook.stock.toml:
#
#   axel-film.mp4, axel-teaser.mp4  the first film and its teaser          (docs/img/*.gif)
#   contact-sheet.mp4               a slow push into the study's sheet     (docs/img/final-contact-sheet.jpg)
#   waveform.mp4                    a voice line drawn as a waveform       (runtime-media/vo02.mp3, else Edge says it)
#   avatar.mp4                      the talking avatar take                (AVATAR=path; else a held portrait card)
#
#   tools/own_clips.sh            make the missing ones
#   tools/own_clips.sh --force    remake all five
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMG="$ROOT/../docs/img"
B="$ROOT/runtime-media/broll"
mkdir -p "$B"
FORCE=0; [ "${1:-}" = "--force" ] && FORCE=1
need() { [ "$FORCE" = 1 ] || [ ! -s "$B/$1" ]; }
# Every clip is written beside its name and renamed into place when whole.
put() { mv -f "$B/.$1.part.mp4" "$B/$1"; echo "made runtime-media/broll/$1" >&2; }
# Each ffmpeg ends in || fail: inside an && list set -e would not stop the script at the clip that failed.
fail() { rm -f "$B/.$1.part.mp4"; echo "could not make runtime-media/broll/$1" >&2; exit 1; }
for g in axel-film axel-teaser; do
  if need "$g.mp4"; then
    ffmpeg -v error -y -i "$IMG/$g.gif" -vf "fps=30,scale=1280:-2:flags=lanczos,format=yuv420p" -c:v libx264 -crf 20 -an \
      "$B/.$g.mp4.part.mp4" || fail "$g.mp4"
    put "$g.mp4"
  fi
done
if need contact-sheet.mp4; then
  ffmpeg -v error -y -loop 1 -i "$IMG/final-contact-sheet.jpg" \
    -vf "scale=2560:-2,zoompan=z='1+0.0009*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=30,format=yuv420p" \
    -frames:v 240 -c:v libx264 -crf 20 "$B/.contact-sheet.mp4.part.mp4" || fail contact-sheet.mp4
  put contact-sheet.mp4
fi
if need waveform.mp4; then
  WAVE="${WAVE_FROM:-$ROOT/runtime-media/vo02.mp3}"
  if [ ! -s "$WAVE" ]; then
    command -v edge-tts >/dev/null || { echo "waveform.mp4 needs a voice line: run tools/voice.py once, or install edge-tts" >&2; exit 1; }
    WAVE="$(mktemp --suffix=.mp3)"; trap 'rm -f "$WAVE"' EXIT
    edge-tts --voice en-NG-AbeoNeural --text "Every talk that goes viral looks like it had a lighting crew, an editor and a motion designer behind it." \
      --write-media "$WAVE" 2>/dev/null || fail waveform.mp4
  fi
  ffmpeg -v error -y -i "$WAVE" -filter_complex "[0:a]showwaves=s=1280x720:mode=cline:rate=30:colors=0x4285F4,format=yuv420p[v]" \
    -map "[v]" -c:v libx264 -crf 22 "$B/.waveform.mp4.part.mp4" || fail waveform.mp4
  put waveform.mp4
fi
if need avatar.mp4; then
  if [ -n "${AVATAR:-}" ] && [ -s "$AVATAR" ]; then
    # The avatar take (README, "Talking avatar"), centred on the film's dark ground.
    ffmpeg -v error -y -i "$AVATAR" -an -vf "scale=-2:720,pad=1280:720:(ow-iw)/2:0:color=0x0B0B0C" -c:v libx264 -crf 20 \
      "$B/.avatar.mp4.part.mp4" || fail avatar.mp4
    put avatar.mp4
  else
    echo "avatar.mp4: no AVATAR=path/to/take.mp4 given; using the first film's last frame instead" >&2
    ffmpeg -v error -y -sseof -0.1 -i "$IMG/axel-film.gif" -frames:v 1 -update 1 "$B/.avatar.png" || fail avatar.mp4
    ffmpeg -v error -y -loop 1 -i "$B/.avatar.png" -vf "scale=-2:720,pad=1280:720:(ow-iw)/2:0:color=0x0B0B0C,format=yuv420p" \
      -frames:v 180 -r 30 -c:v libx264 -crf 20 "$B/.avatar.mp4.part.mp4" || { rm -f "$B/.avatar.png"; fail avatar.mp4; }
    rm -f "$B/.avatar.png"
    put avatar.mp4
  fi
fi
