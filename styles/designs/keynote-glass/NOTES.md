# Keynote glass

A dark keynote stage. Light carries the look, not colour. The patterns float as frosted glass panes beside the presenter.

**Five defining mechanics**
1. **One cool key light.** A volumetric beam from the upper left, a backlight halo behind the head, and a thin ice-blue rim on his right edge, as if the glass panes light him.
2. **Frosted panes in real 3D.** A CSS perspective sits near his eye line. Each pane is turned −12° toward him and has a backdrop blur that refracts the slats and light behind it, a specular top and side edge, and a light sweep on arrival.
3. **Parallax from one clock.** A slow camera truck and a 2% push-in move the layers at different speeds: back wall ×0.25, slide ×0.55, presenter ×1.0. Each pane also drifts slowly on its own phase.
4. **Glossy floor.** A lit horizon line with his reflection on a blurred floor, and light pools under him and under the panes.
5. **Choreography tied to the words.** Edges draw on with a glowing tip, nodes settle on a spring, and pulses run through the chains and light each model they pass. The router scans, slows down, and lands on the chosen Specialist at "specialist".

**Type:** Fraunces Light for display (the title, with *wire* in italic, plus pane names and the presenter's name), and Space Grotesk for labels and small caps.

**Colours:** stage #05070A, ice #9CC7FF / #D6E7FF for light only, text #F0F5FC and #C4D2E6. Everything else is white at low alpha.

**Presenter:** he is the keyed `<video>` itself, at 940 px with his body cut at the floor line. A CSS filter applies a cool grade and the rim. `-webkit-box-reflect` draws his floor reflection, a gradient fades his lower body into the floor, and the frosted floor blurs the reflection. Nothing covers his face, and he moves on the nearest parallax layer.

**Clock:** every value is a pure function of `video.currentTime`, computed in one `requestAnimationFrame` loop. `?t=` mutes and seeks the video, then draws after `seeked` and the fonts have loaded.
