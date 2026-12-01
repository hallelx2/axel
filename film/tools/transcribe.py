"""Transcribe a take with ElevenLabs Scribe, and find where each script line was said in it.

    python3 tools/transcribe.py take.mp4            # print the transcript as numbered sentences with times
    python3 tools/transcribe.py take.mp4 --json     # the same, as JSON (for an agent writing LINES)

This is the own-footage side of Axel: when the presenter is you, your take already holds the voice, so the film's
clock comes from what you said and when (tools/voice.py --from-footage), not from a synthetic voice.

Three engines, each giving every word with its start and end:
  deepgram  Deepgram nova-3 (fast, accurate word times, punctuated). Key: DEEPGRAM_API_KEY.
  scribe    ElevenLabs Scribe. Key: ELEVEN_LABS_API_KEY.
  whisper   faster-whisper on this machine (tools/whisper_words.py through uv). Free and offline.
AXEL_STT=deepgram|scribe|whisper picks one; unset, they are tried in that order and the next takes over when one has
no key or refuses (401/402/403, as an account with an unpaid invoice does). Keys come from tools/keys.py. Results are cached in
tools/transcripts/<sha1 of the file>.json, so re-running the clock never transcribes the same take twice.
"""
import difflib
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / "tools/transcripts"
STT_MODEL = "scribe_v1"
WHISPER_MODEL = os.environ.get("AXEL_WHISPER_MODEL", "small.en")


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _multipart(fields, file_field, file_name, file_bytes, mime):
    boundary = uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out += [f"--{boundary}", f'Content-Disposition: form-data; name="{k}"', "", str(v)]
    head = "\r\n".join(out + [f"--{boundary}", f'Content-Disposition: form-data; name="{file_field}"; filename="{file_name}"',
                              f"Content-Type: {mime}", "", ""]).encode()
    return head + file_bytes + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def _audio(path, out):
    # Audio only, 16 kHz mono: a fraction of the upload, and all either engine uses.
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000",
                    "-c:a", "libmp3lame", "-b:a", "64k", str(out)], check=True)


class EngineUnavailable(Exception):  # an engine with no key, or one that refuses this account
    pass


DEEPGRAM_MODEL = os.environ.get("AXEL_DEEPGRAM_MODEL", "nova-3")


def _deepgram(audio):
    from keys import find

    key = find("DEEPGRAM_API_KEY")
    if not key:
        raise EngineUnavailable("DEEPGRAM_API_KEY is not set")
    url = (f"https://api.deepgram.com/v1/listen?model={DEEPGRAM_MODEL}&smart_format=true&punctuate=true"
           "&language=en&filler_words=false")
    body = audio.read_bytes()
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, data=body, headers={"Authorization": f"Token {key}",
                                                                   "Content-Type": "audio/mpeg"})
            r = json.load(urllib.request.urlopen(req, timeout=600))
            break
        except urllib.error.HTTPError as e:
            msg = e.read()[:300].decode(errors="replace")
            if e.code in (401, 402, 403):
                raise EngineUnavailable(f"Deepgram {e.code}: {msg}")
            if e.code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(5 * (attempt + 1)); continue
            sys.exit(f"Deepgram {e.code}: {msg}")
        except (urllib.error.URLError, TimeoutError):
            if attempt == 4:
                raise
            time.sleep(5 * (attempt + 1))
    alt = r["results"]["channels"][0]["alternatives"][0]
    words = [[w.get("punctuated_word", w["word"]), round(w["start"], 3), round(w["end"], 3)] for w in alt.get("words", [])]
    return words, alt.get("transcript", "")


def _scribe(audio):
    from keys import find

    key = find("ELEVEN_LABS_API_KEY")
    if not key:
        raise EngineUnavailable("ELEVEN_LABS_API_KEY is not set")
    body, ctype = _multipart({"model_id": STT_MODEL, "timestamps_granularity": "word", "tag_audio_events": "false"},
                             "file", "audio.mp3", audio.read_bytes(), "audio/mpeg")
    for attempt in range(5):
        try:
            req = urllib.request.Request("https://api.elevenlabs.io/v1/speech-to-text", data=body,
                                         headers={"xi-api-key": key, "Content-Type": ctype})
            r = json.load(urllib.request.urlopen(req, timeout=600))
            break
        except urllib.error.HTTPError as e:
            msg = e.read()[:300].decode(errors="replace")
            if e.code in (401, 402, 403):
                raise EngineUnavailable(f"Scribe {e.code}: {msg}")
            if e.code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(5 * (attempt + 1)); continue
            sys.exit(f"Scribe {e.code}: {msg}")
        except (urllib.error.URLError, TimeoutError):
            if attempt == 4:
                raise
            time.sleep(5 * (attempt + 1))
    words = [[w["text"], round(w["start"], 3), round(w["end"], 3)] for w in r.get("words", []) if w.get("type") == "word"]
    return words, r.get("text", "")


def _whisper(audio):
    cmd = ["uv", "run", "--quiet", "--no-project", "--with", "faster-whisper==1.1.1", "--with", "requests", "python",
           str(ROOT / "tools/whisper_words.py"), str(audio), WHISPER_MODEL]
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit(f"whisper failed: {out.stderr[-800:]}")
    words = json.loads(out.stdout.strip().splitlines()[-1])
    return words, " ".join(w[0] for w in words)


def transcribe(path, engine=None):
    """[[word, start, end], ...] in seconds from the start of the file. Punctuation stays on the word."""
    path = pathlib.Path(path)
    engine = engine or os.environ.get("AXEL_STT", "auto")
    CACHE.mkdir(parents=True, exist_ok=True)
    digest = sha1(path)
    order = [engine] if engine != "auto" else ["deepgram", "scribe", "whisper"]
    for name in order:
        cached = CACHE / f"{digest}.{name}.json"
        if cached.exists():
            return json.loads(cached.read_text())["words"]
    engines = {"deepgram": (_deepgram, DEEPGRAM_MODEL), "scribe": (_scribe, STT_MODEL), "whisper": (_whisper, WHISPER_MODEL)}
    with tempfile.TemporaryDirectory() as tmp:
        audio = pathlib.Path(tmp) / "audio.mp3"
        _audio(path, audio)
        words = None
        for name in order:
            fn, model = engines[name]
            try:
                words, text = fn(audio); used = name
                break
            except EngineUnavailable as e:
                if len(order) == 1:
                    sys.exit(str(e))
                print(f"{e}; trying the next engine.", file=sys.stderr)
    if not words:
        sys.exit(f"no speech found in {path}")
    (CACHE / f"{digest}.{used}.json").write_text(
        json.dumps({"file": path.name, "engine": used, "model": engines[used][1], "text": text, "words": words}, indent=1))
    return words


def bare(w):
    return re.sub(r"[^\w]", "", w).lower()


def sentences(words):
    """Group words into sentences on . ? ! so a script can be written from what was said."""
    out, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.?!]$", w[0]):
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return [{"text": " ".join(w[0] for w in s), "start": s[0][1], "end": s[-1][2]} for s in out]


def align(lines, words):
    """Where each script line was said: per line (start, end, [[token, start, length], ...]) in take seconds.

    The script's tokens are matched to the transcript's in order (difflib over normalised words), so a line still
    places when Scribe spells a word differently or the speaker added a filler. A token with no match takes its time
    by interpolating between its matched neighbours, so every cue word in the script has a time.
    """
    script = [(i, tok) for i, line in enumerate(lines) for tok in line.split()]
    a = [bare(t) for _, t in script]
    b = [bare(w[0]) for w in words]
    matched = [None] * len(script)
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            matched[blk.a + k] = blk.b + k
    hits = [k for k, m in enumerate(matched) if m is not None]
    if len(hits) < max(2, len(script) // 3):
        sys.exit(f"only {len(hits)} of {len(script)} script words were found in the take: is LINES what was said?")
    times = []
    for k, m in enumerate(matched):
        if m is not None:
            times.append((words[m][1], words[m][2]))
            continue
        prev = max((h for h in hits if h < k), default=None)
        nxt = min((h for h in hits if h > k), default=None)
        if prev is None:
            s = words[matched[nxt]][1]; times.append((s, s))
        elif nxt is None:
            e = words[matched[prev]][2]; times.append((e, e))
        else:
            e0, s1 = words[matched[prev]][2], words[matched[nxt]][1]
            f = (k - prev) / (nxt - prev)
            t = e0 + (s1 - e0) * f
            times.append((t, t))
    out = []
    for i in range(len(lines)):
        ks = [k for k, (li, _) in enumerate(script) if li == i]
        if not any(matched[k] is not None for k in ks):
            sys.exit(f"line {i + 1} was not found in the take: {lines[i]!r}")
        start, end = times[ks[0]][0], times[ks[-1]][1]
        toks = [[script[k][1], round(times[k][0] - start, 3), round(max(times[k][1] - times[k][0], 0.0), 3)] for k in ks]
        out.append((round(start, 3), round(end, 3), toks))
    for (s0, e0, _), (s1, _, _) in zip(out, out[1:]):
        if s1 < e0 - 0.05:
            sys.exit(f"script lines overlap in the take ({e0:.2f} > {s1:.2f}): are LINES in the order they were said?")
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    w = transcribe(sys.argv[1])
    ss = sentences(w)
    if "--json" in sys.argv:
        print(json.dumps(ss, indent=1))
    else:
        for i, s in enumerate(ss, 1):
            print(f"{i:3d}  {s['start']:7.2f}-{s['end']:7.2f}  {s['text']}")
        print(f"{len(w)} words, {len(ss)} sentences", file=sys.stderr)
