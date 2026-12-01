"""Kandinsky S2V 1.0 on Modal: one portrait and one voice track in, a talking presenter take out.

    modal run film/avatar/kandinsky_app.py::warm                              # build the image, fetch weights once
    modal run film/avatar/kandinsky_app.py --image me.png --audio line.mp3   # a take, saved to film/avatar/out/

Kandinsky Lab's speech-to-video model (code and weights MIT) animates the whole figure, not only the head, at 25 fps
in 5-second chunks, at the reference frame's aspect ratio. `--config` picks the model: `s2v_pro_distill` (21B, 16
steps, about 42 s of H100 per second of video) is the default; `s2v_pro` is the undistilled teacher (about 190 s per
second), and the `_hd` variants render at 1280x768.

Cost controls: one H100 per call, a hard timeout, one container at a time, containers stop 60 s after the last call,
and the weights (about 65 GB for Pro plus Qwen2.5-Omni, CLIP and the HunyuanVideo VAE) live in a Hugging Face cache on
a Volume, so no run downloads them twice.
"""
import pathlib
import subprocess
import tempfile
import time

import modal

KANDINSKY_COMMIT = "6d319f0ca20d69bfaf750d98d8d600ee4d39e8ca"  # kandinskylab/kandinsky-s2v main, 2026-11-12 (MIT)
REPO = "/opt/kandinsky-s2v"
CONFIGS = f"{REPO}/src/kandinsky_s2v/configs"
CU130 = "https://download.pytorch.org/whl/cu130"

# The project pins Python 3.13, torch 2.13 on CUDA 13 and FlashAttention 3 from the PyTorch index (driver >= 580).
image = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("git", "ffmpeg", "libsndfile1")
    # extra_index_url, not index_url: flash-attn-3's own dependencies (einops) live on PyPI.
    .pip_install("torch==2.13.0", "torchvision", "flash-attn-3==3.0.0", extra_index_url=CU130)
    .run_commands(
        f"git clone https://github.com/kandinskylab/kandinsky-s2v.git {REPO}",
        f"cd {REPO} && git checkout {KANDINSKY_COMMIT}",
        # Every dependency at the version in the repo's uv.lock: pyproject's floors alone let pip pick
        # transformers 5.24, which renamed the Qwen2.5-Omni audio tower the embedder hooks into.
        "pip install uv==0.9.5",
        f"cd {REPO} && uv export --frozen --no-dev --no-emit-project --no-hashes -o /tmp/req.txt"
        f" && pip install -r /tmp/req.txt --extra-index-url {CU130} && pip install --no-deps -e {REPO}",
    )
    .env({"HF_HOME": "/vol/hf", "HF_XET_HIGH_PERFORMANCE": "1"})
)

app = modal.App("axel-avatar-kandinsky", image=image)
volume = modal.Volume.from_name("kandinsky-s2v-weights", create_if_missing=True)


@app.function(volumes={"/vol": volume}, cpu=4, memory=16384, timeout=7200)
def warm(configs: str = "s2v_pro_distill") -> dict:
    """Fetch every weight the named configs read into the Volume's Hugging Face cache (no GPU). Safe to re-run."""
    import yaml
    from kandinsky_s2v.pipeline.weights import resolve

    fetched = {}
    for name in configs.split(","):
        paths = yaml.safe_load(pathlib.Path(f"{CONFIGS}/{name}.yaml").read_text())["paths"]
        for key, ref in paths.items():
            t0 = time.time()
            local = pathlib.Path(resolve(ref))
            volume.commit()
            files = [local] if local.is_file() else [p for p in local.rglob("*") if p.is_file()]
            fetched[f"{name}:{key}"] = {"GB": round(sum(p.stat().st_size for p in files) / 1e9, 1),
                                        "seconds": round(time.time() - t0)}
            print(f"{name}:{key}", ref, fetched[f"{name}:{key}"], flush=True)
    return fetched


@app.function(volumes={"/vol": volume}, gpu="H100", timeout=3600, max_containers=1, scaledown_window=60)
def take(portrait: bytes, audio: bytes, config: str = "s2v_pro_distill", prompt: str = "", seed: int = 5) -> dict:
    """One portrait and one voice track -> a talking take (mp4 bytes) with the run's timings and log tail."""
    t0 = time.time()
    driver = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
                            capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        img, src, wav, out = f"{tmp}/portrait.png", f"{tmp}/voice.in", f"{tmp}/voice.wav", f"{tmp}/take.mp4"
        pathlib.Path(img).write_bytes(portrait)
        pathlib.Path(src).write_bytes(audio)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", "16000", wav], check=True)
        cmd = ["kandy-s2v", "generate", "--config", f"{CONFIGS}/{config}.yaml", "--audio", wav, "--image", img,
               "--out", out, "--seed", str(seed), "--no-progress"]
        if prompt:
            cmd += ["--prompt", prompt]
        r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)
        log = (r.stdout + "\n" + r.stderr)[-6000:]
        if r.returncode != 0 or not pathlib.Path(out).exists():
            raise RuntimeError(f"Kandinsky S2V failed (exit {r.returncode}) on {driver}:\n{log}")
        return {"video": pathlib.Path(out).read_bytes(), "seconds": round(time.time() - t0), "gpu": driver,
                "log": log}


@app.local_entrypoint()
def main(image: str, audio: str, config: str = "s2v_pro_distill", prompt: str = "", out: str = "", seed: int = 5):
    """modal run film/avatar/kandinsky_app.py --image me.png --audio line.mp3 [--config s2v_pro] [--prompt ...]"""
    t0 = time.time()
    r = take.remote(pathlib.Path(image).read_bytes(), pathlib.Path(audio).read_bytes(), config, prompt, seed)
    dest = pathlib.Path(out or pathlib.Path(__file__).parent / "out" / f"{pathlib.Path(image).stem}-{config}.mp4")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r["video"])
    print(r["log"][-1500:])
    print(f"{dest}: {len(r['video']) / 1e6:.1f} MB on {r['gpu']}; GPU call {r['seconds']} s, "
          f"round trip {time.time() - t0:.0f} s")
