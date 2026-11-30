# Halftone Duotone Poster

A three-ink screen-printed gig poster: cool uncoated paper, navy key plate, signal-red flats, one fluoro-yellow spot.

**Five mechanics**
1. Live halftone: a WebGL shader re-screens every video frame. Navy plate at 45° (5.5 px cells) carries shadows and features; red plate at 15° (8 px cells) carries mid-tones.
2. Misregistration: the red plate sits 2–6 px off the navy everywhere: type, diagrams, rule, name strip, and inside the shader. The offset drifts slowly as a pure function of `t`.
3. Overprint: inks multiply where they cross, so navy on red prints a near-black third colour.
4. Print passes: titles, nodes and wires print in two pulls (a red wipe, then a navy wipe that springs into register). Pulses run under the nodes, along the wires.
5. Paper: a seeded grain, fibres and uneven-ink blotches multiplied over everything, the presenter included.

**Fonts:** Anton (display, node labels), Big Shoulders Stencil Display (role tab, play hint).
**Colours:** paper `#E9EBE7`, navy `#1D2A63`, red `#E8402E`, yellow `#FFDE3B` (the chosen specialist and pulses only).

**Presenter:** `speaker.webm` is loaded into memory and drawn through the halftone shader onto a canvas: paper-white figure, red and navy dots, a hard navy offset shadow. He stands in a flat red block that his head breaks out of, with slight parallax against it. The name strip aligns to the block's left edge, below his hands; nothing crosses his face. If a browser refuses to share the video's pixels (opening the file straight from disk can do this), he falls back to an SVG duotone of the live video.

**Clock:** every element is a pure function of `video.currentTime`. `?t=` seeks, waits for `seeked`, then draws. Click or Space plays from 0 with voice. Before first play, the page shows the finished poster at 9.6 s.
