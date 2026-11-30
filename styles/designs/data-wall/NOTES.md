# Data Wall

A keynote stage: the diagrams play on a giant LED wall that runs off the frame, and the presenter stands in front of it, lit by it.

**Five mechanics**
1. **LED wall at architectural scale.** The wall bleeds past every edge of the frame. Its cabinet seams and pixel grid sit over the content, so blocks read as emitted light.
2. **Data as light.** Nodes are glowing blocks. Edges draw on, then carry streams of particles in the direction the data flows, and a bright pulse rides each pattern on its keyword.
3. **One grid, one direction.** All three patterns start from Input at the same height and flow down shared rows. When the next pattern starts, the previous one dims.
4. **Spill light.** The wall colour rims the presenter's edges (worked out from the video's own alpha), haloes his silhouette and pools on the floor. When the router chooses, the light shifts toward lime.
5. **Stage depth.** A glossy perspective floor reflects the wall. The camera dollies slowly and pans toward the panel being explained, and the presenter moves less than the wall (parallax).

**Type:** Space Grotesk for the title, pattern names and name strip; JetBrains Mono for node labels, the kicker and the role. Stage graphics are usually set in a technical grotesk; Space Grotesk has more character than Inter.

**Colour:** void `#020408`, wall `#03070D`, cyan `rgb(59,227,255)` for structure, lime `rgb(184,255,58)` only for the chosen route, text `#EEF9FF`.

**Presenter:** the real `<video>`, waist-up on the right third, in front of the wall and nothing over his face. A canvas overlay blended with screen mode draws a rim light from the video's alpha edges in the wall's current colour, and a CSS drop-shadow adds the spill halo. Everything runs off `t = video.currentTime`; `?t=` seeks, waits for the `seeked` event, then draws.
