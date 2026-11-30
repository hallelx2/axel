---
name: presenter-stage-film
description: Make a talk-to-camera explainer film where a real presenter shares the frame with animated slides, voiced by ElevenLabs, lip-synced on Modal and drawn frame by frame in Rust (FFrames + Skia, 60 fps) on a Daytona box. Use when replicating a keynote or stage look from a reference video, putting a green-screen presenter beside slides, re-voicing or lip-syncing footage, timing slide builds to a voice, or designing slide styles the presenter sits inside.
---

# Presenter stage film

The worked example, its code and its measured costs live in `~/dev/presenter-stage-film` (README.md is the A–Z with
code excerpts). Copy `film/` as the starting crate for a new film; every step below has its script there.

## Three rules that hold the film together

- **One clock, set by the voice.** `tools/voice.py` writes `src/cues.rs` (scenes, voice starts, word cues) and
  `tools/segments.txt` (plate cuts). Every build, cursor key and plate cut reads a cue, never a typed number, so a new
  voice retimes the whole film. `cargo test` proves the clock is whole.
- **One continuous take.** Plate frame N is film frame N. Each placement (full, tall window, corner) is a crop of that
  frame, so the presenter's motion carries across hard cuts.
- **Every animation is a pure function of t.** No state between frames; the camera is a spring integrated from 0
  each call. Any frame renders alone, so stills and partial renders are exact.

## Steps

1. **Study the reference.** Pull frames at each cut with ffmpeg and measure the layout in pixels: window rects and
   radii, type sizes, colours, build timings. Done when a one-page playbook names every placement with its rect and
   every transition with its duration.
2. **Get the presenter.** A green-screen take that faces camera with natural hands (Mixkit chroma-key clips are free
   to use, never redistributed). Sample the green from a frame and tune `colorkey=<green>:0.28:0.07,despill=type=green:mix=0.35`
   on stills. Done when the hair edge holds and the shirt carries no green cast at 200%.
3. **Write the script and voice it.** Edit `LINES`, `SCENES` (lead, tail, shortest, source in-point) and `CUES` in
   `tools/voice.py`, then run it. Re-take any line Scribe mis-hears. Done when every line passes Scribe word for word
   and `cargo test` is green on the new `cues.rs`.
4. **Draw the scenes.** One function per slide in `src/slides.rs` / `src/code.rs`, built from `kit.rs` (`fade`,
   `spring_camera`, `glide`, `text`, `shadow`, `dash`). Done when `daytona.py frames` stills at each cue show the
   build landing on its word, with nothing clipped or half-drawn.
5. **Lip-sync** (when the voice is not the actor's own): `modal run lipsync/modal_app.py::warm` once, then
   `lipsync/run.py`, then `lipsync/merge.py`. Done when the merged `.60.mp4` frame counts equal each scene's frames
   and a face sheet shows no colour shift and no smeared hands.
6. **Render.** `daytona.py up → sync → plate → build → render → down`. Done when the MP4 has exactly
   `round(TOTAL × 60)` frames at 60 fps, audio sits near −16 dB, and the box is deleted.

## Gotchas, each one measured

- FFrames `=1.2.1-rc.30` compiles only with MBPrep's `Cargo.lock`; a fresh resolve pulls `fframes-media 1.4.1`.
- `fframes_skia_renderer` needs features `["vulkan", "cli"]` to fetch prebuilt Skia; the film still renders on CPU.
- FFrames' MKV has a millisecond timebase: renumber with `setpts=N/(60*TB)` in `encode.sh` or frames go missing.
- The Daytona login shell is zsh: run globs through `sh -c`. Download back is ~20 KB/s, so encode at CRF 18.
- Modal: mount the Volume on an empty path (`/vol`) and point `HOME`/`HF_HOME`/`TORCH_HOME` at it at runtime.
- LatentSync outputs BT.601: `colormatrix=bt709:bt601` before merging (error 51 → 8).
- Interpolating LatentSync's 25 fps to 60 smears hands: merge only the mouth (diff mask + optical flow).
- LatentSync moves lips only; gestures still follow the actor's original words. InfiniteTalk regenerates head and
  body and is the next model to test.
- Keys come from the environment or a gitignored `.env`; read them into variables, never print them.

## Slide styles with the presenter inside

To explore new looks, brief Open Design with `styles/brief-common.md` plus one style brief per project, and give
each project the keyed presenter as VP9-with-alpha WebM with voice. The brief's contract (`t = video.currentTime`,
`?t=` opens paused at that time) is what lets `styles/shoot.mjs` capture exact stills at each beat. Start the daemon
with `opendesign --no-ui` once and let it finish: a second start mid-run restarts the daemon and cancels every run.

## Costs (30 Nov 2026, per 46 s film)

Voice $0.10–0.30, lip-sync $0.30–0.40 on Modal, render about $0.15 on a 4 vCPU Daytona box: $0.55–0.85 a film. The
README's cost section has the measured totals and projections.
