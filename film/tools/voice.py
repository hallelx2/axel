"""Voice the film with ElevenLabs and retime everything to it.

    python3 tools/voice.py                 # voice every line, then write the cues
    python3 tools/voice.py --cues-only     # rewrite the cues from tools/words.json (no API calls)

Writes:
  runtime-media/vo0N.mp3   one file per line, loudness-matched (48 kHz mono)
  tools/words.json         each word's start and length, from ElevenLabs' character alignment
  src/cues.rs              the film clock: SCENES, VOICE, TOTAL and the named word cues the scenes build on
  tools/segments.txt       the same scene boundaries for tools/plate.sh, with each scene's source in-point

So a new voice (or new wording) retimes every scene, slide build, pointer move and plate cut by itself.

The key is ELEVEN_LABS_API_KEY from the environment, or from MBPrep's gitignored mbprep/.env. It is sent in a header
and never printed.
"""
import base64, json, math, os, pathlib, re, subprocess, sys, tempfile, time, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
VOICE_ID = os.environ.get("ELEVEN_VOICE", "yH7WW3zeKrRMuKt6sg5a")  # Frank - Professional Educator (Nigerian, male)
MODEL = os.environ.get("ELEVEN_MODEL", "eleven_v3")
MBPREP_ENV = pathlib.Path.home() / "dev/MBPrep/mbprep/.env"

# One line per scene, in scene order.
LINES = [
    "Hi, I'm Halleluyah. Let's wire some agents together.",
    "Three patterns. Sequential chains models in a pipeline. Parallel runs several at once, and merges them. Hierarchical lets a router pick the specialist.",
    "Let's start with the simplest one.",
    "A single agent. One model, one tool, one clear job.",
    "Here it is in code: a name, a model, Google Search as the tool, and one instruction. Run it, and the answer lands in state.",
    "But here's the catch with agents.",
    "Ask twice, and you can get two different plans. Verde Kitchen at seven, or Lotus Table at six thirty. Both pass, because each one meets what the group needs.",
    "So test the outcome, not the exact words.",
]

# (scene, seconds of picture before the voice starts, seconds held after it ends, shortest the scene may be,
#  source in-point in the green-screen take). The take is 15.95 s long; the in-point slides back if a scene needs more.
SCENES = [
    ("Open", 0.30, 0.55, 3.0, 0.0),
    ("Split", 0.25, 0.50, 0.0, 4.0),
    ("Bridge", 0.20, 0.30, 1.8, 12.0),
    ("Section", 0.20, 0.40, 0.0, 0.5),
    ("Code", 0.10, 0.50, 0.0, 5.0),
    ("Bridge2", 0.15, 0.30, 1.8, 7.3),
    ("Focus", 0.20, 0.45, 0.0, 5.0),
    ("Close", 0.20, 0.60, 0.0, 11.0),
]
TAKE = 15.9

# Named cues: (constant, line, word, which occurrence). The scenes build on these.
CUES = [
    ("SPLIT_SEQUENTIAL", 2, "Sequential", 1),
    ("SPLIT_PARALLEL", 2, "Parallel", 1),
    ("SPLIT_HIERARCHICAL", 2, "Hierarchical", 1),
    ("SPLIT_SPECIALIST", 2, "specialist", 1),
    ("CODE_CODE", 5, "code", 1),
    ("CODE_NAME", 5, "name", 1),
    ("CODE_MODEL", 5, "model", 1),
    ("CODE_GOOGLE", 5, "Google", 1),
    ("CODE_INSTRUCTION", 5, "instruction", 1),
    ("CODE_RUN", 5, "Run", 1),
    ("CODE_ANSWER", 5, "answer", 1),
    ("CODE_STATE", 5, "state", 1),
    ("FOCUS_VERDE", 7, "Verde", 1),
    ("FOCUS_LOTUS", 7, "Lotus", 1),
    ("FOCUS_BOTH", 7, "Both", 1),
]
# A scene whose animation runs on after its last word: it stays until (cue + seconds) at least.
HOLD_AFTER = {"Code": ("CODE_STATE", 1.1), "Focus": ("FOCUS_BOTH", 2.3)}


def api_key():
    k = os.environ.get("ELEVEN_LABS_API_KEY", "")
    if not k and MBPREP_ENV.exists():
        for line in MBPREP_ENV.read_text().splitlines():
            if line.startswith("ELEVEN_LABS_API_KEY="):
                k = line.split("=", 1)[1].split("#")[0].strip().strip("\"'")
    if not k:
        sys.exit("ELEVEN_LABS_API_KEY is not set and MBPrep's mbprep/.env has none")
    return k


def speak(key, text):
    """One line -> (mp3 bytes, [[word, start, length], ...]) from the character alignment."""
    body = json.dumps({"text": text, "model_id": MODEL}).encode()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE_ID}/with-timestamps?output_format=mp3_44100_128"
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, data=body, headers={"xi-api-key": key, "Content-Type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=180))
            break
        except urllib.error.HTTPError as e:
            msg = e.read()[:300].decode(errors="replace")
            if e.code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(4 * (attempt + 1)); continue
            sys.exit(f"ElevenLabs {e.code}: {msg}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == 4:
                raise
            time.sleep(4 * (attempt + 1))
    a = r["alignment"]
    chars, starts, ends = a["characters"], a["character_start_times_seconds"], a["character_end_times_seconds"]
    words, cur, t0, t1 = [], "", None, None
    for c, s, e in zip(chars, starts, ends):
        if c.isspace():
            if cur:
                words.append([cur, round(t0, 3), round(t1 - t0, 3)])
            cur, t0 = "", None
            continue
        if t0 is None:
            t0 = s
        cur += c; t1 = e
    if cur:
        words.append([cur, round(t0, 3), round(t1 - t0, 3)])
    return base64.b64decode(r["audio_base64"]), words


def length(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def voice_all():
    key = api_key()
    words = {}
    for i, text in enumerate(LINES):
        audio, w = speak(key, text)
        with tempfile.NamedTemporaryFile(suffix=".mp3") as raw:
            raw.write(audio); raw.flush()
            # One loudness for every line; no trimming, so the alignment times stay true.
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw.name, "-af", "loudnorm=I=-16:TP=-1.5:LRA=7",
                            "-ar", "48000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k",
                            str(ROOT / f"runtime-media/vo{i + 1:02d}.mp3")], check=True)
        words[f"vo{i + 1:02d}"] = w
        print(f"vo{i + 1:02d}: {len(w)} words, {w[-1][1] + w[-1][2]:.2f} s", file=sys.stderr)
    (ROOT / "tools/words.json").write_text(json.dumps(words, indent=1))


def bare(w):
    return re.sub(r"[^\w]", "", w).lower()


def cue_time(words, line, word, nth):
    seen = 0
    for w, s, _ in words[f"vo{line:02d}"]:
        if bare(w) == word.lower():
            seen += 1
            if seen == nth:
                return s
    sys.exit(f"cue word {word!r} not found in line {line}: {LINES[line - 1]!r}")


def up_to_tenth(x):
    return math.ceil(round(x * 10, 6)) / 10


def write_cues():
    words = json.loads((ROOT / "tools/words.json").read_text())
    cues = {name: cue_time(words, line, word, nth) for name, line, word, nth in CUES}
    rows, voice, segs, t = [], [], [], 0.0
    for i, (name, lead, tail, shortest, src_in) in enumerate(SCENES):
        vo = ROOT / f"runtime-media/vo{i + 1:02d}.mp3"
        spoken = length(vo)
        need = lead + spoken + tail
        if name in HOLD_AFTER:
            cue, extra = HOLD_AFTER[name]
            need = max(need, lead + cues[cue] + extra)
        dur = up_to_tenth(max(need, shortest))
        a, b = round(t, 1), round(t + dur, 1)
        if dur > TAKE:
            sys.exit(f"scene {name} needs {dur:.1f} s, longer than the {TAKE} s take")
        src = min(src_in, round(TAKE - dur, 1))
        rows.append((name, a, b)); voice.append((f"vo{i + 1:02d}.mp3", round(a + lead, 3), lead))
        segs.append((a, b, src, name)); t = b
    total = t
    lead_of = {name: lead for (name, lead, *_ ) in SCENES}
    out = ["// Generated by tools/voice.py from tools/words.json and the voice files. Do not edit by hand.",
           f"// Voice: ElevenLabs {MODEL}, voice {VOICE_ID}.", "",
           "/// (scene, start second, end second).",
           f"pub const SCENES: [(&str, f32, f32); {len(rows)}] = ["]
    out += [f'    ("{n}", {a:.1f}, {b:.1f}),' for n, a, b in rows]
    out += ["];", f"pub const TOTAL: f32 = {total:.1f};", "",
            "/// (voice file, film second it starts).",
            f"pub const VOICE: [(&str, f32); {len(voice)}] = ["]
    out += [f'    ("{f}", {s:.3f}),' for f, s, _ in voice]
    out += ["];", "", "/// Each line's length as spoken (end of its last word), for the tests.",
            f"pub const VOICE_SPOKEN: [f32; {len(voice)}] = ["
            + ", ".join(f"{w[-1][1] + w[-1][2]:.3f}" for w in (words[f"vo{i + 1:02d}"] for i in range(len(voice)))) + "];"]
    out += ["", "/// Seconds of picture before each scene's voice line starts."]
    out += [f"pub const LEAD_{n.upper()}: f32 = {lead_of[n]:.2f};" for n, *_ in rows]
    out += ["", "/// Word starts, in seconds from the start of their own voice line."]
    out += [f"pub const {k}: f32 = {v:.3f};" for k, v in cues.items()]
    (ROOT / "src/cues.rs").write_text("\n".join(out) + "\n")
    (ROOT / "tools/segments.txt").write_text(
        "# film start, film end, source in-point (s), scene. Generated by tools/voice.py.\n"
        + "".join(f"{a:.1f} {b:.1f} {s:.1f} {n}\n" for a, b, s, n in segs))
    print("scenes: " + ", ".join(f"{n} {b - a:.1f}" for n, a, b in rows) + f" | total {total:.1f} s", file=sys.stderr)


if __name__ == "__main__":
    if "--cues-only" not in sys.argv:
        voice_all()
    write_cues()
