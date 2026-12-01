"""Study a reference video: where it cuts, what each shot looks like, and what is said over it.

    python3 tools/study.py reference.mp4 [--out study/<name>] [--threshold 0.30] [--no-transcript]

Axel started from one reference (a Google talk-to-camera explainer). Studying it meant answering four questions before
drawing anything: how long is each shot, where does the presenter sit in each, what is on screen beside them, and
which spoken word does each build land on. This tool answers the measurable part for any reference you bring:

  <out>/cuts.json         every shot: start, end, length, the frame file, and the words said during it
  <out>/shots/NNN.jpg     one frame from inside each shot (a third of the way in, clear of the cut)
  <out>/contact.jpg       all of them on one sheet, labelled with shot number and start time
  <out>/rhythm.txt        shot lengths as a list and a histogram: the pacing you are copying

Cuts come from ffmpeg's scene score (select='gt(scene,T)'); a lower threshold finds softer cuts. The transcript
comes from tools/transcribe.py (Deepgram, then Scribe, then local Whisper) and is cached, so re-running is free.
Read the sheet next to cuts.json and write down, per shot: placement (full / tall PiP / corner / off), what the
slide shows, and the word each build lands on. That table becomes script.toml.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    s = j["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return float(j["format"]["duration"]), int(s["width"]), int(s["height"]), float(num) / float(den)


def cuts(path, threshold):
    """Times (s) where ffmpeg's scene-change score passes `threshold`."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an", "-vf",
                        f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True)
    return sorted({round(float(m), 3) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out")
    ap.add_argument("--threshold", type=float, default=0.30)
    ap.add_argument("--min-shot", type=float, default=0.4, help="merge cuts closer than this (s)")
    ap.add_argument("--no-transcript", action="store_true")
    a = ap.parse_args()

    video = pathlib.Path(a.video).resolve()
    out = pathlib.Path(a.out or ROOT.parent / "study" / video.stem).resolve()
    (out / "shots").mkdir(parents=True, exist_ok=True)
    length, w, h, fps = probe(video)
    print(f"{video.name}: {length:.2f} s, {w}x{h}, {fps:.2f} fps", file=sys.stderr)

    times = [0.0]
    for t in cuts(video, a.threshold):
        if t - times[-1] >= a.min_shot and length - t >= a.min_shot:
            times.append(t)
    bounds = list(zip(times, times[1:] + [length]))

    words = []
    if not a.no_transcript:
        from transcribe import transcribe
        words = transcribe(video)

    shots = []
    for i, (s, e) in enumerate(bounds, 1):
        frame = out / "shots" / f"{i:03d}.jpg"
        at = s + (e - s) / 3
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", "scale=640:-2", "-q:v", "3", str(frame)], check=True)
        said = " ".join(wd[0] for wd in words if s <= wd[1] < e)
        shots.append({"shot": i, "start": round(s, 3), "end": round(e, 3), "length": round(e - s, 3),
                      "frame": f"shots/{i:03d}.jpg", "said": said})

    (out / "cuts.json").write_text(json.dumps({"video": str(video), "length": round(length, 3), "size": [w, h],
                                               "fps": round(fps, 3), "threshold": a.threshold, "shots": shots,
                                               "words": words}, indent=1))

    # The contact sheet: every shot frame, labelled, five across.
    cols = 5
    rows = (len(shots) + cols - 1) // cols
    inputs, labels = [], []
    for k, sh in enumerate(shots):
        inputs += ["-i", str(out / sh["frame"])]
        labels.append(f"[{k}:v]scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2,"
                      f"drawtext=text='{sh['shot']}  {sh['start']:.1f}s  ({sh['length']:.1f}s)':x=12:y=12:fontsize=26:"
                      f"fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=8[t{k}]")
    blanks = rows * cols - len(shots)
    for k in range(blanks):
        labels.append(f"color=c=black:s=640x360:d=1[b{k}]")
    tiles = "".join(f"[t{k}]" for k in range(len(shots))) + "".join(f"[b{k}]" for k in range(blanks))
    graph = ";".join(labels) + f";{tiles}xstack=inputs={rows * cols}:layout=" + "|".join(
        f"{(k % cols) * 640}_{(k // cols) * 360}" for k in range(rows * cols)) + ":fill=black[s]"
    if len(shots) == 1:
        graph = labels[0].replace("[t0]", "[s]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[s]",
                    "-frames:v", "1", "-q:v", "3", str(out / "contact.jpg")], check=True)

    lens = [sh["length"] for sh in shots]
    hist = {}
    for x in lens:
        hist[int(x)] = hist.get(int(x), 0) + 1
    lines = [f"{len(shots)} shots over {length:.1f} s; mean {sum(lens) / len(lens):.2f} s, "
             f"shortest {min(lens):.2f} s, longest {max(lens):.2f} s", ""]
    lines += [f"{sh['shot']:3d}  {sh['start']:7.2f}  {sh['length']:6.2f} s  {sh['said'][:90]}" for sh in shots]
    lines += ["", "length (whole seconds) -> shots"]
    lines += [f"{k:3d}-{k + 1:<3d} {'#' * v} {v}" for k, v in sorted(hist.items())]
    (out / "rhythm.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:1]), file=sys.stderr)
    print(out)


if __name__ == "__main__":
    main()
