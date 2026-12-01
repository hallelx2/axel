"""Local transcription with faster-whisper: word timestamps, no account, no network after the model download.

    uv run --with faster-whisper==1.1.1 --with requests python tools/whisper_words.py audio.mp3 [model]

Prints [[word, start, end], ...] as JSON on stdout. tools/transcribe.py runs this when Scribe is unavailable
(no key, no credit) or when AXEL_STT=whisper. The model (default small.en, about 480 MB) is cached by Hugging Face.
"""
import json
import subprocess
import sys

import numpy as np

from faster_whisper import WhisperModel

audio = sys.argv[1]
name = sys.argv[2] if len(sys.argv) > 2 else "small.en"
model = WhisperModel(name, device="cpu", compute_type="int8")
# Decode with ffmpeg here (16 kHz mono float), so faster-whisper never needs PyAV's decoder.
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", audio, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                     capture_output=True, check=True).stdout
samples = np.frombuffer(pcm, dtype=np.float32)
segments, _ = model.transcribe(samples, word_timestamps=True, vad_filter=False, beam_size=5)
words = [[w.word.strip(), round(w.start, 3), round(w.end, 3)] for s in segments for w in s.words if w.word.strip()]
print(json.dumps(words))
