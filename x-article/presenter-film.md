---
title: I rebuilt a keynote-style talk video in Rust, and it cost me less than a dollar a film
thumbnail_5x2: ../docs/img/final-contact-sheet.jpg
---

Over the last few months the talks that get shared the most on my timeline all look the same way, a presenter on a clean blue stage who keeps jumping between full frame, a tall window beside a slide, and a small corner square while the slides build quietly next to him, and I kept wondering how much of that look is the editing and how much of it is the production budget behind it. So I took one of those videos, studied it frame by frame, and tried to rebuild the whole thing myself with code, a stock presenter and an AI voice, to see how close I could get and what it would actually cost.

![The finished film, six frames](../docs/img/final-contact-sheet.jpg)

## Studying the look first

I pulled the first ten minutes of the talk with yt-dlp and measured everything in pixels, the size and corner radius of the tall window, where the corner square sits, the type sizes, the colours, and how long each slide element takes to fade in, which turned out to be about a fifth of a second with no movement at all. Three rules came out of that study and they shaped everything after it, the presenter jumps between placements with hard cuts, every placement is a crop of the same continuous take so his motion never jumps, and slides build in place rather than flying in.

## From HTML to Rust

My first version was HTML rendered to video with HyperFrames and it matched the reference closely, however every slow camera move stepped one pixel at a time because the browser snaps text to whole pixels, and once you see that you cannot stop seeing it. So I rebuilt the whole film as a Rust crate on FFrames, where every frame is a function that returns an SVG tree and Skia draws it at sub-pixel precision at 60 frames a second, and the stepping disappeared.

The part I am most happy with is that every animation is a pure function of time, so any frame can render on its own, and the camera in the code scene is a critically damped spring that gets integrated from zero on every call, which gives that Screen Studio feel where moves start gently and settle without overshooting.

```rust
pub fn fade(t: f32, at: f32, dur: f32) -> f32 { out3(ramp(t, at, at + dur)) }

pub fn split(t: f32) -> Svgr<'static> {
    let pats = (0..3).map(|i| pattern_card(i, fade(t, PAT_AT[i], 0.22))).collect::<Vec<_>>();
    // each card fades in on the exact word that names it
}
```

## Letting the voice set the clock

I voiced the script with ElevenLabs using their timestamps endpoint, which gives the time of every character, and then a small script turns those into word times and writes the whole film's clock into a Rust file, so scene lengths, the moment each slide builds, the cursor clicks and even where the presenter footage gets cut all come from the voice. Trust me when I say this was the change that made iterating painless, because rewriting one line of the script now retimes the entire film and the tests tell me straight away if something no longer fits.

## Making him say my words

The presenter is a green-screen stock clip, so he was saying something else entirely, and I used LatentSync on a Modal GPU to re-drive his mouth to the new voice. Its output runs at 25 frames a second and blowing that up to 60 smeared his hands, so I only take the mouth from it, find the repainted area by diffing against the original frame, move it with optical flow to follow his head, and blend it onto the real 60 fps footage so his hands stay real. It is not perfect yet, because his gestures still follow the words he was originally saying, and that is the next thing I want to fix with a model that regenerates the head and body too.

## Ten new layouts

Once the film was done I wanted layouts where the presenter is part of the slide instead of a box beside it, so I briefed Open Design with ten styles in parallel, all using the same keyed presenter and the same script, and eight came back working.

![Eight styles, five moments each](../docs/img/styles-overview.jpg)

## What it cost

Most importantly, the whole thing was cheap. The rendering ran on a Daytona sandbox and the lip-sync on Modal, and these are the numbers I measured.

<!-- table: Costs | What one **46-second film** costs -->
| Step | Service | Per film |
|---|---|---|
| Voice | ElevenLabs Starter | $0.10 to $0.30 |
| Lip-sync | Modal, L40S GPU | $0.30 to $0.40 |
| Render | Daytona, 4 vCPU box | about $0.15 |
| **Total** | | **$0.55 to $0.85** |

The entire build, including every test run and failed attempt, came to $0.43 on Modal, which my free credits covered, and at most $2.90 on Daytona across the three sandboxes I used. The slowest part was not rendering, which takes about two minutes, but downloading the finished file back from the sandbox, and moving the render somewhere with a faster pipe is the next thing on my list along with better lip-sync.
