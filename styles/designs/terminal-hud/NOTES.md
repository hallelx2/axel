# Engineer's HUD

A restrained sci-fi instrument panel: the presenter is the tracked target and the three wiring patterns are schematics on the same bench.

**Five mechanics**
1. **Measurement grid and frame:** an 8 px / 64 px grid, edge rulers with tick marks and Y coordinates, and corner brackets on the stage.
2. **Target lock:** amber brackets spring from wide in to lock on his head and shoulders, then drift smoothly with him. They are tied by a leader line to a live readout: timecode, frame counter, and a voice meter and sparkline built from the real `voice.m4a` envelope.
3. **Schematic build-up:** each panel goes from STANDBY to BUILDING to LIVE to COMPLETE. Nodes come in on damped springs and the traces draw on with 45° bends. A marker slides to the active pattern, and finished patterns dim to 50%.
4. **Data packets:**
   - A pulse loops the sequential chain.
   - Three packets fan out in parallel, and the Aggregator flares with a merge ring when they land.
   - The router scans S·A, S·B and S·C, then at 8.47 s draws the chosen route with a packet on its front edge. Lock brackets snap onto S·C and the other two dim.
5. **One clock:** every value is a pure function of `t = video.currentTime` in one rAF loop. `?t=` seeks, waits for `seeked` and for the frame to paint, then draws.

**Type:** Chakra Petch 500/600 for the title, node labels and the name; JetBrains Mono with tabular numerals for every readout, and 0.12–0.14 em tracking on all caps.

**Colours:** slate `#0C1216`, panels `#121B21`, hairlines `#3A4C58`, traces `#6E8796`, text `#E4EBEF`, muted `#8C9CA7`. The one accent is amber `#FFB23F`.

**Presenter:** the keyed `<video>`, 960 px, set in the left five columns. Treatment: a slight contrast lift, saturation lowered to 0.9, and a soft drop shadow. A cool light pool and a slowly rotating reticle ring sit behind him for depth. Over the scene he slowly pushes in by 3% around his head, and the brackets follow that scale. Nothing ever crosses his face.

**Lower third:** Halleluyah / AGENTS ENGINEERING, in a bracketed plate with an amber spine. It wipes in at 0.45 s.
