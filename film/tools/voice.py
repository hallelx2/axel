"""Set the film's clock from its voice: an ElevenLabs voice, or the presenter's own take.

    python3 tools/voice.py                 # mode from script.toml: voice every line, or cut them from the take
    python3 tools/voice.py --cues-only     # rewrite the clock from tools/words.json (no API calls)

Reads film/script.toml (scenes, lines, cue words, voice mode, footage). Writes:
  runtime-media/vo0N.mp3   one file per line, loudness-matched (48 kHz mono)
  tools/words.json         each word's start and length within its line
  tools/footage.json       footage mode only: where each line was said in the take, and the take's length
  src/cues.rs              the film clock: SCENES, VOICE, TOTAL, TAKE and the named word cues the scenes build on
  tools/segments.txt       the same scene boundaries for tools/plate.sh, with each scene's source in-point and key

Two modes, one clock:
  eleven   each line is voiced by ElevenLabs (/with-timestamps gives every character a time). The plate comes from a
           stock take at the scene's take_in.
  footage  the presenter is you. tools/transcribe.py finds where each line was said in your take; that stretch of
           your own audio becomes the line, and the plate starts at the same moment, so picture and voice stay in
           sync without lip-sync.

Either way a change of wording or delivery retimes every scene, slide build, pointer move and plate cut by itself.
The key is ELEVEN_LABS_API_KEY, found by tools/keys.py (environment or a gitignored .env). It is sent in a header
and never printed. Transcription (footage mode) uses Deepgram first; see tools/transcribe.py.
"""
import base64, json, math, os, pathlib, re, subprocess, sys, tempfile, time, tomllib, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
SCRIPT = tomllib.loads((ROOT / "script.toml").read_text())
VOICE_CFG, FOOT_CFG = SCRIPT["voice"], SCRIPT["footage"]
MODE = os.environ.get("AXEL_VOICE_MODE", VOICE_CFG.get("mode", "eleven"))
VOICE_ID = os.environ.get("ELEVEN_VOICE", VOICE_CFG.get("eleven_voice", "yH7WW3zeKrRMuKt6sg5a"))
MODEL = os.environ.get("ELEVEN_MODEL", VOICE_CFG.get("eleven_model", "eleven_v3"))
SCENES = [(s["name"], s["lead"], s["tail"], s["shortest"], s.get("take_in", 0.0)) for s in SCRIPT["scene"]]
LINES = [s["line"] for s in SCRIPT["scene"]]
HOLD_AFTER = {s["name"]: (s["hold"]["cue"], s["hold"]["seconds"]) for s in SCRIPT["scene"] if "hold" in s}
_index = {s["name"]: i + 1 for i, s in enumerate(SCRIPT["scene"])}
CUES = [(c["name"], _index[c["scene"]], c["word"], c.get("nth", 1)) for c in SCRIPT.get("cue", [])]
FOOTAGE = ROOT / "tools/footage.json"


def api_key():
    from keys import need
    return need("ELEVEN_LABS_API_KEY")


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
        except (urllib.error.URLError, TimeoutError):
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


def loudnorm(src, dst, start=None, dur=None):
    """One loudness for every line; no trimming inside the cut, so the word times stay true."""
    cut = (["-ss", f"{start:.3f}", "-t", f"{dur:.3f}"] if start is not None else [])
    subprocess.run(["ffmpeg", "-v", "error", "-y", *cut, "-i", str(src), "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=7",
                    "-ar", "48000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k", str(dst)], check=True)


def voice_eleven():
    key = api_key()
    words = {}
    for i, text in enumerate(LINES):
        audio, w = speak(key, text)
        with tempfile.NamedTemporaryFile(suffix=".mp3") as raw:
            raw.write(audio); raw.flush()
            loudnorm(raw.name, ROOT / f"runtime-media/vo{i + 1:02d}.mp3")
        words[f"vo{i + 1:02d}"] = w
        print(f"vo{i + 1:02d}: {len(w)} words, {w[-1][1] + w[-1][2]:.2f} s", file=sys.stderr)
    (ROOT / "tools/words.json").write_text(json.dumps(words, indent=1))
    FOOTAGE.unlink(missing_ok=True)


def voice_footage():
    """Cut each line from the presenter's own take, at the moment it was said."""
    from transcribe import align, transcribe

    take = (ROOT / FOOT_CFG["path"]).resolve()
    if not take.exists():
        sys.exit(f"footage mode: no take at {take} (script.toml [footage] path)")
    spans = align(LINES, transcribe(take))
    words, starts = {}, []
    for i, (start, end, toks) in enumerate(spans):
        # A short pad either side keeps breaths and word onsets whole; times shift by the pad.
        pad0 = min(0.08, start)
        loudnorm(take, ROOT / f"runtime-media/vo{i + 1:02d}.mp3", start - pad0, end - start + pad0 + 0.08)
        words[f"vo{i + 1:02d}"] = [[t, round(s + pad0, 3), d] for t, s, d in toks]
        starts.append(round(start - pad0, 3))
        print(f"vo{i + 1:02d}: said at {start:.2f}-{end:.2f} s of the take", file=sys.stderr)
    (ROOT / "tools/words.json").write_text(json.dumps(words, indent=1))
    FOOTAGE.write_text(json.dumps({"path": FOOT_CFG["path"], "length": round(length(take), 3), "starts": starts}, indent=1))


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
    footage = json.loads(FOOTAGE.read_text()) if FOOTAGE.exists() else None
    take_len = footage["length"] if footage else FOOT_CFG.get("length", 15.9)
    rows, voice, segs, leads, t = [], [], [], {}, 0.0
    for i, (name, lead, tail, shortest, src_in) in enumerate(SCENES):
        vo = ROOT / f"runtime-media/vo{i + 1:02d}.mp3"
        spoken = length(vo)
        if footage and footage["starts"][i] < lead:
            # You started talking sooner than the lead allows: the picture starts with the take instead.
            print(f"scene {name}: speech starts {footage['starts'][i]:.2f} s into the take; lead cut from {lead} s",
                  file=sys.stderr)
            lead = round(footage["starts"][i], 2)
        leads[name] = lead
        need = lead + spoken + tail
        if name in HOLD_AFTER:
            cue, extra = HOLD_AFTER[name]
            need = max(need, lead + cues[cue] + extra)
        dur = up_to_tenth(max(need, shortest))
        a, b = round(t, 1), round(t + dur, 1)
        if footage:
            # The plate starts `lead` before the line was said, so the picture speaks the voice.
            src = round(max(footage["starts"][i] - lead, 0.0), 3)
            if src + dur > take_len:
                # The take ends before the scene's tail or hold does: end the scene with the take, if the line fits.
                fit = math.floor(round((take_len - src) * 10, 6)) / 10
                if fit < lead + spoken:
                    sys.exit(f"scene {name}: its line ends {lead + spoken - fit:.2f} s past the end of the take")
                print(f"scene {name}: the take ends {src + dur - take_len:.2f} s early; scene cut to {fit:.1f} s",
                      file=sys.stderr)
                dur = fit
                b = round(t + dur, 1)
        else:
            if dur > take_len:
                sys.exit(f"scene {name} needs {dur:.1f} s, longer than the {take_len} s take")
            src = min(src_in, round(take_len - dur, 1))
        rows.append((name, a, b)); voice.append((f"vo{i + 1:02d}.mp3", round(a + lead, 3), lead))
        segs.append((a, b, src, name)); t = b
    total = t
    source = f"ElevenLabs {MODEL}, voice {VOICE_ID}" if not footage else f"the presenter's own take, {footage['path']}"
    out = ["// Generated by tools/voice.py from script.toml, tools/words.json and the voice files. Do not edit by hand.",
           f"// Voice: {source}.", "",
           "/// (scene, start second, end second).",
           f"pub const SCENES: [(&str, f32, f32); {len(rows)}] = ["]
    out += [f'    ("{n}", {a:.1f}, {b:.1f}),' for n, a, b in rows]
    out += ["];", f"pub const TOTAL: f32 = {total:.1f};",
            f"/// Length of the presenter take in seconds; no plate segment may run past it.",
            f"pub const TAKE: f32 = {take_len + 0.05:.3f};", "",
            "/// (voice file, film second it starts).",
            f"pub const VOICE: [(&str, f32); {len(voice)}] = ["]
    out += [f'    ("{f}", {s:.3f}),' for f, s, _ in voice]
    out += ["];", "", "/// Each line's length as spoken (end of its last word), for the tests.",
            f"pub const VOICE_SPOKEN: [f32; {len(voice)}] = ["
            + ", ".join(f"{w[-1][1] + w[-1][2]:.3f}" for w in (words[f"vo{i + 1:02d}"] for i in range(len(voice)))) + "];"]
    out += ["", "/// Seconds of picture before each scene's voice line starts."]
    out += [f"pub const LEAD_{n.upper()}: f32 = {leads[n]:.2f};" for n, *_ in rows]
    out += ["", "/// Word starts, in seconds from the start of their own voice line."]
    out += [f"pub const {k}: f32 = {v:.3f};" for k, v in cues.items()]
    (ROOT / "src/cues.rs").write_text("\n".join(out) + "\n")
    key = FOOT_CFG.get("key", "green")
    (ROOT / "tools/segments.txt").write_text(
        f"# film start, film end, source in-point (s), scene. Generated by tools/voice.py.\n"
        f"# take: {FOOT_CFG['path']}\n# key: {key} {FOOT_CFG.get('key_colour', '0x66DD09')}\n"
        + "".join(f"{a:.1f} {b:.1f} {s:.3f} {n}\n" for a, b, s, n in segs))
    print("scenes: " + ", ".join(f"{n} {b - a:.1f}" for n, a, b in rows) + f" | total {total:.1f} s", file=sys.stderr)


if __name__ == "__main__":
    if "--cues-only" not in sys.argv:
        voice_footage() if MODE == "footage" else voice_eleven()
    write_cues()
