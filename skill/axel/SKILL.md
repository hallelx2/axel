---
name: axel
description: Make a talk-to-camera explainer (the Google keynote-explainer look) where a presenter shares the frame with slides, code and screen recordings, from an avatar (stock or generated presenter, ElevenLabs voice, Modal lip-sync) or from the user's own video (transcribed, each line found in the take, picture and voice cut from the same moment). Use when making an explainer, tutorial or demo video, copying the style of a reference video, studying a reference's shots and pacing, transcribing footage, recording a screen or a browser demo for a video, putting code or a recording beside a presenter, timing builds to spoken words, or turning a film into a GIF.
---

# Axel

The framework lives in `~/dev/axel`: `bin/axel` is the CLI, `film/script.toml` describes the film, and README.md is
the A–Z with code excerpts and measured costs. Run `bin/axel doctor` first; it lists missing tools and keys by name.

## Rules that hold every film together

- **One clock, set by the voice.** `axel clock` writes `src/cues.rs`, `tools/segments.txt` and `tools/screens.txt`.
  Builds, camera moves, zooms and plate cuts read cues, never typed numbers. `axel box test` proves the clock whole.
- **One continuous take.** Plate frame N is film frame N; every placement is a crop of it.
- **Every animation is a pure function of t.** Any frame renders alone, so `axel box frames` stills are exact.
- **`script.toml` is the only file the user edits** for an ordinary film. New slide kinds are Rust, in `src/slides.rs`.

## The workflow

1. **Reference first.** If the user has a video whose style they want, `axel study ref.mp4`. Read `contact.jpg` with
   `cuts.json` and write a table: per shot, the placement (full / tall / corner / off), what the slide shows, and the
   word each build lands on. Done when every shot has a kind from the table below.
2. **Source.**
   - *Own video:* `axel init take.mp4` writes a draft (or `script.draft.toml` if a script exists). Show the user the
     lines and kinds; lines must be what was said (the aligner tolerates mis-hearings, not rewrites).
   - *Avatar:* `axel take` for the stock presenter (ask before downloading: 49.8 MB from Mixkit), `mode = "eleven"`,
     write the lines.
3. **Screens and code.** For a demo, `axel record browser out.mp4 URL steps.json` (steps: wait, click, type, press,
   scroll, goto), or `axel record region out.mp4 30`. Never record the user's screen unless they asked in this turn.
   Add a `kind = "screen"` scene with `screen`, `title`, and `zoom` keys on cue words.
4. **Clock.** `axel clock` (or `AXEL_SCRIPT=script.draft.toml python3 film/tools/voice.py`). It refuses a bad script
   with the fix; follow it. Done when it prints the scene lengths.
5. **Look before rendering.** `axel screens`, then `axel box up`, `sync`, `plate` (or `plate --from cut.mp4`),
   `build`, `test`, `frames <a cue time in every scene>`. Read the stills. Done when every build lands on its word and
   nothing is clipped.
6. **Render and hand over.** `axel box render`, then `axel box down` the same turn. `axel gif` for a GIF
   (`COLORS=128` and 600 px keep a 46 s film under 9 MB).

## Scene kinds

| Kind | Presenter | Needs in `script.toml` |
|---|---|---|
| `full` | full frame | nothing |
| `card` | tall window | `heading`, `points` (≤ 5), optional `reveal` cue names, one per point |
| `screen` | corner | `screen` (path, no spaces), optional `screen_in`, `title`, `zoom = [{cue, x, y, zoom}]` |
| `split`, `section`, `code`, `focus` | tall, tall, off, corner | the first film's own slides and their named cues; each used at most once |

## Gotchas, each one measured

- Transcription order is Deepgram, then Scribe, then local Whisper (`AXEL_STT` forces one). On 1 Dec 2026 ElevenLabs
  refused Scribe for an unpaid invoice (401 `payment_issue`); re-measure before telling the user anything is owed.
- faster-whisper 1.1.1 needs `--with requests`, and PyAV 14 breaks its decoder; `whisper_words.py` decodes with
  ffmpeg and passes samples instead. Whisper snaps the first word to 0.0 s.
- `film/media/` may hold only media (fonts, images, audio): `include_media_dir!` fails the build on anything else.
  The OFL licences live in `film/licences/`.
- FFrames `=1.2.1-rc.30` needs the pinned `Cargo.lock`; `fframes_skia_renderer` needs `["vulkan", "cli"]` for
  prebuilt Skia. FFrames' MKV timebase drops frames unless `encode.sh` renumbers them.
- Daytona's shell is zsh: globs go through `sh -c`. The box keeps `target/`, so a warm rebuild is under 20 s.
- Lip-sync (avatar only): LatentSync writes BT.601, fix with `colormatrix=bt709:bt601`; merge only the mouth.
- Keys come from `film/tools/keys.py` (environment or a gitignored `.env`). Never print one.

## Costs (per 46 s film, measured 30 Nov–1 Dec 2026)

Avatar: $0.55–0.85 (voice, lip-sync, render). Own video: about $0.15–0.20 (transcription and render). README.md has
the table and how each figure was measured.
