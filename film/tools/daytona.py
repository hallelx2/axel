"""Build and render this FFrames film on a Daytona sandbox (Skia on the CPU, no GPU needed).

    python3 tools/daytona.py up                 # make a sandbox, install Rust, clang, ffmpeg; remembers its id
    python3 tools/daytona.py sync               # upload the crate (src, media, voice lines, Cargo.*); never the plate
    python3 tools/daytona.py plate              # cut the speaker plate on the box from the take (uploaded once)
    python3 tools/daytona.py plate --from f.mp4 # or upload a plate already cut (tools/plate.sh) as it is
    python3 tools/daytona.py build              # cargo build --release (first build fetches prebuilt Skia + FFmpeg)
    python3 tools/daytona.py test               # cargo test --release: the clock, plates, cameras and screen keys
    python3 tools/daytona.py frames 2,9,25      # stills at those seconds -> output/frames/
    python3 tools/daytona.py render             # full render -> FFV1 master -> output/film.mp4
    python3 tools/daytona.py down               # delete the sandbox

The sandbox id lives in .sandbox; `all` runs sync, build and render in one go. Long steps run detached and are
polled, so a dropped proxy request never hangs a render (the lesson from MBPrep's stems_daytona.py, 14 Nov).
Key: DAYTONA_API_KEY, found by tools/keys.py (environment or a gitignored .env); it is never printed.
"""
import io
import json
import os
import pathlib
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "https://app.daytona.io/api"
STATE = ROOT / ".sandbox"
REMOTE = "/home/daytona/film"


def key():
    sys.path.insert(0, str(ROOT / "tools"))
    from keys import need
    return need("DAYTONA_API_KEY")


KEY = key()


def call(method, url, body=None, data=None, headers=None, timeout=120, raw=False):
    h = {"Authorization": f"Bearer {KEY}"}
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    req = urllib.request.Request(url if url.startswith("http") else API + url, data=data, method=method, headers=h)
    # Retry network blips. A GET is always safe to repeat; a POST only when it never reached the server (DNS, TLS
    # handshake, refused connection), so a command is never started twice.
    for attempt in range(8):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code in (502, 503, 504) and method == "GET" and attempt < 7:
                time.sleep(5 * (attempt + 1))
                continue
            raise SystemExit(f"{method} {url.split('?')[0]} -> {e.code}: {e.read()[:400].decode(errors='replace')}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            msg = str(e).lower()
            unsent = any(k in msg for k in ("name resolution", "handshake", "refused", "unreachable", "no route"))
            if attempt == 7 or not (method == "GET" or unsent):
                raise
            print(f"  [net] {e}; retrying in {5 * (attempt + 1)}s", file=sys.stderr, flush=True)
            time.sleep(5 * (attempt + 1))
    if raw:
        return out
    return json.loads(out) if out.strip() else {}


class Box:
    def __init__(self, sid=None, snapshot="daytona-large"):
        if sid is None:
            made = call("POST", "/sandbox", {"snapshot": snapshot, "autoStopInterval": 60, "autoDeleteInterval": 240,
                                             "labels": {"purpose": "axel-render"}})
            sid = made["id"]
        self.id = sid
        for _ in range(180):
            s = call("GET", f"/sandbox/{self.id}")
            if s.get("state") == "started":
                break
            if s.get("state") == "stopped":
                call("POST", f"/sandbox/{self.id}/start")
            if s.get("state") in ("error", "build_failed", "destroyed"):
                raise SystemExit(f"sandbox {s.get('state')}: {s.get('errorReason')}")
            time.sleep(2)
        self.toolbox = (s.get("toolboxProxyUrl") or f"{API}/toolbox").rstrip("/") + f"/{self.id}"
        self.info = f"{s.get('cpu')} cpu, {s.get('memory')} GiB, {s.get('disk')} GiB disk"

    def tb(self, path):
        return self.toolbox + ("/toolbox" if self.toolbox.startswith(API + "/toolbox") else "") + path

    def run(self, cmd, timeout=600):
        r = call("POST", self.tb("/process/execute"), {"command": cmd, "timeout": timeout}, timeout=timeout + 60)
        if r.get("exitCode", 0) != 0:
            raise SystemExit(f"exit {r.get('exitCode')}: {cmd}\n{r.get('result', '')[-3000:]}")
        return r.get("result", "")

    def run_long(self, cmd, timeout=5400, every=15, label="job"):
        tag = uuid.uuid4().hex[:8]
        self.upload(f"set -e\n{cmd}\n".encode(), f"/tmp/{tag}.sh")
        self.run(f"sh -c 'nohup sh -c \"bash /tmp/{tag}.sh > /tmp/{tag}.log 2>&1; echo \\$? > /tmp/{tag}.done\" > /dev/null 2>&1 &'", 60)
        t0, end, last = time.time(), time.time() + timeout, ""
        while time.time() < end:
            time.sleep(every)
            done = self.run(f"cat /tmp/{tag}.done 2>/dev/null || true", 60).strip()
            tail = self.run(f"tail -n 1 /tmp/{tag}.log 2>/dev/null | tr '\\r' '\\n' | tail -n 1 | cut -c1-160", 60).strip()
            if tail and tail != last:
                print(f"  [{label} {time.time() - t0:4.0f}s] {tail}", file=sys.stderr, flush=True)
                last = tail
            if done:
                log = self.run(f"tail -c 4000 /tmp/{tag}.log", 60)
                if done != "0":
                    raise SystemExit(f"{label} failed (exit {done}):\n{log}")
                print(f"  [{label}] done in {time.time() - t0:.0f}s", file=sys.stderr)
                return log
        raise SystemExit(f"{label} timed out after {timeout}s")

    def upload(self, local, remote):
        b = uuid.uuid4().hex
        payload = local if isinstance(local, bytes) else pathlib.Path(local).read_bytes()
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"f\"\r\n"
                "Content-Type: application/octet-stream\r\n\r\n").encode() + payload + f"\r\n--{b}--\r\n".encode()
        call("POST", self.tb("/files/upload?path=" + urllib.parse.quote(remote)), data=body,
             headers={"Content-Type": f"multipart/form-data; boundary={b}"}, timeout=1800)

    def download(self, remote, local):
        req = urllib.request.Request(self.tb("/files/download?path=" + urllib.parse.quote(remote)),
                                     headers={"Authorization": f"Bearer {KEY}"})
        pathlib.Path(local).parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(req, timeout=180) as r, open(local, "wb") as f:
            while chunk := r.read(1 << 16):
                f.write(chunk)

    def delete(self):
        call("DELETE", f"/sandbox/{self.id}")


def box(create=False):
    if STATE.exists():
        return Box(STATE.read_text().strip())
    if not create:
        sys.exit("no sandbox: run `up` first")
    b = Box()
    STATE.write_text(b.id)
    return b


SETUP = r"""
export DEBIAN_FRONTEND=noninteractive
SUDO=""; [ "$(id -u)" != 0 ] && SUDO="sudo"
$SUDO apt-get update -qq
$SUDO apt-get install -y -qq build-essential clang libclang-dev pkg-config libfontconfig1-dev libfreetype-dev \
  ffmpeg python3 curl git ca-certificates xz-utils > /dev/null
if ! command -v cargo > /dev/null && [ ! -x "$HOME/.cargo/bin/cargo" ]; then
  curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable > /dev/null
fi
. "$HOME/.cargo/env"
rustc --version; ffmpeg -version | head -1; nproc; free -g | head -2
"""


CODE = ("Cargo.toml", "Cargo.lock", "src", "media", "tools/encode.sh", "tools/plate.sh", "tools/segments.txt", "tools/words.json",
        "tools/screens.txt", "tools/screen_plate.sh", "tools/brolls.txt", "tools/broll_plate.sh", "script.toml")
# The voice lines, music beds and b-roll clips: only re-sent when they change. The speaker and b-roll plates are cut on
# the box (plate step), so only their sources travel.
HEAVY = ("runtime-media", "lipsync/out")
# The take the plate is cut from: PLATE_SOURCE, else script.toml's [footage] path. "none" for a faceless film.
_FOOTAGE = __import__("tomllib").loads((ROOT / os.environ.get("AXEL_SCRIPT", "script.toml")).read_text()).get("footage", {})
SOURCE = pathlib.Path(os.environ.get("PLATE_SOURCE") or ROOT / _FOOTAGE.get("path", "none"))


def faceless():
    """No scene shows the presenter: tools/voice.py writes `# take: none` into the segments."""
    return "# take: none" in (ROOT / "tools/segments.txt").read_text()


# Made on the box from what goes up, so never shipped and never part of the fingerprint: exact paths, so a source clip
# that happens to be called broll.mp4 inside runtime-media/broll/ still travels.
CUT_ON_BOX = ("runtime-media/plate.mp4", "runtime-media/broll.mp4")


def shipped(rel):
    """Whether a path (relative to the film) goes to the box: not a plate cut there, not LatentSync's raw 25 fps
    clips (only the merged .60 are used), not a staging directory tools/voice.py left behind."""
    parts = pathlib.PurePosixPath(rel).parts
    return rel not in CUT_ON_BOX and not rel.endswith(".25.mp4") and not any(x.startswith(".") for x in parts)


def media_stamp():
    """A fingerprint of runtime-media by content, so sync knows when the voice, a clip or a track changed (a clip
    replaced by another of the same size and second keeps no stale copy on the box)."""
    import hashlib
    h = hashlib.sha256()
    for p in sorted([*(ROOT / "runtime-media").rglob("*"), *(ROOT / "lipsync/out").glob("*.60.mp4")]):
        rel = p.relative_to(ROOT).as_posix()
        if p.is_file() and shipped(rel):
            h.update(rel.encode() + b"\0")
            with p.open("rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
    return h.hexdigest()


def tarball(names):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name in names:
            p = ROOT / name
            if p.exists():
                t.add(p, arcname=name, filter=lambda ti: ti if shipped(ti.name) else None)
    return buf.getvalue()


CARGO = f'. "$HOME/.cargo/env" && cd {REMOTE} && '


def broll_plate(b):
    """The b-roll plate, cut on the box from the clips that went up with the voice lines (with no broll scene it removes
    a stale one). Runs after either speaker plate (cut here, or uploaded with --from)."""
    print(b.run_long(f"cd {REMOTE} && bash tools/broll_plate.sh runtime-media/broll.mp4", 3600, label="broll")[-900:])


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "up":
        b = box(create=True)
        print(f"sandbox {b.id} ({b.info})", file=sys.stderr)
        print(b.run_long(SETUP, 1800, label="setup"))
        return
    if cmd == "down":
        b = box()
        b.delete()
        STATE.unlink()
        print(f"deleted {b.id}", file=sys.stderr)
        return
    b = box()
    steps = ["sync", "build", "render"] if cmd == "all" else [cmd]
    for step in steps:
        if step == "sync":
            # fframes::include_media_dir! refuses anything in media/ that is not media; say so before a build does.
            stray = [x.name for x in (ROOT / "media").iterdir() if x.suffix.lower() not in
                     (".ttf", ".otf", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".mp3", ".wav", ".mp4")]
            if stray:
                sys.exit(f"media/ holds files the film cannot embed: {', '.join(stray)} (move them out)")
            stamp = media_stamp()
            remote = b.run(f"sh -c 'cat {REMOTE}/.media-stamp 2>/dev/null || true'").strip()
            heavy = "--full" in args or remote != stamp
            names = CODE + (HEAVY if heavy else ())
            data = tarball(names)
            b.upload(data, "/tmp/film.tgz")
            wipe = "src media" + (" runtime-media/vo*.mp3 runtime-media/music-*.mp3 runtime-media/broll lipsync/out" if heavy else "")
            # Under sh: the box's login shell is zsh, which fails a glob that matches nothing (a fresh box).
            b.run("sh -c '" + f"mkdir -p {REMOTE} && cd {REMOTE} && rm -rf {wipe} && tar xzf /tmp/film.tgz"
                  + (f" && echo {stamp} > .media-stamp" if heavy else "") + "'")
            print(f"synced {len(data) / 1e6:.1f} MB ({'code + media' if heavy else 'code only; media unchanged'})", file=sys.stderr)
        elif step == "plate" and "--from" in args:
            src = pathlib.Path(args[args.index("--from") + 1])
            b.run(f"mkdir -p {REMOTE}/runtime-media")
            b.upload(src.read_bytes(), f"{REMOTE}/runtime-media/plate.mp4")
            print(f"uploaded the plate {src.name} ({src.stat().st_size / 1e6:.1f} MB)", file=sys.stderr)
            broll_plate(b)
        elif step == "test":
            print(b.run_long(CARGO + "rc=0; cargo test --release > /tmp/test.log 2>&1 || rc=$?; grep -E -A12 '^test |test result|panicked|^error' /tmp/test.log | head -150 || true; exit $rc",
                             3600, label="test")[-4000:])
        elif step == "plate":
            if faceless():
                b.run(f"sh -c 'rm -f {REMOTE}/runtime-media/plate.mp4'")
                print("faceless film: no speaker plate", file=sys.stderr)
            else:
                # The green-screen take goes up once; the plate is cut from it here, so it never crosses the network.
                have = b.run("sh -c 'stat -c %s /home/daytona/take.mp4 2>/dev/null || echo 0'").strip()
                if have != str(SOURCE.stat().st_size):
                    b.upload(SOURCE.read_bytes(), "/home/daytona/take.mp4")
                    print(f"uploaded the take ({SOURCE.stat().st_size / 1e6:.1f} MB)", file=sys.stderr)
                print(b.run_long(f"cd {REMOTE} && mkdir -p runtime-media && bash tools/plate.sh /home/daytona/take.mp4 runtime-media/plate.mp4"
                                 " && ffprobe -v error -count_frames -select_streams v -show_entries stream=nb_read_frames,r_frame_rate"
                                 " -of csv=p=0 runtime-media/plate.mp4", 3600, label="plate")[-600:])
            broll_plate(b)
        elif step == "build":
            b.run_long(CARGO + "rc=0; cargo build --release > /tmp/build.log 2>&1 || rc=$?; grep -E '^\\s*(error|warning: unused|-->|Compiling axel|Finished)|error\\[' /tmp/build.log || true; exit $rc",
                       3600, label="build")
        elif step == "frames":
            specs = ",".join(s if s[-1].isalpha() else s + "s" for s in args[0].split(","))
            out = ROOT / "output/frames"
            out.mkdir(parents=True, exist_ok=True)
            log = b.run_long(CARGO + f"rm -rf /tmp/frames && ./target/release/axel-film --renderer skia-cpu frame {specs} -o /tmp/frames"
                             " && cd /tmp/frames && tar czf /tmp/frames.tgz *.png", 900, every=5, label="frames")
            print(log[-1500:], file=sys.stderr)
            b.download("/tmp/frames.tgz", out / "frames.tgz")
            with tarfile.open(out / "frames.tgz") as t:
                t.extractall(out, filter="data")
            (out / "frames.tgz").unlink()
            print("\n".join(str(p) for p in sorted(out.glob("*.png"))))
        elif step == "clip":
            rng = args[0]
            b.run_long(CARGO + f"./target/release/axel-film --renderer skia-cpu render {rng} -o /tmp/clip.mkv"
                       " && ffmpeg -v error -y -i /tmp/clip.mkv -c:v libx264 -crf 14 -preset medium -pix_fmt yuv420p"
                       " -colorspace bt709 -color_primaries bt709 -color_trc bt709 -c:a aac -b:a 192k /tmp/clip.mp4",
                       1800, every=10, label="clip")
            b.download("/tmp/clip.mp4", ROOT / "output/clip.mp4")
            print(ROOT / "output/clip.mp4")
        elif step == "render":
            b.run_long(CARGO + "./target/release/axel-film --renderer skia-cpu render && bash tools/encode.sh",
                       5400, every=20, label="render")
            b.download(f"{REMOTE}/output/film.mp4", ROOT / "output/film.mp4")
            print(ROOT / "output/film.mp4")
        elif step == "sh":
            print(b.run(CARGO + " ".join(args), 900))
        else:
            sys.exit(f"unknown step {step}")


if __name__ == "__main__":
    main()
