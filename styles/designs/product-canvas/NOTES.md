# Product canvas with presenter bubble

A live workflow editor: the talk is built node by node on a dotted canvas while the presenter rides along as a video-call bubble.

**Five mechanics**
1. **Cursor-built graph:** a cursor clicks each node into existence (ripple, spring scale, brief selection ring), and edges draw in behind it.
2. **Flowing edges and pulses:** bezier edges carry marching dashes. A pulse (the only linear motion) runs each chain, and each node checks off as it passes.
3. **Docking title:** "Three ways to wire agents" lands large, then docks into the canvas heading as Sequential starts.
4. **Roaming presenter bubble:** it springs beside whatever is building, shrinks while a pattern is built and grows on "specialist". It floats on its own parallax layer.
5. **Product chrome tracks the talk:** the tab indicator follows the pattern being spoken, a progress line runs under the toolbar, and node and edge counters tick up. The router probes its candidates, then commits in green with a "Selected" pill. The losing candidates dim.

**Type:** Space Grotesk 500/600 for display and labels (a geometric grotesk with tool-UI character, not Inter). Geist Mono for small all-caps captions, with 0.08–0.12em tracking.
**Colour:** cool canvas #F3F5F8 with dots #C3CAD6, ink #0E1726 / #586174, white cards with #E1E5EC borders. Accent #3050F5 means "built / running"; pick #0B8F6E means "chosen".

**Presenter:** the keyed `speaker.webm` is cropped to a 640px square centred on his head (575, 300) inside a circle with a white ring, a soft gradient backdrop, a layered drop shadow and a slowly rotating accent arc that reads as "live". His name chip, **Halleluyah / Agents Engineering**, docks to the bubble's lower edge like a collaborator tag. He never sits under nodes, and the cursor never crosses his face.

**Clock:** every value is a pure function of `t = video.currentTime`, using closed-form springs and no CSS animations or timers. `?t=` seeks, waits for `seeked`, then draws.
