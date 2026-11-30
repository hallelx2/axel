# Bento grid — "Three ways to wire agents"

**Five mechanics**
1. One exact grid: 48px margins, 16px gutters, 28px corners. Presenter (tall, left), title, a dark counter tile, and three pattern tiles all share it.
2. Pattern tiles wait as dashed, outlined-number slots, then flip over (spring rotateY, slight lift) on their word to reveal a big number, a label and a live SVG diagram.
3. The active tile lifts: deeper layered shadow, brighter top highlight, its number turns vermilion. Earlier tiles settle back and their diagrams soften to 80%.
4. Accent pulses travel the edges, and the nodes they reach light up. On "specialist" the Hierarchical tile grows across the lower band, the other two collapse to slim tiles with vertical labels and dim, and the Router's red route lights Specialist B.
5. Counters roll in step: the dark tile counts 00 to 03, with three progress bars, and a giant numeral behind the presenter rolls with it.

**Type**: Bricolage Grotesque (title, numbers, labels), Geist (node labels), Geist Mono (kickers and captions, uppercase with 0.1em tracking).
**Colour**: ground #E2E6EB; tiles in mist blue #D8E2EC, sage #D9E4DB, cool lilac-grey #E0DFE9, paper #F3F5F8 and ink #171A20; ink #14171C; one accent, vermilion #F0482A, used only for what is live.

**Presenter**: the keyed `<video>` sits inside the tall tile at 1.05×, cropped to head and chest. Behind him are a drifting dot field and a soft shade. A slow 4.5% push-in moves against the dot field's drift for parallax, and the giant numeral sits behind him. His face is never covered. The nameplate is a small tile nested in his tile's bottom edge.

**Clock**: everything is a pure function of `video.currentTime` in one rAF loop. `?t=` mutes, seeks, waits for `seeked`, then draws.
