"""Put LatentSync's mouth on the real 60 fps take, keeping everything else as filmed.

    uv run --with opencv-python-headless --with numpy python lipsync/merge.py [scene ...]

LatentSync works at 25 fps, and interpolating its whole frame back to 60 smears the hands. So the output is the
original take at 60 fps, and only the region LatentSync changed (the lower face) comes from its frame:

  1. for output frame t, take synced frame k = floor(t * 25), and the original frame at k / 25 it was made from;
  2. the mask is where those two differ (LatentSync's repainted mouth), cleaned to one soft blob;
  3. optical flow on the face, from the original at t back to the original at k / 25, moves the patch and its mask
     with the head, so the mouth stays on the face between LatentSync's frames;
  4. blend: original * (1 - mask) + moved patch * mask.

LatentSync writes BT.601-matrixed video from BT.709 input; colormatrix=bt709:bt601 undoes it (measured: error 51 -> 8
on background, shirt and hair against the take). Writes lipsync/out/<scene>.60.mp4, exactly the scene's frames.
"""
import pathlib
import subprocess
import sys

import cv2
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lipsync"))
from run import OFF_SCREEN, OUT, TAKE, segments  # noqa: E402

W, H = 1920, 1080
FACE = (560, 0, 1360, 760)  # x0, y0, x1, y1: where the head can be in this take (the search window for the mouth)
THRESH = 10  # grey levels: below this a difference is codec noise, not a repainted mouth


def reader(args):
    p = subprocess.Popen(["ffmpeg", "-v", "error", *args, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         stdout=subprocess.PIPE)
    n = W * H * 3
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    p.wait()


def mouth_mask(synced, orig):
    """Soft 0..1 mask of the region LatentSync repainted, within the face window."""
    x0, y0, x1, y1 = FACE
    d = cv2.absdiff(synced[y0:y1, x0:x1], orig[y0:y1, x0:x1]).max(axis=2)
    m = (cv2.GaussianBlur(d, (0, 0), 2) > THRESH).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    full = np.zeros((H, W), np.float32)
    if n <= 1:
        return full
    big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    blob = (lab == big).astype(np.uint8)
    # Fill the blob's hull so the whole mouth area moves as one piece, grow it a little, feather the edge.
    cnts, _ = cv2.findContours(blob, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = np.zeros_like(blob)
    cv2.fillPoly(hull, [cv2.convexHull(np.vstack(cnts))], 1)
    hull = cv2.dilate(hull, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    soft = cv2.GaussianBlur(hull.astype(np.float32), (0, 0), 7)
    full[y0:y1, x0:x1] = np.clip(soft, 0, 1)
    return full


def follow(patch, mask, orig_then, orig_now):
    """Move patch and mask from where the face was (orig_then) to where it is now (orig_now)."""
    x0, y0, x1, y1 = FACE
    a = cv2.cvtColor(orig_now[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    b = cv2.cvtColor(orig_then[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 4, 25, 4, 7, 1.5, 0)
    gx, gy = np.meshgrid(np.arange(x1 - x0, dtype=np.float32), np.arange(y1 - y0, dtype=np.float32))
    mx, my = gx + flow[..., 0], gy + flow[..., 1]
    p = patch.copy(); m = mask.copy()
    p[y0:y1, x0:x1] = cv2.remap(patch[y0:y1, x0:x1], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    m[y0:y1, x0:x1] = cv2.remap(mask[y0:y1, x0:x1], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    return p, m


def merge(name, a, b, src):
    dur = round(b - a, 3)
    frames = round(b * 60) - round(a * 60)
    synced_path = OUT / f"{name}.25.mp4"
    out_path = OUT / f"{name}.60.mp4"
    orig = reader(["-ss", f"{src}", "-i", str(TAKE), "-t", f"{dur + 0.2}", "-vf", "fps=60", "-an"])
    synced = reader(["-i", str(synced_path), "-vf", "colormatrix=bt709:bt601", "-an"])
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                            "-r", "60", "-i", "-", "-frames:v", str(frames), "-c:v", "libx264", "-preset", "medium",
                            "-crf", "14", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
                            "-color_trc", "bt709", str(out_path)], stdin=subprocess.PIPE)
    history = {}  # original frames by 60 fps index, kept while a synced frame may still refer to them
    k, cur, cur_mask, cur_src, coverage = -1, None, None, None, []
    for j in range(frames):
        now = next(orig)
        history[j] = now
        want = int(j / 60 * 25 + 1e-6)
        while k < want:
            nxt = next(synced, None)
            if nxt is None:
                break
            k += 1
            src_j = round(k / 25 * 60)  # the original frame LatentSync started from
            cur, cur_src = nxt, history.get(src_j, now)
            cur_mask = mouth_mask(cur, cur_src)
            coverage.append(float(cur_mask.sum()))
        for old in [i for i in history if i < round(k / 25 * 60) - 1]:
            del history[old]
        if cur is None:
            enc.stdin.write(now.tobytes()); continue
        patch, mask = follow(cur, cur_mask, cur_src, now)
        m = mask[..., None]
        enc.stdin.write((now * (1 - m) + patch * m).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait()
    empty = sum(1 for c in coverage if c == 0)
    print(f"{name}: {frames} frames at 60 fps from {k + 1} synced; mask found on {len(coverage) - empty}/{len(coverage)}",
          file=sys.stderr)


def main():
    want = set(sys.argv[1:])
    for name, a, b, src, _ in segments():
        if name in OFF_SCREEN or (want and name not in want):
            continue
        if (OUT / f"{name}.25.mp4").exists():
            merge(name, a, b, src)
        else:
            print(f"{name}: no lipsync/out/{name}.25.mp4 yet; skipped", file=sys.stderr)


if __name__ == "__main__":
    main()
