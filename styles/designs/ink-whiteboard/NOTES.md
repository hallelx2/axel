# Ink on glass

He stands in a dim studio behind a pane of glass, and the diagrams draw themselves on it in glowing fluorescent marker.

**Five defining mechanics**
1. **Pressure ribbons.** Each stroke is a variable-width ribbon rebuilt every frame up to the drawn length. It is heavier where the pen lands and lifts, and it moves at hand speed: easing in and out, never linear.
2. **Seeded wobble.** Every box, oval and arrow carries a fixed hand tremor and overshoots its own start. The tremor is identical on every frame, so nothing jitters.
3. **Hot fresh ink.** A white-hot core cools over about half a second after each stroke lands. A two-radius bloom gives the glow, and a faint offset copy suggests the back face of the glass.
4. **Glass you can feel.** It has a lit pane edge, a diagonal reflection band, a soft softbox reflection, five fingerprints and a palm smear, plus dust and hairline scratches.
5. **Three-plane parallax.** The room, the presenter and the glass drift at different rates while the camera pushes in. Earlier patterns settle to half ink as the next one is written. The router's choice is re-inked in coral and circled, and the other routes step back.

**Fonts:** Permanent Marker for the title, pattern names and name. Caveat 700 for the labels and the role line.
**Inks:** mint `#5cffd0`, with core `#eafff8`, for structure. Coral `#ff4d84` for signal: the pulses, the underline and the router's choice. Studio near-black `#020506` with a teal backlight `#17383b`.

**Presenter:** He is the live `<video>` with his keyed alpha, sitting behind the glass on the right third. He gets a slight cool grade and a faint mint rim from the ink light. Mint and coral light spill from the ink into the room. The ink and glass texture sit in front of him, but nothing ever crosses his face.
**Clock:** everything is a pure function of `video.currentTime`. `?t=` opens muted, waits for the seek, draws, and sets `window.__frameReady`.
