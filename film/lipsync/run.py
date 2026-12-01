"""Lip-sync the presenter to the voice, scene by scene, on Modal (lipsync/modal_app.py).

    python3 lipsync/run.py                 # every scene the presenter is on screen in
    python3 lipsync/run.py Open Close      # just these

For each scene: cut its stretch of the green-screen take (tools/segments.txt, the same cut the plate uses) at 25 fps,
lay its voice line at the scene's lead with silence round it (src/cues.rs clock, from tools/voice.py), send both to
LatentSync, and keep lipsync/out/<scene>.25.mp4. tools/plate.sh then uses those in place of the raw take.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "lipsync"))
import voice  # noqa: E402  (scene names and leads)

TAKE = pathlib.Path(os.environ.get("PLATE_SOURCE") or ROOT / __import__("tomllib").loads((ROOT / os.environ.get("AXEL_SCRIPT", "script.toml")).read_text())["footage"]["path"])
OUT = ROOT / "lipsync/out"
OFF_SCREEN = {"Code"}  # the presenter is not shown


def segments():
    rows = [l.split() for l in (ROOT / "tools/segments.txt").read_text().splitlines() if l and not l.startswith("#")]
    return [(name, float(r[0]), float(r[1]), float(r[2]), lead) for (name, lead, *_), r in zip(voice.SCENES, rows)]


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def inputs(i, name, a, b, src, lead, tmp):
    dur = round(b - a, 3)
    v, w = f"{tmp}/{name}.mp4", f"{tmp}/{name}.wav"
    # The take at 25 fps (LatentSync's rate; its audio features are 25 per second), visually lossless.
    ff("-ss", f"{src}", "-i", str(TAKE), "-t", f"{dur}", "-vf", "fps=25", "-an",
       "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", v)
    # The voice line at its lead, silence to the end of the scene, 16 kHz mono (what Whisper reads).
    ff("-i", str(ROOT / f"runtime-media/vo{i + 1:02d}.mp3"), "-af",
       f"adelay={int(lead * 1000)},apad=whole_dur={dur}", "-t", f"{dur}", "-ar", "16000", "-ac", "1", w)
    return pathlib.Path(v).read_bytes(), pathlib.Path(w).read_bytes()


def main():
    import modal_app

    want = set(sys.argv[1:])
    todo = [(i, s) for i, s in enumerate(segments()) if s[0] not in OFF_SCREEN and (not want or s[0] in want)]
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        jobs = []
        for i, (name, a, b, src, lead) in todo:
            v, w = inputs(i, name, a, b, src, lead, tmp)
            jobs.append((name, v, w))
            print(f"{name}: {b - a:.1f} s from {src:.1f} s of the take ({len(v) / 1e6:.1f} MB video)", file=sys.stderr)
        t0 = time.time()
        with modal_app.app.run():
            for (name, _, _), result in zip(jobs, modal_app.sync.starmap(jobs, order_outputs=True)):
                (OUT / f"{name}.25.mp4").write_bytes(result)
                print(f"{name}: synced ({len(result) / 1e6:.1f} MB) at {time.time() - t0:.0f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
