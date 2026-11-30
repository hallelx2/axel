# Swiss editorial

**Five defining mechanics**
1. A strict 12-column grid (72 px margins, 126 px columns, 24 px gutters) whose faint guides stay on the paper. Every edge snaps to it.
2. Huge two-line title. Line 2 is indented to column 3 and runs behind the presenter's head, so "agents" tucks under his cheek.
3. Giant roll-over numerals (01 → 02 → 03) sit beside a ruled index. The index rule fills with the signal colour as each pattern is spoken.
4. Engineering-plate diagrams: 1.5 px rules that draw on, solid dots, mono caps labels, registration crosses and a dimension line. The pulses use the one signal colour.
5. A single signal colour, used sparingly: the "agents" title word, the field behind the presenter, pulses, and the chosen specialist.

**Type:** Archivo (variable grotesk, condensed width axis, 800 weight for display, tight negative tracking); JetBrains Mono 500 in tracked caps for labels.
It's a grotesk because the style demands one, and Archivo's width axis gives the narrow, heavy Swiss poster cut that Inter or Helvetica can't.

**Colour:** paper #F1F1EE · ink #121212 · secondary ink #4A4A48 · vermilion #E5391A.

**Presenter integration:** the keyed video sits at 115 % scale in columns 8–12, standing on a vermilion field that rises from the floor.
He is cropped hard at the column-8 edge, which is also the field's left edge, and the field's top edge continues the diagram's index rule at y 480.
The title is layered behind him, and a soft drop shadow lifts him off the paper.
He and the title drift a few pixels in opposite directions over time, which gives parallax.

**Clock:** every element is a pure function of `video.currentTime`, drawn in one requestAnimationFrame loop.
`?t=` opens muted, seeks, waits for `seeked`, then draws that exact frame.
