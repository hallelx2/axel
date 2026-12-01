---
type: draft
format: x-article
status: draft
thumbnail_5x2: ../blog-assets/00-thumbnail-5x2.png
topic: "rebuilding a Google-style talk-to-camera explainer in Rust (FFrames + Skia), voice-driven clock, lip-sync on Modal, render on Daytona, measured cost per film"
repo: "~/dev/axel"
created_at: 2026-11-30
---

# I rebuilt a keynote-style talk video in Rust, and it cost me less than a dollar a film

![Cover](../blog-assets/00-thumbnail-5x2.png)

Over the last few months the talks that get shared the most on my timeline all look the same way, a presenter on a clean blue stage who keeps jumping between full frame, a tall window beside a slide, and a small corner square while the slides build quietly next to him, and I kept wondering how much of that look is the editing and how much of it is the production budget behind it. So I took one of those videos, studied it frame by frame, and tried to rebuild the whole thing myself with code, a stock presenter and an AI voice, to see how close I could get and what it would actually cost.

![The finished film, six frames](../docs/img/final-contact-sheet.jpg)

## Doing it with Claude Code

I did not sit down and write all of this by hand, I built it with Claude Code in one long session that started at about four in the morning and ran, with breaks, until just after midnight, and the way it worked was that I described what I wanted in plain sentences and Claude Code did the work on my laptop and on two clouds, Daytona for building and rendering and Modal for the GPU. My first message was just the link to the post and a request to download it, and when I saw it pulling the whole talk I asked for only the first ten minutes at 1080p with sound, which it did with yt-dlp's section download, so I got about 128 MB instead of the full thing.

## Studying the look first

Then I asked it to study the video, the way the presenter moves, the transitions, and how the slides sit beside him, and it pulled frames at every cut and measured everything in pixels, the size and corner radius of the tall window, where the corner square sits, the type sizes, the colours, and how long each slide element takes to fade in, which turned out to be about a fifth of a second with no movement at all. Three rules came out of that study and they shaped everything after it, the presenter jumps between placements with hard cuts, every placement is a crop of the same continuous take so his motion never jumps, and slides build in place rather than flying in.

## From HTML to Rust

The first version was HTML rendered to video with HyperFrames and it matched the reference closely, however every slow camera move stepped one pixel at a time because the browser snaps text to whole pixels, and once you see that you cannot stop seeing it. I remembered that my MBPrep repo already renders its films in Rust with FFrames, so I told Claude Code we could do the same thing here and run it on a Daytona sandbox, and it went and read how MBPrep does it, including the small script that starts a sandbox, uploads, runs and downloads, and then rewrote every scene as a Rust crate where each frame is a function that returns an SVG tree and Skia draws it at sub-pixel precision at 60 frames a second, and the stepping disappeared.

The part I am most happy with is that every animation is a pure function of time, so any frame can render on its own, and the camera in the code scene is a critically damped spring that gets integrated from zero on every call, which gives that Screen Studio feel where moves start gently and settle without overshooting.

```rust
pub fn fade(t: f32, at: f32, dur: f32) -> f32 { out3(ramp(t, at, at + dur)) }

pub fn split(t: f32) -> Svgr<'static> {
    let pats = (0..3).map(|i| pattern_card(i, fade(t, PAT_AT[i], 0.22))).collect::<Vec<_>>();
    // each card fades in on the exact word that names it
}
```

## Building and rendering on Daytona

The reason for Daytona was practical, my laptop was low on disk and compiling Skia on it was slow, so Claude Code wrote a small client for Daytona's REST toolbox API, with no SDK at all, that creates a 4 vCPU box with 8 GiB of memory, uploads the crate, builds it, runs the tests, renders the film and pulls it back. Long steps run detached on the box and get polled every fifteen seconds, so a dropped request on my side never kills a render, and with the prebuilt Skia a cold build takes about 80 seconds and a warm one under 20.

```python
def run_long(self, cmd, timeout=5400, every=15, label="job"):
    tag = uuid.uuid4().hex[:8]
    self.upload(f"set -e\n{cmd}\n".encode(), f"/tmp/{tag}.sh")
    # start it detached, then poll its .done file and the last line of its log
    self.run(f"sh -c 'nohup sh -c \"bash /tmp/{tag}.sh > /tmp/{tag}.log 2>&1; "
             f"echo \\$? > /tmp/{tag}.done\" > /dev/null 2>&1 &'", 60)
```

It did not go smoothly the first time, and honestly I enjoyed watching how it debugged. The first build reported a failure even though cargo had finished, and it traced that to cargo indenting the word Finished, so its check for a line starting with Finished never matched and set -e turned that into a failed build. On a fresh box the upload failed because the sandbox shell is zsh, which treats a pattern with no matching files as an error, so it moved that step under sh, and later it changed the flow so the source clip goes up once and the presenter footage is cut on the box itself, which means a change of voice now sends about 1 MB instead of 78 MB. My own Claude Code hooks kept it honest too, because twice it changed code and tried to end its turn, and the hook refused until it had actually built and tested what it touched.

## Letting the voice set the clock

The first voice came from edge-tts, and when I wanted something better I told Claude Code that MBPrep already had an ElevenLabs key it could use. It voiced the script with their timestamps endpoint, which gives the time of every character, and a small script turns those into word times and writes the whole film's clock into a Rust file, so scene lengths, the moment each slide builds, the cursor clicks and even where the presenter footage gets cut all come from the voice. Before rendering it transcribed every line with ElevenLabs' own speech-to-text to check the voice said the script word for word, and line seven came back as Vedic Kitchen instead of Verde Kitchen, so it retook that line until it was right. Trust me when I say the voice-driven clock was the change that made iterating painless, because rewriting one line of the script now retimes the entire film and the tests tell me straight away if something no longer fits.

## Making him say my words on Modal

The presenter is a green-screen stock clip, so he was saying something else entirely, and when I asked what could fix that, Claude Code laid out the options, models like LatentSync, MuseTalk and Wav2Lip that repaint the mouth on footage you already have, talking heads made from a single photo, and full video generation, and it estimated the lip-sync would use about $3 to $6 of my $30 of free Modal credits including setup and test runs. I installed the Modal CLI and signed in myself, and it wrote a Modal app that builds a Python 3.11 image with LatentSync pinned to one commit, keeps the model weights on a Modal Volume so they only download once, and gives each scene its own L40S GPU, with a hard timeout, at most four containers at a time, and each container stopping sixty seconds after its last job so nothing sits there billing me.

```python
@app.function(volumes={"/vol": volume}, gpu="L40S", timeout=1500,
              max_containers=4, scaledown_window=60)
def sync(name: str, video: bytes, audio: bytes, steps: int = 20,
         guidance: float = 1.5, seed: int = 1247) -> bytes:
    """One scene: the take and its voice in, the lip-synced take out at 25 fps."""
```

It sent every scene he appears in at once and each one took four to eleven minutes including start-up, and when the results came back the colours were slightly off, because LatentSync writes a different colour standard from the one it reads, so it measured the shift and corrected it. LatentSync's output also runs at 25 frames a second and blowing that up to 60 smeared his hands, so only the mouth gets taken from it, the repainted area is found by diffing against the original frame, moved with optical flow to follow his head, and blended onto the real 60 fps footage so his hands stay real. When I asked what all those runs had cost, it read the bill from Modal's CLI and the answer was $0.43, well under its own estimate, and my credits covered all of it. It is not perfect yet, because his gestures still follow the words he was originally saying, and that is the next thing I want to fix with a model that regenerates the head and body too.

## Ten new layouts

Once the film was done I wanted layouts where the presenter is part of the slide instead of a box beside it, so I briefed Open Design with ten styles in parallel, all using the same keyed presenter and the same script, and eight came back working.

![Eight styles, five moments each](../docs/img/styles-overview.jpg)

## What it cost

Most importantly, the whole thing was cheap, and these are the numbers I measured for one finished film.

<!-- table: Costs | What one **46-second film** costs -->
| Step | Service | Per film |
|---|---|---|
| Voice | ElevenLabs Starter | $0.10 to $0.30 |
| Lip-sync | Modal, L40S GPU | $0.30 to $0.40 |
| Render | Daytona, 4 vCPU box | about $0.15 |
| **Total** | | **$0.55 to $0.85** |

The entire build, including every test run and failed attempt, came to $0.43 on Modal, which my free credits covered, and at most $2.90 on Daytona across the three sandboxes I used. The slowest part was not rendering, which takes about two minutes, but downloading the finished file back from the sandbox, which Claude Code measured at 18 to 20 KB/s against about 370 KB/s for my connection in general, so a 17 MB film took around fifteen minutes to reach me, and moving the render somewhere with a faster pipe is the next thing on my list along with better lip-sync.

## It is now Axel, a skill and a repo

Once the first film worked I did not want it to stay a one-off, so I had Claude Code turn the whole thing into a framework I call Axel, for making explainers in this style either from an avatar, which is everything above, or from your own video. With your own video it transcribes the take, using Deepgram first and falling back to ElevenLabs or a local Whisper, finds each line of your script in it, and cuts the picture and the voice from the same moment, so there is nothing to lip-sync and a film costs about $0.15 to $0.20 instead of up to $0.85. It can also record your screen or drive a browser demo, put code, cards and screen recordings beside you, and time every build to the word you say, and the only file you edit is one script file that describes the scenes.

It also does not have to be this Google look. I started from one reference video, studied its patterns and rebuilt them, and Axel now has a study command that does the measurable half of that for any video you bring, finding every cut, pulling a frame from each shot and lining up what was said over it, so you can take your own reference and make something like it.

The whole thing is a Claude Code skill as well, which means I can now just ask Claude Code for an explainer and it knows the workflow, the commands and the mistakes I already paid for, and the code, the skill and a full write-up from A to Z with every cost I measured are on GitHub at github.com/hallelx2/axel.
