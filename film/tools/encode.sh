#!/usr/bin/env bash
# The lossless FFrames master (FFV1 + the audio mix) -> the delivery MP4: H.264 High, CRF 18, 60 fps, yuv420p,
# BT.709 (FFrames tags its YUV as BT.601), AAC 192 kb/s, fast start. Same recipe as MBPrep's films.
set -euo pipefail
# The master stores millisecond timestamps, so 1/60 s rounds and ~1 frame in 23 shares a stamp with its neighbour;
# an encoder reading those would drop it as a duplicate. setpts renumbers frames 0..N-1 at exactly 60 fps.
# CRF 18 is visually lossless here (SSIM checked against the FFV1 master) at about half the size of CRF 14.
cd "$(dirname "$0")/.."
in="output/google-stage-master.mkv"
out="output/google-stage.mp4"
ffmpeg -hide_banner -loglevel error -y -i "$in" \
  -vf "setpts=N/(60*TB),scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" -r 60 -fps_mode cfr \
  -c:v libx264 -preset slow -crf "${CRF:-18}" -profile:v high -tune animation \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
  -c:a aac -b:a 192k -ar 48000 \
  -movflags +faststart "$out"
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,sample_rate,channels -of compact "$out"
