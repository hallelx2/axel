# Axel

Axel makes talk-to-camera explainers of the kind Google and others post: a presenter who shares the frame with
slides, code and screen recordings, cutting between a full shot, a window beside a slide, and a corner square while
the slides build in time with what is being said.

![The code scene of the first Axel film](docs/img/axel-teaser.gif)

It works from either of two sources:

- **An avatar.** A stock or generated presenter, voiced line by line by ElevenLabs, with the mouth re-driven to the
  new words on a Modal GPU.
- **Your own video.** You film yourself talking. Axel transcribes the take, finds each line of your script in it,
  and cuts picture and voice from the same moment, so nothing needs lip-sync. Screen recordings and code scenes slot
  in between, and every build lands on the word that names it.

Either way, every frame is drawn in Rust (FFrames and Skia, 60 fps), and the voice sets the clock: change a line and
every scene, slide build, camera move and cut retimes itself.

## Where it started

Axel began as a copy exercise. A talk posted on X had a look worth learning: Google-style slide cards, a presenter
cut hard between three placements, builds that fade in place. We pulled the first ten minutes, measured it frame by
frame ([`reference/stage-playbook.html`](reference/stage-playbook.html)), wrote down its rules, and rebuilt it, first
in HTML, then in Rust. The whole 46-second result:

![The first Axel film, as a GIF](docs/img/axel-film.gif)

The tools that made that film are now general, so you can do the same with a reference of your own. Bring any video
whose style you want, run `axel study` on it, and you get its shot list, pacing and what is said over each shot.
That table becomes your script.

## Quick start

```bash
git clone https://github.com/hallelx2/axel && cd axel
bin/axel doctor          # what is installed, which keys are present (names only)
```

**From your own video:**

```bash
bin/axel study reference.mp4          # optional: the shots and pacing of a video you want to match
bin/axel init film/take/me.mp4        # a script.toml from what you said: one scene per thought
bin/axel record browser film/takes/screen/demo.mp4 http://localhost:3000 steps.json   # a screen recording
#   edit film/script.toml: lines, kinds (full, card, screen), cue words
bin/axel clock                        # cut each line from your take and write the film clock
bin/axel render                       # build, test and render on a Daytona box -> film/output/film.mp4
bin/axel gif film/output/film.mp4 film.gif
```

**From an avatar:**

```bash
bin/axel take                         # the stock green-screen presenter (Mixkit 28287) into film/take/
#   film/script.toml: mode = "eleven", write the lines
bin/axel clock                        # voice every line with ElevenLabs, write the clock
bin/axel lipsync                      # optional: re-drive the mouth on Modal
bin/axel render
```

**Faceless, no presenter:**

```bash
bin/axel stock videos programmer      # licensed Mixkit clips for a tag, each marked FREE or RESTRICTED
bin/axel stock music tag/chill        # tracks: id, length, title, artist, mood
bin/axel stock fetch film/scripts/hook.stock.toml   # download them; any Restricted clip is refused
film/tools/own_clips.sh                 # the hook's other five clips, made from docs/img and a voice line
#   a script whose scenes are kind = "broll", with a [[music]] bed and mode = "edge" (or "eleven")
AXEL_SCRIPT=scripts/hook.toml bin/axel clock
AXEL_SCRIPT=scripts/hook.toml bin/axel render
```

## How a film is described

Everything about a film lives in [`film/script.toml`](film/script.toml). A scene is one line of speech and a layout:

```toml
[voice]
mode = "footage"                 # or "eleven" for an avatar voice

[footage]
path = "take/me.mp4"
key = "none"                     # "green" keys a green screen onto the blue backdrop

[[scene]]
name = "Plan"
kind = "card"
line = "Here is the plan: a name, a model, and one instruction."
lead = 0.25                      # picture before the line starts
tail = 0.45                      # picture after it ends
shortest = 0.0
heading = "Here is the plan"
points = ["A name", "A model", "One instruction"]
reveal = ["PLAN_NAME", "PLAN_MODEL", "PLAN_INSTRUCTION"]   # each point lands on its word

[[scene]]
name = "Demo"
kind = "screen"
line = "Click run, and the answer streams in."
lead = 0.2
tail = 0.6
shortest = 4.0
screen = "takes/screen/demo.mp4"
title = "localhost:3000"
zoom = [{ cue = "DEMO_RUN", x = 0.82, y = 0.12, zoom = 2.0 }, { cue = "DEMO_ANSWER", zoom = 1.0 }]

[[cue]]                          # one [[cue]] for every name a reveal or zoom uses
name = "PLAN_NAME"
scene = "Plan"
word = "name"                    # nth = 2 for the second "name" in the line
```

The scene kinds:

| Kind | The presenter | The rest of the frame |
|---|---|---|
| `full` | full frame | nothing else |
| `card` | tall window on the right | a slide: heading and up to five points, each on its cue word |
| `screen` | corner square | a recording in a window; the camera springs in on each zoom key's word and back out |
| `broll` | none | full-frame clips that cut on spoken words, with an optional caption over each (faceless films) |
| `split`, `section`, `code`, `focus` | tall, tall, off, corner | the first film's own slides, written in Rust ([`film/src/slides.rs`](film/src/slides.rs), [`film/src/code.rs`](film/src/code.rs)): copy one to make a new kind |

`tools/voice.py` checks the script before it writes anything: unknown kinds, a card without a heading, a zoom or
reveal on a word that is not in that scene's line, and a take too short for a scene all stop it with the fix.

## What each command does

| Command | Tool | What it does |
|---|---|---|
| `axel study <video>` | [`tools/study.py`](film/tools/study.py) | Scene cuts by ffmpeg's scene score, a frame per shot, a labelled contact sheet, a pacing histogram, and the words said over each shot |
| `axel transcribe <video>` | [`tools/transcribe.py`](film/tools/transcribe.py) | Word-timed transcript. Deepgram nova-3 first, then ElevenLabs Scribe, then faster-whisper on your machine; cached per file |
| `axel init <take>` | [`axel.py`](axel.py) | A `script.toml` for your take: sentences merged into scenes of at least 3 s; a line said as a list becomes a card whose points land on the words that start them |
| `axel record …` | [`tools/record.sh`](film/tools/record.sh) | `screen`, `region` or `window` capture (gpu-screen-recorder, wf-recorder or x11grab), or `browser <url> [steps.json]`: real sandboxed Chrome driven step by step with a visible pointer ([`tools/browser/record.mjs`](film/tools/browser/record.mjs)) |
| `axel clock` | [`tools/voice.py`](film/tools/voice.py) | Voices (eleven) or cuts (footage) every line, then writes the clock: `src/cues.rs`, `tools/segments.txt`, `tools/screens.txt` |
| `axel screens` | [`tools/screen_plate.sh`](film/tools/screen_plate.sh) | Cuts every screen scene's recording to the film clock at 60 fps |
| `axel lipsync` | [`lipsync/run.py`](film/lipsync/run.py) | LatentSync on Modal for avatar mode |
| `axel stock …` | [`tools/stock.py`](film/tools/stock.py) | `videos <tag>`, `music <tag>`, `fetch <manifest>`: licensed Mixkit clips and tracks, with each clip's licence read from its own page and written to `runtime-media/broll/LICENCES.md` |
| `axel box <step>` | [`tools/daytona.py`](film/tools/daytona.py) | The build box: `up`, `sync`, `plate`, `build`, `test`, `frames 2,9,25`, `clip 20s..30s`, `render`, `down` |
| `axel render` | | Screens, sync, plate, build, test and render in one go |
| `axel gif …` | [`tools/gif.sh`](film/tools/gif.sh) | A two-pass palette GIF of a film or a stretch of it |

Keys (`DEEPGRAM_API_KEY`, `ELEVEN_LABS_API_KEY`, `DAYTONA_API_KEY`) come from the environment or a gitignored `.env`
through [`tools/keys.py`](film/tools/keys.py); none is ever printed.

## Your own footage, in detail

`voice.py` in footage mode does four things:

1. **Transcribes the take** with word times.
2. **Finds each script line** in that transcript. It aligns the script's words to the transcript's in order
   (difflib), so a misheard name or an added "um" does not lose the line; an unmatched word takes its time from its
   neighbours.
3. **Cuts each line's audio** from the take, with a short pad either side, at one loudness.
4. **Starts the plate `lead` seconds before the line was said.** Picture and voice come from the same moment, so the
   lips match by construction.

Two edge cases are handled rather than refused. If you start talking at the very top of the take, that scene's lead
shrinks to fit. If the take ends before a scene's tail, the scene ends with the take, provided the line itself fits.

**Checked against the finished film.** Feeding the first film back in as if it were a take, Deepgram found all eight
lines, and the cue words landed within 0.2 s of the original clock for 11 of 15 cues (worst: "Run", 0.42 s late, on
music-mixed audio). Local Whisper placed the lines too, with its first word snapped to 0.0 s, which is the case the
lead-shrinking handles.

## Faceless films, in detail

A faceless explainer is a voice over pictures that change on the words: stock clips in the hook, then diagrams and
code. A script with no scene of a presenter kind (`full`, `card`, `split`, `section`, `focus` or `screen`) is faceless, needs
no footage (`[footage] path = "none"`) and draws no name card unless it has a `[presenter]` table.

```toml
[voice]
mode = "edge"                    # free: Microsoft Edge's neural voices, word-timed. "eleven" works too
edge_voice = "en-NG-AbeoNeural"
edge_rate = "+4%"

[[music]]                        # a bed under the voice from this scene to the next bed (or the end)
path = "music/digital-clouds.mp3"
from = "Open"
gain_db = -13.0                  # against the voice lines, which share its loudness (-16 LUFS)
duck_db = -3.0                   # further down while the voice speaks
fade = 1.2

[[scene]]
name = "Crew"
kind = "broll"
line = "... and I have a laptop that is ninety-nine percent full."
clips = [
  { path = "runtime-media/broll/crew.mp4", in = 3.0 },
  { path = "runtime-media/broll/laptop.mp4", cue = "CREW_LAPTOP", caption = "Disk: 99% full" },
]
```

The first clip starts with the scene; each later clip cuts in 50 ms before its cue word, so the picture changes as
the word lands. `in` is where in the clip to start. `voice.py` writes the cut list to `tools/brolls.txt` and the
captions and music to `src/cues.rs`; the build box cuts `runtime-media/broll.mp4` from it at 60 fps (frame N of the
plate is frame N of the film), filling the frame and warning when a clip is shorter than its stretch.

The music is loudness-matched to the voice lines when the clock is written, then mixed in the render with FFrames'
ducking, so it dips under speech and comes back up in the gaps.

**Where the stock comes from.** Mixkit marks every video Free (commercial use, YouTube included, no attribution) or
Restricted (personal use only), and `stock.py` reads that from each clip's own page and refuses a Restricted one; all
Mixkit music is under its Free licence. Neither licence lets you share the files themselves, so they are gitignored
and fetched again from the manifest. Pexels and Pixabay are also free for this, through their APIs with a free key.
Film and TV clips are not licensed for this at all, however often explainers use them.

---

## A to Z: how the first film was made

### 1. Get the reference

The look came from a talk posted on X. Only the first ten minutes were needed, at 1080p with sound:

```bash
yt-dlp -F --no-playlist "https://x.com/0xMovez/status/2127050304856195145"     # list formats
yt-dlp --no-playlist -f "hls-1627+hls-audio-128000-Audio" \
  --download-sections "*0:00-10:00" --merge-output-format mp4 \
  -o "0xMovez_first10min_1080p.%(ext)s" "https://x.com/0xMovez/status/2127050304856195145"
```

`--download-sections` fetches only that window of the HLS stream: about 128 MB instead of the full talk. The video
is someone else's post, so it is not in this repo.

### 2. Study it

Frames were pulled at the cut points and measured in pixels: the tall window (3 px frame, radius 36, at 1420,162,
450 × 756), the corner square (257 × 258 at 1560,762, radius 10), the name card, the colour bar, type sizes, and the
timing of each build (about 0.2 s fades, no movement). The findings became
[`reference/stage-playbook.html`](reference/stage-playbook.html). `axel study` now does the measurable half of this
for any video; on the finished film it finds all eight cuts at the exact scene boundaries.

Three rules from the study shaped everything after it:

1. **Hard cuts between placements.** The presenter jumps between full, tall and corner with no transition.
2. **One continuous take.** Every placement is a crop of the same picture, so motion never jumps at a cut.
3. **Slides build in place.** Elements fade in where they sit; nothing flies in.

### 3. Find a presenter

The real presenter could not be reused, so the first film uses a green-screen stock clip, Mixkit 28287 ("Man talking
head on a chroma background"), free to use but not to redistribute: `axel take` downloads it. The green was sampled
from the frame (`0x66DD09`) and keyed with ffmpeg, tuned on stills until the hair edge held and the shirt kept no
green cast:

```bash
colorkey=0x66DD09:0.28:0.07,despill=type=green:mix=0.35:expand=0
```

`colorkey` gives a cleaner edge than `chromakey` on this clip; `despill` at 0.35 pulls the green fringe out of the
white shirt without greying it. In `script.toml` this is `key = "green"` with `key_colour = "0x66DD09"`.

### 4. Version 1: HTML with HyperFrames

The first build was HTML: [`hyperframes/index.html`](hyperframes/index.html) is the master timeline, and each scene
is a composition in [`hyperframes/compositions/`](hyperframes/compositions/). The keyed presenter played as a VP9 WebM
with alpha, voiced by edge-tts with subtitle files for word times.

```bash
cd hyperframes && npm run dev      # preview
npm run render                     # MP4 (hyperframes@0.10.0)
```

It matched the reference, but camera moves stepped instead of gliding. A browser screenshot pipeline snaps text and
shapes to whole pixels at 30 fps, so a slow zoom moves in visible one-pixel jumps. That was the reason for version 2.

### 5. Version 2: Rust, FFrames and Skia at 60 fps

[`film/`](film/) is a Rust crate on [FFrames](https://fframes.studio) 1.2.1-rc.30. FFrames calls a function for every
frame; the function returns an SVG tree, and Skia rasterises it on the CPU at sub-pixel precision. That fixes the
stepping, and 60 fps doubles the motion samples.

| File | Lines | Job |
|---|---|---|
| `src/main.rs` | 46 | CLI entry: media providers, the FFV1 master encoder, the audio limiter, Skia CPU as the renderer |
| `src/lib.rs` | 331 | The film: scenes and their kinds, the presenter's placements, the lower third, the voice tracks, the tests |
| `src/kit.rs` | 254 | Easing, the spring camera, the cursor glide, text, shadows, dash-draw, the colour bar |
| `src/slides.rs` | 306 | The general `card`, and the first film's Split, Section and Focus slides |
| `src/code.rs` | 369 | The code scene: an editor window, a selection, a cursor click, a camera that follows |
| `src/screen.rs` | 149 | The screen scene: a recording in a window, a camera driven by zoom keys |
| `src/cues.rs` | generated | Scenes, kinds, voice times, cue words, cards and zoom keys, written by `tools/voice.py` |

**One frame, start to finish.** `Film::render_frame` finds the scene and its kind, asks FFrames for the same frame
of the presenter plate (and of the screen plate in a screen scene), and draws slide, presenter and lower third:

```rust
fn render_frame<'a>(&'a self, frame: Frame, ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
    let g = frame.global_index;
    let kind = KINDS[Self::scene_at(g)];
    let place = place_of(kind);
    let rec = if kind == "screen" {
        frame.get_synced_video_frame(ctx, "screen.mp4", &SyncVideoFrameInput::default()).map(|f| f.into_image().href())
    } else { None };
    let plate = if place == Place::Off { None } else {
        frame.get_synced_video_frame(ctx, "plate.mp4", &SyncVideoFrameInput::default()).map(|f| f.into_image().href())
    };
    fframes::svgr!(<svg width="1920" height="1080" viewBox="0 0 1920 1080">{self.draw(g, plate, rec)}</svg>)
}
```

Plate frame N is shown on film frame N. Every placement is a crop of that one frame, so the presenter's motion is
continuous across hard cuts (rule 2). A placement is a clip path plus a scaled image:

```rust
Place::Tall => {
    let (x, y, w, hh, r) = TALL;            // the window: 444 x 750 at (1423, 165), r33
    let (px, py, pw, ph) = TALL_PLATE;      // where the 1920x1080 plate sits so head and chest fill it
    fframes::svgr!(<g>
        <defs><clipPath id="tallcam"><rect x={x} y={y} width={w} height={hh} rx={r}/></clipPath></defs>
        <g clip-path="url(#tallcam)"><image href={h} x={px} y={py} width={pw} height={ph}/></g>
        <rect ... stroke={FRAME} stroke-width="3"/>
    </g>)
}
```

**Every animation is a pure function of time.** Nothing holds state between frames, so any frame renders alone and
workers can render out of order. The building blocks in `kit.rs`:

```rust
pub fn ramp(t: f32, a: f32, b: f32) -> f32 { clamp01((t - a) / (b - a)) }   // 0..1 through a..b
pub fn out3(x: f32) -> f32 { 1. - (1. - clamp01(x)).powi(3) }                // ease out
pub fn fade(t: f32, at: f32, dur: f32) -> f32 { out3(ramp(t, at, at + dur)) } // the reference's in-place build
```

A slide is a function of its scene time `t`. The Split slide, where each pattern card fades in on the word that
names it:

```rust
pub fn split(t: f32) -> Svgr<'static> {
    let pats  = (0..3).map(|i| pattern_card(i, fade(t, PAT_AT[i], 0.22))).collect::<Vec<_>>();
    let kinds = (0..4).map(|i| kind_card(i, fade(t, KIND_AT + i as f32 * 0.28, 0.22))).collect::<Vec<_>>();
    stage(fframes::svgr!(<g>
        {text(720., 270., Type::new(SANS, 500, 56., INK).track(-0.5), "middle", 1., "Three ways to wire agents")}
        {pats}{kinds}
    </g>))
}
```

**The camera** in the code and screen scenes works like a screen-recorder editor (Screen Studio, Cursorful). A
critically damped spring chases a target that jumps from shot to shot, so each move starts gently and settles
without overshoot. Zoom is sprung in log space, so 1×→2× feels as even as 2×→4×. It is integrated from t = 0 at
480 Hz on every call, which keeps it a pure function of `t`:

```rust
pub fn spring_camera(t: f32, settle: f32, target: impl Fn(f32) -> View) -> View {
    let omega = 4.74 / settle.max(0.05);           // 95% of the way in `settle` seconds
    let dt = 1. / 480.;
    let start = target(0.);
    let (mut x, mut y, mut z) = (start.x, start.y, start.zoom.ln());
    let (mut vx, mut vy, mut vz) = (0f32, 0f32, 0f32);
    for i in 0..(t.max(0.) / dt).round() as usize {
        let g = target(i as f32 * dt);
        let (gz, w2, d) = (g.zoom.ln(), omega * omega, 2. * omega);
        vx += (w2 * (g.x - x) - d * vx) * dt;  x += vx * dt;
        vy += (w2 * (g.y - y) - d * vy) * dt;  y += vy * dt;
        vz += (w2 * (gz - z) - d * vz) * dt;   z += vz * dt;
    }
    View { x, y, zoom: z.exp() }
}
```

In a screen scene the target comes from the zoom keys in `script.toml`, each placed 0.35 s before its cue word so
the frame has arrived when the word lands.

**Tests guard the clock** (`axel box test`, 15 tests): scenes are contiguous and sum to the film's frame count, voice
lines start in order and end inside their scenes, the plate and screen segments match the scenes, card points and
zoom keys land inside their scenes, and the cameras settle without overshooting, jumping or leaving the stage.

### 6. Build notes that cost time

- **Pin FFrames with the lockfile.** Without the pinned `Cargo.lock`, cargo picks `fframes-media 1.4.1`, which does
  not compile against rc.30.
- **Use the prebuilt Skia.** `fframes_skia_renderer` with features `["vulkan", "cli"]` downloads a prebuilt Skia, and
  the film still renders on the CPU. Without them, `skia-bindings` tries to build Skia from googlesource.
- **Fonts ship in the repo.** Google Sans and Google Sans Code are SIL Open Font License 1.1 in
  [google/fonts](https://github.com/google/fonts/tree/main/ofl/googlesans), so the static instances sit in
  `film/media/` and their licences in `film/licences/`. `fframes::include_media_dir!` embeds `film/media/` and refuses
  any file there that is not media, so `axel box sync` refuses one too. `tools/fonts.sh` refreshes the fonts.
- **Frame count.** FFrames writes its MKV with a millisecond timebase, so 1/60 s rounds and duplicates timestamps,
  and the first render had 2700 of 2790 frames. `tools/encode.sh` renumbers frames with `setpts=N/(60*TB)`.

### 7. Render on a cloud sandbox

The laptop was low on disk and slow at compiling Skia, so the film builds and renders on a Daytona sandbox through
its REST toolbox API, with no SDK ([`film/tools/daytona.py`](film/tools/daytona.py)). Long steps run detached and
are polled, so a dropped request never kills a render. A request that may not have reached the server is retried;
a POST that reached it is not, so nothing runs twice. A cold build takes about 80 s with the prebuilt Skia, a warm
one under 20 s. The slowest part of a render session was the download back to the laptop, at about 20 KB/s.

[`film/tools/plate.sh`](film/tools/plate.sh) cuts the presenter plate: each scene's stretch of the take, keyed onto
the backdrop or used as filmed, concatenated into one 60 fps plate that lines up frame for frame with the film.

### 8. The voice decides the clock

In avatar mode, `voice.py` voices each line with ElevenLabs (`eleven_v3`, the voice "Frank") through
`/with-timestamps`, which returns a time for every character; those become word times. One line was re-taken until
"Verde" stopped coming out as "Vedic".

Each scene then lasts `lead + spoken + tail` seconds, or longer when a build has to hold after a word, rounded up to
a tenth. That goes into [`film/src/cues.rs`](film/src/cues.rs) with every cue word's time:

```text
pub const SCENES: [(&str, f32, f32); 8] = [("Open", 0.0, 4.2), ("Split", 4.2, 14.0), ...];
pub const KINDS: [&str; 8] = ["full", "split", "full", "section", "code", "full", "focus", "full"];
pub const SPLIT_SEQUENTIAL: f32 = 1.156;   // "Sequential", seconds into its line
```

Moving the script out of Python constants into `script.toml` left this clock byte for byte the same; the only
addition is `TAKE`, the take's length, which the plate test now reads instead of a hard-coded 15.95.

### 9. Lip-sync

The stock presenter says other words, so his mouth was re-driven to the new voice with
[LatentSync 1.6](https://github.com/bytedance/LatentSync) (ByteDance, Apache-2.0) on a Modal L40S GPU:

- [`film/lipsync/modal_app.py`](film/lipsync/modal_app.py): a Python 3.11 image clones LatentSync at a pinned commit;
  the weights live on a Modal Volume so they download once. Each call gets one GPU, a 1500 s timeout and at most four
  containers, which stop 60 s after their last job.
- [`film/lipsync/run.py`](film/lipsync/run.py) cuts each on-screen scene from the take at 25 fps (LatentSync's rate),
  builds its audio (the line at its lead, padded with silence) and sends every scene in parallel.
- [`film/lipsync/merge.py`](film/lipsync/merge.py) puts the result back on the 60 fps take. Interpolating the 25 fps
  output smeared the hands, so only the mouth is taken: for output frame t, take synced frame ⌊t·25⌋ and its
  original, mask where they differ, move the patch with Farneback optical flow to where the face is at t, and blend
  it over the real frame.

LatentSync writes BT.601 colour from BT.709 input; `colormatrix=bt709:bt601` undoes it (mean error 51 → 8 levels).
Only the mouth changes, so the body language still follows the words the actor said when filmed. Your own footage
avoids the problem entirely.

### 10. Ten slide styles with the presenter inside

The last stage explored layouts where the presenter is part of the slide. One brief
([`styles/brief-common.md`](styles/brief-common.md)) set the contract: the keyed presenter as a WebM with alpha and
voice, word times, a 1920 × 1080 stage, and every animation a pure function of `video.currentTime`, so `?t=4.2` opens
the scene paused at that moment. Open Design ran ten styles in parallel; eight finished.

![Eight styles, five beats each](docs/img/styles-overview.jpg)

From the top: Keynote glass, Swiss editorial, Halftone poster, Ink on glass, Product canvas, Bento grid, Data wall,
Engineer's HUD. Each is a self-contained `index.html` in [`styles/designs/`](styles/designs/), next candidates for
new scene kinds.

---

## Costs

Measured on 30 November and 1 December 2026, except where a row says otherwise.

| Service | What it did | Measured | Billed |
|---|---|---|---|
| **Modal** | LatentSync on an L40S: image builds, weights, 8 scene syncs in 3 GPU batches | $0.43 (GPU $0.39) | $0.00, inside the $30 free credits |
| **Daytona** | 4 boxes of 4 vCPU / 8 GiB: three for the first film (7.6 h, 0.7 h, 0.4 h), one for building and testing Axel (about 0.8 h) | at most $3.20 at $0.332/h; less where a box auto-stopped | unmeasured: Daytona exposes no usage endpoint to this key |
| **ElevenLabs** | `eleven_v3` for 8 lines plus retakes, Scribe checks | 9,176 of 40,000 characters this cycle | Starter, $6 a month; the account showed a failed payment on 1 December, which is why transcription fell back to Deepgram |
| **Deepgram** | nova-3 transcription, about 2.3 minutes of audio across the tests | unmeasured: this key lacks the `usage:read` scope | unmeasured |
| **Open Design** | 10 style runs | the local Claude Code agent | no metered charge |
| faster-whisper, ffmpeg, Playwright, yt-dlp, Mixkit | local transcription, encoding, recording, download, footage | free | $0.00 |

Daytona's rate is $0.0504 per vCPU-hour and $0.0162 per GiB-hour, billed per second
([pricing](https://www.daytona.io/pricing)).

### Projections

Per finished 46-second film:

| Step | Avatar | Your own video |
|---|---|---|
| Voice | ElevenLabs, $0.10–0.30 | none: your audio |
| Transcription | none | Deepgram at its published pay-as-you-go rate, a few cents a film (unmeasured here); free with local Whisper |
| Lip-sync | LatentSync on Modal, $0.30–0.40 | none: picture and voice come from the same moment |
| Render | Daytona, about $0.15 | Daytona, about $0.15 |
| **Total** | **$0.55–0.85** | **about $0.15–0.20** |

At ten films a month that is $6–9 for avatar films and about $2 for your own footage. InfiniteTalk, which regenerates
head and body to the audio, is the next lip-sync model to try for avatars, at an estimated $3–8 a film (not run).

---

## Repository

| Folder | What it is |
|---|---|
| [`axel.py`](axel.py), [`bin/axel`](bin/axel) | The CLI |
| [`film/`](film/) | The Rust crate, `script.toml`, and every tool (`film/tools/`, `film/lipsync/`) |
| [`reference/`](reference/) | The study of the original reference |
| [`hyperframes/`](hyperframes/) | Version 1 in HTML |
| [`styles/`](styles/) | Ten slide styles with the presenter inside |
| [`skill/axel/`](skill/axel/SKILL.md) | The Claude Code skill that runs this process with you |
| [`x-article/`](x-article/) | A short article about the build |

Not in the repo: the reference video (someone else's post), the stock presenter (free to use, not to redistribute;
`axel take` fetches it), and anything cut from either.

The first film is a study of a Google-style talk. The Google logo and Gemini branding are left out, and the lower
third uses a neutral mark.

## Licence

Axel's code, scripts, skill and docs are under the [MIT licence](LICENSE). The Google Sans fonts in `film/media/`
keep their own SIL Open Font License 1.1 ([`film/licences/`](film/licences/)), and LatentSync, which the lip-sync step
downloads at run time, is Apache-2.0.
