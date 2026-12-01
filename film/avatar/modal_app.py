"""LongCat-Video-Avatar 1.6 on Modal: one portrait and one voice track in, a talking presenter take out.

    modal run film/avatar/modal_app.py::warm                                # build the image, fetch weights once
    modal run film/avatar/modal_app.py --image me.png --audio line.mp3     # a take, saved to film/avatar/out/

The take is what Axel's avatar mode needs as its presenter plate: the person from the photo, speaking the voice track,
moving their head and shoulders to it. Meituan's model (MIT) is 13.6B parameters; 1.6 is the 1.5 architecture plus two
LoRAs and runs in 8 distilled steps. Output is 480p at 25 fps: the first segment is 93 frames (3.72 s) and every
continuation segment adds 80 (3.2 s), so `--segments` sets the length (3 segments = 10.1 s).

Cost controls: one H100 per call, a hard timeout, one container at a time, containers stop 60 s after the last call,
and the weights (about 65 GB) live on a Volume so no run downloads them twice.
"""
import json
import math
import pathlib
import subprocess
import tempfile
import time

import modal

LONGCAT_COMMIT = "58eb336edc5c8c63389838727e40b8c18434e54e"  # meituan-longcat/LongCat-Video main, 2026-12-01 (MIT)
REPO = "/opt/LongCat-Video"
WEIGHTS = "/vol/weights"
AVATAR = f"{WEIGHTS}/LongCat-Video-Avatar-1.6"  # the script reads tokenizer, text encoder and VAE from ../LongCat-Video
FLASH_ATTN = ("https://github.com/Dao-AILab/flash-attention/releases/download/v2.7.4.post1/"
              "flash_attn-2.7.4.post1+cu12torch2.6cxx11abiFALSE-cp310-cp310-linux_x86_64.whl")

# Only the files inference reads: no INT8 copy, no fp32 or Flax Whisper, no demo videos (about 65 of 136 GB).
FILES = {
    "meituan-longcat/LongCat-Video-Avatar-1.6": (AVATAR, [
        "config.json", "model_index.json", "scheduler/*", "base_model/*", "loraA/*", "loraB/*", "vocal_separator/*",
        "whisper-large-v3/*.json", "whisper-large-v3/*.txt", "whisper-large-v3/model.safetensors"]),
    "meituan-longcat/LongCat-Video": (f"{WEIGHTS}/LongCat-Video", [
        "config.json", "model_index.json", "scheduler/*", "tokenizer/*", "text_encoder/*", "vae/*"]),
}

image = (
    modal.Image.debian_slim(python_version="3.10")
    .apt_install("git", "ffmpeg", "libsndfile1", "libgl1", "libglib2.0-0")
    .pip_install("torch==2.6.0", "torchvision==0.21.0", "torchaudio==2.6.0",
                 index_url="https://download.pytorch.org/whl/cu124")
    .pip_install(FLASH_ATTN, "hf_transfer==0.1.9", "huggingface_hub==0.34.4")
    .run_commands(
        f"git clone https://github.com/meituan-longcat/LongCat-Video.git {REPO}",
        f"cd {REPO} && git checkout {LONGCAT_COMMIT}",
        # flash-attn is installed from the prebuilt wheel above; the two pip names below are apt or internal packages.
        # requirements.txt has no final newline, so a plain cat would glue its last line to the next file's first.
        f"cd {REPO} && {{ cat requirements.txt; echo; cat requirements_avatar.txt; }} | grep -v -E '^(flash-attn|flash_attn|libsndfile1|"
        f"tritonserverclient)' > /tmp/req.txt && pip install -r /tmp/req.txt",
    )
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)

app = modal.App("axel-avatar", image=image)
volume = modal.Volume.from_name("longcat-avatar-weights", create_if_missing=True)


@app.function(volumes={"/vol": volume}, cpu=4, memory=16384, timeout=7200)
def warm() -> dict:
    """Fetch the weights into the Volume (no GPU). Safe to re-run: files already there are skipped."""
    from huggingface_hub import snapshot_download

    sizes = {}
    for repo, (dest, patterns) in FILES.items():
        t0 = time.time()
        snapshot_download(repo, local_dir=dest, allow_patterns=patterns)
        volume.commit()
        size = sum(p.stat().st_size for p in pathlib.Path(dest).rglob("*") if p.is_file())
        sizes[repo] = {"GB": round(size / 1e9, 1), "seconds": round(time.time() - t0)}
        print(repo, sizes[repo], flush=True)
    return sizes


@app.function(volumes={"/vol": volume}, gpu="H100", timeout=3600, max_containers=1, scaledown_window=60)
def take(portrait: bytes, audio: bytes, prompt: str, segments: int = 3, resolution: str = "480p",
         audio_cfg: float = 4.0) -> dict:
    """One portrait and one voice track -> a talking take (mp4 bytes) with the run's timings and log tail."""
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        img, wav, out = f"{tmp}/portrait.png", f"{tmp}/voice.wav", f"{tmp}/out"
        pathlib.Path(img).write_bytes(portrait)
        src = f"{tmp}/voice.in"
        pathlib.Path(src).write_bytes(audio)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", "16000", wav], check=True)
        spec = f"{tmp}/input.json"
        pathlib.Path(spec).write_text(json.dumps({"prompt": prompt, "cond_image": img,
                                                  "cond_audio": {"person1": wav}}))
        cmd = ["torchrun", "--nproc_per_node=1", "run_demo_avatar_single_audio_to_video.py",
               "--context_parallel_size=1", f"--checkpoint_dir={AVATAR}", "--stage_1=ai2v",
               f"--input_json={spec}", f"--output_dir={out}", f"--resolution={resolution}",
               f"--num_segments={segments}", "--ref_img_index=10", "--mask_frame_range=0",
               f"--audio_guidance_scale={audio_cfg}",
               "--use_distill", "--lora_path", "loraB/lora.safetensors", "--model_type", "avatar-v1.6",
               "--mix_steps=4", "--mix_alpha=1.0"]
        r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)
        log = (r.stdout + "\n" + r.stderr)[-6000:]
        videos = sorted(pathlib.Path(out).glob("*.mp4"), key=lambda p: p.stat().st_mtime) if r.returncode == 0 else []
        if not videos:
            raise RuntimeError(f"LongCat failed (exit {r.returncode}):\n{log}")
        # With several segments the script writes the cumulative take last.
        final = videos[-1]
        return {"video": final.read_bytes(), "name": final.name, "seconds": round(time.time() - t0), "log": log}


@app.local_entrypoint()
def main(image: str, audio: str, prompt: str = "", segments: int = 0, out: str = "", resolution: str = "480p"):
    """modal run film/avatar/modal_app.py --image me.png --audio line.mp3 [--segments N] [--prompt ...]"""
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", audio],
                           capture_output=True, text=True, check=True)
    length = float(probe.stdout)
    # 3.72 s for the first segment, 3.2 s for each one after: enough segments to cover the voice.
    segments = segments or max(1, 1 + math.ceil(max(0.0, length - 3.72) / 3.2))
    prompt = prompt or ("A person is speaking directly to the camera with natural facial expressions, clear lip "
                        "movements and subtle head and shoulder motion, soft even studio lighting, plain background.")
    print(f"voice {length:.2f} s -> {segments} segments ({3.72 + 3.2 * (segments - 1):.2f} s of video)")
    t0 = time.time()
    r = take.remote(pathlib.Path(image).read_bytes(), pathlib.Path(audio).read_bytes(), prompt, segments, resolution)
    dest = pathlib.Path(out or pathlib.Path(__file__).parent / "out" / (pathlib.Path(image).stem + "-take.mp4"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r["video"])
    print(r["log"][-1500:])
    print(f"{dest}: {len(r['video']) / 1e6:.1f} MB; GPU call {r['seconds']} s, round trip {time.time() - t0:.0f} s")
