# Presenter stage film

A 46-second talk-to-camera explainer where a presenter shares the frame with animated slides. It cuts between three
placements (full frame on a blue backdrop, a tall window beside a slide card, a small corner square). It is voiced
by ElevenLabs, its lips are re-driven to that voice by LatentSync, every frame is drawn in Rust with Skia at 60 fps,
and it is rendered on a cloud sandbox.

![The finished film, six frames](docs/img/final-contact-sheet.jpg)

This repository holds everything that went into it, in the order it was made:

| Folder | What it is |
|---|---|
| [`reference/`](reference/) | The study of the reference video: layout, type, colour, placements and transitions, measured frame by frame |
| [`hyperframes/`](hyperframes/) | Version 1: the same film as HTML compositions, rendered with HyperFrames |
| [`film/`](film/) | Version 2, the one that shipped: a Rust crate on FFrames + Skia, its voice, lip-sync and render tooling |
| [`styles/`](styles/) | Ten slide styles with the presenter built in, briefed to Open Design; eight finished |
| [`skill/`](skill/) | The Claude Code skill that repeats this whole process for a new film |
| [`x-article/`](x-article/) | A short X article about the build, with its export bundle |

What is **not** in the repo, and why:

- **The presenter footage.** It is Mixkit clip 28287 ("Man talking head on a chroma background"), free to use but not
  to redistribute. Download it yourself (step 3).
- **Everything derived from that footage:** the keyed plate, the lip-synced clips, the speaker cut-outs, the rendered
  MP4.
- **The Google Sans fonts,** which are not open-licensed. Put licensed copies in `film/media/` (see step 6).
- **The reference video,** which is someone else's post on X.

---

## A to Z

### 1. Get the reference

The look came from a talk posted on X: a presenter cut between a full frame and windows beside Google-style slide
cards. Only the first ten minutes were needed, at 1080p with sound:

```bash
yt-dlp -F --no-playlist "https://x.com/0xMovez/status/2127050304856195145"     # list formats
yt-dlp --no-playlist -f "hls-1627+hls-audio-128000-Audio" \
  --download-sections "*0:00-10:00" --merge-output-format mp4 \
  -o "0xMovez_first10min_1080p.%(ext)s" "https://x.com/0xMovez/status/2127050304856195145"
```

`--download-sections` fetches only that window of the HLS stream: about 128 MB instead of the full talk.

### 2. Study it

Frames were pulled with ffmpeg at the cut points and measured in pixels: the tall window's frame (3 px, radius 36,
at 1420,162, 450 × 756), the corner square (257 × 258 at 1560,762, radius 10), the name card, the colour bar, the
type sizes and the timing of each build (about 0.2 s fades, no movement). The findings became a one-page playbook,
[`reference/stage-playbook.html`](reference/stage-playbook.html).

Three rules from the study shaped everything after it:

1. **Hard cuts between placements.** The presenter jumps between full, tall and corner with no transition.
2. **One continuous take.** Every placement is a crop of the same picture, so his motion never jumps at a cut.
3. **Slides build in place.** Elements fade in where they sit; nothing flies in.

### 3. Find a presenter

The real presenter could not be reused, so the film uses a green-screen stock clip. Mixkit's chroma-key listings
were searched for a talking head that faces camera with natural hand movement, and clip 28287 was chosen:

```bash
mkdir -p film/take && curl -s -o film/take/28287-1080.mp4 "https://assets.mixkit.co/videos/28287/28287-1080.mp4"
```

The green was sampled from the frame (`0x66DD09`), then keyed with ffmpeg. The settings were tuned against stills
until the hair edge held and the shirt kept no green cast:

```bash
colorkey=0x66DD09:0.28:0.07,despill=type=green:mix=0.35:expand=0
```

`colorkey` gives a cleaner edge than `chromakey` on this clip; `despill` at 0.35 pulls the green fringe out of the
white shirt without greying it.

### 4. Version 1: HTML with HyperFrames

The first build was HTML: [`hyperframes/index.html`](hyperframes/index.html) is the master timeline, and each scene is
a composition in [`hyperframes/compositions/`](hyperframes/compositions/) (`split.html`, `section.html`, `code.html`,
`focus.html`, `lowerthird.html`). The keyed presenter played as a VP9 WebM with alpha. The voice was edge-tts, a free
Microsoft voice, with subtitle files giving word times (`hyperframes/vo/`).

```bash
cd hyperframes && npm run dev      # preview
npm run render                     # MP4 (hyperframes@0.10.0)
```

It matched the reference closely, but camera moves stepped instead of gliding. A browser screenshot pipeline snaps
text and shapes to whole pixels at 30 fps, so a slow zoom moves in visible one-pixel jumps. That was the reason for
version 2.

### 5. Version 2: Rust, FFrames and Skia at 60 fps

[`film/`](film/) is a Rust crate built on [FFrames](https://fframes.studio) 1.2.1-rc.30, the same version and lockfile
as the MBPrep films. FFrames calls a function for every frame; the function returns an SVG tree, and Skia rasterises
it on the CPU at sub-pixel precision. That fixes the stepping, and 60 fps doubles the motion samples.

**The shape of the code.**

| File | Lines | Job |
|---|---|---|
| `src/main.rs` | 46 | CLI entry: media providers, the FFV1 master encoder, the audio limiter, Skia CPU as the renderer |
| `src/lib.rs` | 281 | The film: scenes, the presenter's three placements, the lower third, the voice tracks, the tests |
| `src/kit.rs` | 254 | The toolkit: easing, the spring camera, the cursor glide, text, shadows, dash-draw, the colour bar |
| `src/slides.rs` | 264 | The Split, Section and Focus slides |
| `src/code.rs` | 369 | The code scene: an editor window, typed code, a selection, a cursor click, a camera that follows |
| `src/cues.rs` | 57, generated | Scene times, voice times and word cues, written by `tools/voice.py` |

**One frame, start to finish.** `Film::render_frame` finds the scene from the frame index, asks FFrames for the same
frame of the presenter plate, and draws slide, presenter and lower third in that order:

```rust
fn render_frame<'a>(&'a self, frame: Frame, ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
    let g = frame.global_index;
    let place = place_of(SCENES[Self::scene_at(g)].0);
    let plate = if place == Place::Off { None } else {
        frame.get_synced_video_frame(ctx, "plate.mp4", &SyncVideoFrameInput::default())
             .map(|f| f.into_image().href())
    };
    fframes::svgr!(<svg width="1920" height="1080" viewBox="0 0 1920 1080">{self.draw(g, plate)}</svg>)
}
```

Plate frame N is shown on film frame N. Every placement is a crop of that one frame, so the presenter's motion is
continuous across hard cuts, which is rule 2 from the study. A placement is a clip path plus a scaled image:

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

A slide is a function of its scene time `t`. Here is the whole Split slide, where each pattern card fades in on the
word that names it:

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

**The camera in the code scene** is a screen-recorder camera, the Screen Studio / Cursorful feel. A critically damped
spring chases a target that jumps from shot to shot, so each move starts gently and settles without overshoot. Zoom
is sprung in log space, so 1×→2× feels as even as 2×→4×. It is integrated from t = 0 at 480 Hz on every call, which
keeps it a pure function of `t`:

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

The cursor uses `glide`, which eases between keyframes and bows the path slightly to one side, because straight
cursor lines read as robotic.

**Tests guard the clock** (`cargo test`, 10 tests): scenes are contiguous and sum to the film's frame count, every
voice line starts in order and ends inside its scene, the plate segments match the scenes, and the camera settles
without overshooting or leaving the backdrop.

### 6. Build notes that cost time

- **Pin FFrames with the lockfile.** Without MBPrep's `Cargo.lock`, cargo picks `fframes-media 1.4.1`, which does not
  compile against rc.30.
- **Use the prebuilt Skia.** `fframes_skia_renderer` with features `["vulkan", "cli"]` downloads a prebuilt Skia, and
  the film still renders on the CPU. Without those features, `skia-bindings` tries to build Skia from googlesource,
  which the build box could not reach.
- **Fonts.** `fframes::include_media_dir!` embeds `film/media/` at compile time. Put `GoogleSans-400/500/700.ttf` and
  `GoogleSansCode-400.ttf` there, or change `SANS`/`MONO` in `kit.rs` to fonts you have.
- **Frame count.** FFrames writes its MKV with a millisecond timebase, so 1/60 s rounds and duplicates timestamps,
  and the first render had 2700 of 2790 frames. `tools/encode.sh` renumbers frames with `setpts=N/(60*TB)` before
  encoding.

### 7. Render on a cloud sandbox

The laptop was low on disk and slow at compiling Skia, so the film builds and renders on a Daytona sandbox. That is
[`film/tools/daytona.py`](film/tools/daytona.py), driven through Daytona's REST toolbox API with no SDK:

```bash
python3 tools/daytona.py up        # 4 vCPU / 8 GiB box; installs Rust, clang, ffmpeg
python3 tools/daytona.py sync      # uploads the crate; skips media whose hash has not changed
python3 tools/daytona.py plate     # uploads the take once, cuts the presenter plate on the box
python3 tools/daytona.py build     # cargo build --release (about 100 s warm)
python3 tools/daytona.py frames 2,9,25   # stills for checking
python3 tools/daytona.py render    # FFV1 master -> output/google-stage.mp4 (render about 130 s)
python3 tools/daytona.py down      # delete the box
```

Long steps run detached and are polled, so a dropped request never kills a render. Requests that may not have
reached the server are retried; a POST that reached it is not, so nothing runs twice. The slowest part was not the
render but the download back to the laptop, at about 20 KB/s, roughly 15 minutes for 17 MB. CRF 18 (SSIM 0.997
against the master) keeps the file at half the size of CRF 14.

[`film/tools/plate.sh`](film/tools/plate.sh) cuts the presenter plate. It cuts each scene's stretch of the take,
keys it and lays it over the backdrop (`media/cyc.png`), then concatenates the scenes into one 60 fps plate that
lines up frame for frame with the film.

### 8. The voice decides the clock

[`film/tools/voice.py`](film/tools/voice.py) voices eight lines with ElevenLabs (`eleven_v3`, the voice "Frank"). It
uses the `/with-timestamps` endpoint, so every character comes back with a time, and turns those into word times. It
checks each take with ElevenLabs Scribe, and one line was re-taken until "Verde" stopped coming out as "Vedic".

Then it writes the film's clock. Each scene lasts `lead + spoken + tail` seconds, or longer when a build has to hold
after a word, rounded up to a tenth. The script writes that into [`film/src/cues.rs`](film/src/cues.rs) along with
every cue word's time:

```text
pub const SCENES: [(&str, f32, f32); 8] = [("Open", 0.0, 4.2), ("Split", 4.2, 14.0), ...];
pub const SPLIT_SEQUENTIAL: f32 = 1.156;   // "Sequential", seconds into its line
```

It also writes [`film/tools/segments.txt`](film/tools/segments.txt), which tells `plate.sh` where to cut. Changing
one line of the script retimes the scenes, the slide builds, the cursor and the plate, and the tests confirm the
result still fits together.

```bash
python3 tools/voice.py              # voice every line, write cues.rs and segments.txt
python3 tools/voice.py --cues-only  # rewrite the clock from existing audio
```

The key is read from `ELEVEN_LABS_API_KEY` or a gitignored `.env`, and is never printed.

### 9. Lip-sync

The stock presenter says other words, so his mouth was re-driven to the new voice with
[LatentSync 1.6](https://github.com/bytedance/LatentSync) (ByteDance, Apache-2.0) on a Modal L40S GPU:

- [`film/lipsync/modal_app.py`](film/lipsync/modal_app.py): the Modal app. A Python 3.11 image clones LatentSync at a
  pinned commit; the weights live on a Modal Volume so they download once. It limits each call to one GPU, a
  1500 s timeout and four containers at most, and containers stop 60 s after their last job.
- [`film/lipsync/run.py`](film/lipsync/run.py) cuts each on-screen scene from the take at 25 fps (LatentSync's rate)
  and builds its audio: the voice line at its lead, padded with silence. It sends every scene in parallel with
  `starmap`.
- [`film/lipsync/merge.py`](film/lipsync/merge.py) puts the result back on the 60 fps take. Interpolating LatentSync's
  25 fps output to 60 fps smeared the hands, so only the mouth is taken from it:
  1. For output frame t, take synced frame k = ⌊t·25⌋ and the original frame it was made from.
  2. The mask is where those two differ (the repainted mouth), cleaned to one feathered blob.
  3. Farneback optical flow moves the patch from where the face was at k/25 to where it is at t.
  4. The patch is blended over the real 60 fps frame. The hands stay real footage.

LatentSync writes BT.601 colour from BT.709 input; `colormatrix=bt709:bt601` undoes it (mean error 51 → 8 levels).

```bash
modal run lipsync/modal_app.py::warm     # build the image and fetch weights once
python3 lipsync/run.py                   # sync every on-screen scene -> lipsync/out/<scene>.25.mp4
uv run --with opencv-python-headless --with numpy python lipsync/merge.py   # -> <scene>.60.mp4
```

`plate.sh` uses a scene's `.60.mp4` in place of the raw take whenever one exists.

**Where it falls short.** Only the mouth changes. Head movement and gestures still follow the words the actor was
saying when filmed, so the mouth is right but the body language does not match. InfiniteTalk, which regenerates
head, face and body to the audio, is the next model to test.

### 10. Ten slide styles with the presenter inside

The last stage explored layouts where the presenter is part of the slide rather than a box beside it. One brief
([`styles/brief-common.md`](styles/brief-common.md)) carried the shared contract: the keyed presenter as a WebM with
alpha and voice, the script with word times, a 1920 × 1080 stage, and every animation a pure function of
`video.currentTime`. That contract makes `?t=4.2` open the scene paused at exactly that moment. Each style added its
own brief ([`styles/briefs/`](styles/briefs/)), and Open Design ran ten projects in parallel on its local daemon.

[`styles/shoot.mjs`](styles/shoot.mjs) opens each design at five beats in real Chrome (sandbox on) and saves stills.
Eight styles finished; Documentary kinetic and Paper collage failed in Open Design and were not re-run.

![Eight styles, five beats each](docs/img/styles-overview.jpg)

From the top: Keynote glass, Swiss editorial, Halftone poster, Ink on glass, Product canvas, Bento grid, Data wall,
Engineer's HUD. Each design is a single self-contained `index.html` in [`styles/designs/`](styles/designs/). They
need `speaker.webm` beside them, made by keying the Split scene (step 3's filter, then
`-c:v libvpx-vp9 -pix_fmt yuva420p`).

---

## Costs

Measured on 30 November 2026, apart from the Daytona row: Daytona exposes no usage endpoint to this key, so its
figure is worked out from its published price and how long each box was up.

| Service | What it did | Measured | Billed to card |
|---|---|---|---|
| **Modal** | LatentSync on an L40S: image builds, weight download, 8 scene syncs in 3 GPU batches (a one-scene test, the six-scene run, one re-run) | $0.43 (GPU $0.39, CPU $0.03, memory $0.01, egress < $0.01) | $0.00, covered by the $30 free credits ($29.57 left) |
| **Daytona** | 3 sandboxes of 4 vCPU / 8 GiB / 10 GiB disk, up 7.6 h, 0.7 h and 0.4 h | at most $2.90 (8.7 h × $0.332/h); less where the box auto-stopped after 60 idle minutes | not checked: whether credits covered it is unmeasured |
| **ElevenLabs** | `eleven_v3` voice for 8 lines (642 characters a take, plus retakes and 6 voice samples), Scribe checks | 9,176 of 40,000 characters used this cycle on Starter | Starter plan, $6 a month |
| **Open Design** | 10 style runs (20 including the 10 that a daemon restart cancelled) | runs on the local Claude Code agent | no metered charge |
| edge-tts, yt-dlp, ffmpeg, HyperFrames, Mixkit | v1 voice, download, encoding, v1 render, footage | free | $0.00 |

Daytona's rate is $0.0504 per vCPU-hour and $0.0162 per GiB-hour of memory, billed per second, with 5 GiB of disk
free ([pricing](https://www.daytona.io/pricing)). A 4 vCPU / 8 GiB box is $0.332 an hour while running.

### Projections

Per finished 46-second film, from the measured runs:

| Step | Unit cost | Per film | Per minute of film | 10 films a month |
|---|---|---|---|---|
| Voice (ElevenLabs Starter, $6 / 40k chars) | $0.15 per 1,000 chars | $0.10 (one take of 642 chars), $0.30 with retakes | $0.13–0.39 | $1–3, inside the $6 plan |
| Lip-sync (LatentSync, Modal L40S) | measured $0.27 for six scenes | $0.30–0.40 | $0.39–0.52 | $3–4, inside the free credits for ~70 films |
| Render (Daytona 4 vCPU box) | $0.332 per hour | $0.15 (about 26 minutes up, most of it the download) | $0.20 | $1.50 |
| **Total** | | **$0.55–0.85** | **$0.72–1.11** | **$6–9** |
| Lip-sync upgrade: InfiniteTalk on an H100 (not yet run) | unmeasured | $3–8 estimated | $4–10 | $30–80 |

Moving the render to Modal as well would cut the 15-minute download, which is wall-clock time rather than money: the
box's per-hour cost is small, and most of a render session was spent waiting on that download.

---

## Running it again

The [`skill/presenter-stage-film/SKILL.md`](skill/presenter-stage-film/SKILL.md) skill walks an agent through the
same process for a new script or a new look. In short:

```bash
# 1. footage: download a green-screen take, sample its green, tune the key on stills
# 2. voice and clock
cd film && python3 tools/voice.py
# 3. lip-sync (optional)
python3 lipsync/run.py && uv run --with opencv-python-headless --with numpy python lipsync/merge.py
# 4. render
python3 tools/daytona.py up && python3 tools/daytona.py sync && python3 tools/daytona.py plate \
  && python3 tools/daytona.py build && python3 tools/daytona.py render && python3 tools/daytona.py down
```

The Google look is a replication for study. The Google logo and Gemini branding are left out, and the lower third
uses a neutral mark in their place.
