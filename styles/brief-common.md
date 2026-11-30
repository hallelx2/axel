
## What every style shares (read all of it before you start)

You are designing one scene of a talk film: a presenter explains three ways to wire AI agents together, and the slide
and the presenter are **one composition**, not a slide with a webcam stuck on it. The current film (see
`ref-current.jpg`) puts him in a box beside a white card. It works, and it is the bar to beat by a wide margin. This
project is one of ten, each a different visual style. Yours is named above. Make it the best version of that style
anyone has seen: the kind of frame people screenshot and ask "what did you make this with?".

### The files in this project

- `speaker.webm` — the presenter, keyed (VP9 with alpha), 1080×1080, 30 fps, 9.8 s, **with his voice**. His head sits
  around x 450–700, y 60–470 in that square; hands come up to chest height. He is real footage: do not redraw him.
- `speaker-1.png`, `speaker-4.png`, `speaker-7.png` — stills with alpha at 1, 4 and 7 s, for the poster frame.
- `voice.m4a` — the same voice alone.
- `ref-current.jpg` — the current film, six frames. The bar to beat.

### What the scene says (the voice, with word times in seconds from the start of `speaker.webm`)

> Three patterns. Sequential chains models in a pipeline. Parallel runs several at once, and merges them.
> Hierarchical lets a router pick the specialist.

| t (s) | word | what should happen on screen |
|---|---|---|
| 0.25 | "Three patterns" | the scene's title lands: **Three ways to wire agents** |
| 1.41 | "Sequential" | pattern 1 builds: input → model → model → output, a pulse travelling the chain |
| 3.58 | "Parallel" | pattern 2 builds: one input fans out to three models at once, then merges into an aggregator |
| 6.23 | "Hierarchical" | pattern 3 builds: a router at the top picks one of several specialists below |
| 8.47 | "specialist" | the router's choice lights up: one specialist is chosen; hold to the end |

Each diagram is drawn in code (SVG/CSS), animated in step with the words, and readable at a glance: a few nodes, a
few edges, short labels ("Input", "LLM", "Router", "Aggregator", "Output", "Specialist"). No paragraphs on screen.

### The page you deliver

- `index.html`, a **1920×1080 stage** that scales to fit any window (letterboxed, never cropped, never scrolled).
- A click anywhere (or Space) plays the scene from the start with the voice; it ends holding the last frame.
- **Everything moves from one clock: `t = video.currentTime`.** Every animation is a pure function of `t`, computed in
  a `requestAnimationFrame` loop. No CSS keyframes or transitions that run on their own wall clock, no setTimeout
  choreography. This is so the scene can be scrubbed and rendered frame by frame later.
- `index.html?t=4.2` opens **paused at that time**, fully drawn, with the video seeked there (wait for `seeked` before
  drawing). This is how the frames are checked; it must be exact.
- The presenter is the `<video>` (muted only in `?t=` mode), composited with CSS. You may crop him, scale him,
  mask him, put him behind or in front of things, tint him through a filter, put a shadow under him: whatever the
  style calls for. He must stay recognisable and his face must never be covered.
- The lower third (name strip) reads **Halleluyah** with **Agents Engineering** under it, styled for your look.
- Self-contained: inline CSS and JS, no frameworks. Google Fonts are fine. No other network requests.
- No Google, Gemini or any other company's logo or brand colours used as a brand. This is the presenter's own talk.

### The bar

- Type is chosen, not defaulted: no Inter/Roboto/Arial unless the style demands a grotesk and you can say why.
- Motion has weight: springs or well-chosen easing, staggered entrances, nothing linear unless it is a travelling
  pulse. Nothing pops in on a single frame. Nothing jitters.
- Composition is deliberate: the presenter, the title and the diagram share one grid; alignments are exact.
- Depth where the style wants it: real shadows, light, layering, parallax between the presenter and the slide.
- Before you finish, open `index.html?t=0.5`, `?t=2.5`, `?t=5`, `?t=7.5` and `?t=9.6` and look at each one. Fix
  anything clipped, overlapping, misaligned, unreadable, or half-built. Then fix it again.

Write a short `NOTES.md`: the style's name, its five defining mechanics, the fonts and colours used, and how the
presenter is integrated. Keep it under 20 lines.
