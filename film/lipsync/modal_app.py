"""LatentSync 1.6 on Modal: re-drive the presenter's mouth to the ElevenLabs voice, one scene at a time.

    modal run lipsync/modal_app.py::warm                       # build the image, fetch weights into the volume once
    python3 lipsync/run.py [scene ...]                         # sync scenes (see run.py), results in lipsync/out/

Cost controls: one L40S per call, a hard timeout per call, at most 4 containers at once, containers stop 60 s after
the last call, and the weights live on a Volume so no run downloads them twice.
"""
import pathlib
import subprocess
import tempfile

import modal

LATENTSYNC_COMMIT = "a229c3948406bc2cf6eaf4873e662e70c6a04746"  # bytedance/LatentSync main, 2025-06-20 (Apache-2.0)
WEIGHTS = "ByteDance/LatentSync-1.6"
REPO = "/opt/LatentSync"
CACHE = "/vol/latentsync"  # the Volume: checkpoints and every model cache (HF, torch hub, insightface)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "ffmpeg", "libgl1", "libglib2.0-0")
    .run_commands(
        f"git clone https://github.com/bytedance/LatentSync.git {REPO}",
        f"cd {REPO} && git checkout {LATENTSYNC_COMMIT}",
        f"pip install -r {REPO}/requirements.txt",
    )
)

app = modal.App("google-stage-lipsync", image=image)
volume = modal.Volume.from_name("latentsync-weights", create_if_missing=True)


def _caches():
    """Point every model cache at the Volume (set here, not in the image: a Volume must mount on an empty path)."""
    import os

    for var, sub in (("HOME", "home"), ("HF_HOME", "hf"), ("TORCH_HOME", "torch")):
        os.environ[var] = f"{CACHE}/{sub}"
        pathlib.Path(os.environ[var]).mkdir(parents=True, exist_ok=True)


def _fetch_weights():
    from huggingface_hub import hf_hub_download

    _caches()

    ckpt = pathlib.Path(CACHE) / "checkpoints"
    for f in ("whisper/tiny.pt", "latentsync_unet.pt"):
        if not (ckpt / f).exists():
            hf_hub_download(WEIGHTS, f, local_dir=str(ckpt))
    # The repo reads checkpoints/ relative to itself.
    link = pathlib.Path(REPO) / "checkpoints"
    if not link.exists():
        link.symlink_to(ckpt)


@app.function(volumes={"/vol": volume}, timeout=1200, cpu=2)
def warm():
    """Fetch the weights into the volume (no GPU)."""
    _fetch_weights()
    volume.commit()
    return sorted(str(p.relative_to(CACHE)) for p in (pathlib.Path(CACHE) / "checkpoints").rglob("*") if p.is_file())


@app.function(volumes={"/vol": volume}, gpu="L40S", timeout=1500, max_containers=4, scaledown_window=60)
def sync(name: str, video: bytes, audio: bytes, steps: int = 20, guidance: float = 1.5, seed: int = 1247) -> bytes:
    """One scene: the source take (any fps) and its voice (wav, same length) -> the lip-synced take at 25 fps."""
    _fetch_weights()
    with tempfile.TemporaryDirectory() as tmp:
        v, a, out = f"{tmp}/{name}.mp4", f"{tmp}/{name}.wav", f"{tmp}/{name}_synced.mp4"
        pathlib.Path(v).write_bytes(video)
        pathlib.Path(a).write_bytes(audio)
        cmd = ["python", "-m", "scripts.inference",
               "--unet_config_path", "configs/unet/stage2_512.yaml",
               "--inference_ckpt_path", "checkpoints/latentsync_unet.pt",
               "--inference_steps", str(steps), "--guidance_scale", str(guidance), "--seed", str(seed),
               "--enable_deepcache", "--temp_dir", f"{tmp}/work",
               "--video_path", v, "--audio_path", a, "--video_out_path", out]
        r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)
        if r.returncode != 0 or not pathlib.Path(out).exists():
            raise RuntimeError(f"LatentSync failed on {name}:\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}")
        volume.commit()  # keep anything the run cached (face detector weights)
        return pathlib.Path(out).read_bytes()
