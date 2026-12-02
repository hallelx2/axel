#!/usr/bin/env python3
"""axel: make a talk-to-camera explainer where the presenter shares the frame with slides, code and screen recordings.

Three ways in:
  avatar     a stock or generated presenter, voiced line by line by ElevenLabs (script.toml mode = "eleven"),
             optionally lip-synced on Modal
  your take  your own camera footage: Axel transcribes it, finds each line, and cuts picture and voice from the same
             moment (mode = "footage"), so nothing needs lip-sync
  faceless   no presenter at all: b-roll scenes cut between licensed clips on spoken words, under a music bed, voiced
             by ElevenLabs or free by Edge (mode = "edge"); film/scripts/hook.toml is a worked example

  axel doctor                       what is installed, which keys are present (names only), what is missing
  axel study <reference.mp4>        shot list, contact sheet, pacing and words of a reference you want to match
  axel transcribe <take.mp4>        your take as numbered sentences with times (Deepgram, Scribe or local Whisper)
  axel init <take.mp4> [--force]    a script.toml for your own take: one scene per sentence, footage mode
  axel record <mode> <out> [...]    screen | region | window [seconds], or browser <url> [steps.json]
  axel clock [--cues-only]          voice or cut every line, then write the film clock (src/cues.rs)
  axel screens                      cut the screen plate from the screen scenes' recordings
  axel lipsync [scene...]           re-drive the presenter's mouth to the voice on Modal (avatar mode)
  axel take                         fetch the stock green-screen presenter (Mixkit 28287) into film/take/
  axel stock videos|music <tag> [n] licensed Mixkit clips or tracks for a tag, each clip's licence read from its page
  axel stock fetch [stock.toml]     download a manifest's clips and tracks, refusing any clip not under the Free licence
  axel box <step> [...]             the Daytona build box: up, sync, plate, build, test, frames, clip, render, down
  axel render                       sync, plate, screens, build, test and render on the box -> film/output/film.mp4
  axel gif <in.mp4> <out.gif> [w] [fps] [start] [len]

Everything runs from film/; script.toml there is the one file you edit (AXEL_SCRIPT=scripts/hook.toml picks another).
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
FILM = ROOT / "film"
TOOLS = FILM / "tools"
TAKE_URL = "https://assets.mixkit.co/videos/28287/28287-1080.mp4"


def run(*cmd, cwd=None):
    # Your working directory, so paths you type resolve where you typed them; each tool finds film/ itself.
    r = subprocess.run([str(c) for c in cmd], cwd=cwd)
    if r.returncode:
        sys.exit(r.returncode)


def py(script, *args):
    run(sys.executable, TOOLS / script, *args)


def doctor():
    sys.path.insert(0, str(TOOLS))
    from keys import find

    rows = []
    for name, why in [("ffmpeg", "every cut, plate and GIF"), ("ffprobe", "lengths"), ("uv", "local Whisper"), ("edge-tts", "free voice (mode = \"edge\")"),
                      ("node", "browser recordings"), ("google-chrome-stable", "browser recordings (real Chrome)"),
                      ("gpu-screen-recorder", "desktop recordings"), ("wf-recorder", "desktop recordings (fallback)"),
                      ("slurp", "region recordings"), ("modal", "lip-sync (avatar mode)"), ("cargo", "local builds")]:
        rows.append((("ok " if shutil.which(name) else "-- ") + name, why))
    for key, why in [("DEEPGRAM_API_KEY", "transcription (first choice)"), ("ELEVEN_LABS_API_KEY", "avatar voice, Scribe"),
                     ("DAYTONA_API_KEY", "build and render box")]:
        rows.append((("ok " if find(key) else "-- ") + key, why))
    take = FILM / "take/28287-1080.mp4"
    rows.append((("ok " if take.exists() else "-- ") + "film/take/28287-1080.mp4", "stock presenter (axel take)"))
    rows.append((("ok " if (TOOLS / "browser/node_modules").exists() else "-- ") + "tools/browser/node_modules",
                 "installed on the first browser recording"))
    w = max(len(a) for a, _ in rows)
    print("\n".join(f"{a:<{w}}  {b}" for a, b in rows))


def draft_scenes(sentences, shortest=3.0):
    """Sentences -> scenes: a sentence shorter than `shortest` seconds joins the next one."""
    scenes, cur = [], []
    for s in sentences:
        cur.append(s)
        if cur[-1]["end"] - cur[0]["start"] >= shortest:
            scenes.append(cur); cur = []
    if cur:
        if scenes:
            scenes[-1] += cur
        else:
            scenes.append(cur)
    return [" ".join(s["text"] for s in sc) for sc in scenes]


def draft_card(line):
    """A heading and points from the part of a line said as a list ("Here it is: a name, a model, and one tool."),
    with each point's cue: (its first word, which occurrence of that word in the line). None when nothing is a list."""
    import re
    bare = lambda w: re.sub(r"[^\w]", "", w).lower()
    # The sentence with the most clauses holds the list; clauses split on , ; : or a dash followed by a space.
    sents = [m.group(0) for m in re.finditer(r"[^.?!]+[.?!]?", line) if m.group(0).strip()]
    split = lambda x: [c for c in re.split(r"[,;:\u2014](?=\s)", x) if c.strip()]
    best = max(sents, key=lambda x: len(split(x)))
    parts = split(best)
    if len(parts) < 3:
        return None
    head = parts[0].strip().rstrip(".!?")
    base = line.index(best)
    off = base + len(parts[0])
    pts, cues = [], []
    for c in parts[1:6]:
        at = line.index(c, off)
        off = at + len(c)
        lead = re.match(r"\s*((?:and|or|then)\s+)?", c, flags=re.I).end()
        text = c[lead:].strip().rstrip(".!?")
        if not text:
            continue
        # The point's first word, and which occurrence of it in the whole line it is.
        before = line[: at + lead].split()
        first = bare(text.split()[0])
        nth = sum(1 for w in before if bare(w) == first) + 1
        pts.append(text[0].upper() + text[1:]); cues.append((first, nth))
    return (head, pts, cues) if len(pts) >= 2 else None


def init(take, force):
    """Write film/script.toml for your own take: scenes from what you said, ready to render, then yours to edit."""
    sys.path.insert(0, str(TOOLS))
    from transcribe import sentences, transcribe

    take = pathlib.Path(take).resolve()
    out = FILM / "script.toml"
    if out.exists() and not force:
        out = FILM / "script.draft.toml"
    lines_ = draft_scenes(sentences(transcribe(take)))
    rel = os.path.relpath(take, FILM)
    text = ['# Written by `axel init` from your take. Edit the lines to match what you said, choose each scene\'s kind',
            '# (full, card, screen), then run `axel clock`. Lines said as lists became cards whose points land on the',
            '# words that start them.', "", "[voice]", 'mode = "footage"', 'eleven_voice = "yH7WW3zeKrRMuKt6sg5a"',
            'eleven_model = "eleven_v3"', "", "[footage]", f'path = "{rel}"',
            '# "none": the take as filmed. "green": key a green screen onto media/cyc.png.', 'key = "none"',
            'key_colour = "0x66DD09"', "length = 0.0", ""]
    cue_rows = []
    for i, line in enumerate(lines_, 1):
        name = f"S{i:02d}"
        card = draft_card(line) if 1 < i < len(lines_) else None
        text += ["[[scene]]", f'name = "{name}"', f'kind = "{"card" if card else "full"}"', f"line = {json.dumps(line)}",
                 "lead = 0.25", "tail = 0.45", "shortest = 0.0"]
        if card:
            head, pts, cues = card
            names = [f"{name}_P{k + 1}" for k in range(len(pts))]
            text += [f"heading = {json.dumps(head)}", f"points = {json.dumps(pts)}", f"reveal = {json.dumps(names)}"]
            cue_rows += [["[[cue]]", f'name = "{n}"', f'scene = "{name}"', f"word = {json.dumps(w)}", f"nth = {k}", ""]
                         for n, (w, k) in zip(names, cues)]
        text.append("")
    for r in cue_rows:
        text += r
    out.write_text("\n".join(text))
    kinds = sum(1 for l in text if l == 'kind = "card"')
    print(f"{out.relative_to(ROOT)}: {len(lines_)} scenes ({kinds} cards) from {take.name}. Edit it, then: axel clock",
          file=sys.stderr)


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__.strip()); return
    cmd, rest = a[0], a[1:]
    if cmd == "doctor":
        doctor()
    elif cmd == "study":
        py("study.py", *rest)
    elif cmd == "transcribe":
        py("transcribe.py", *rest)
    elif cmd == "init":
        if not rest:
            sys.exit("axel init <take.mp4> [--force]")
        init(rest[0], "--force" in rest)
    elif cmd == "record":
        run("bash", TOOLS / "record.sh", *rest)
    elif cmd == "clock":
        py("voice.py", *rest)
    elif cmd == "screens":
        run("bash", TOOLS / "screen_plate.sh", *rest)
    elif cmd == "lipsync":
        run(sys.executable, FILM / "lipsync/run.py", *rest)
    elif cmd == "take":
        dest = FILM / "take/28287-1080.mp4"
        dest.parent.mkdir(parents=True, exist_ok=True)
        run("curl", "-fL", "--progress-bar", "-o", dest, TAKE_URL)
        print(dest)
    elif cmd == "stock":
        py("stock.py", *rest)
    elif cmd == "box":
        py("daytona.py", *rest)
    elif cmd == "render":
        run("bash", TOOLS / "screen_plate.sh")
        for step in (["sync"], ["plate"], ["build"], ["test"], ["render"]):
            py("daytona.py", *step)
    elif cmd == "gif":
        run("bash", TOOLS / "gif.sh", *rest)
    else:
        sys.exit(f"axel: unknown command {cmd!r}; axel --help")


if __name__ == "__main__":
    main()
