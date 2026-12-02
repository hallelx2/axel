"""Set the film's clock from its voice: an ElevenLabs voice, a free Edge voice, or the presenter's own take.

    python3 tools/voice.py                 # mode from script.toml: voice every line, or cut them from the take
    python3 tools/voice.py --cues-only     # rewrite the clock from tools/words.json (no API calls)

Reads film/script.toml (scenes, lines, cue words, voice mode, footage). Writes:
  runtime-media/vo0N.mp3   one file per line, loudness-matched (48 kHz mono)
  tools/words.json         each word's start and length within its line
  tools/footage.json       footage mode only: where each line was said in the take, and the take's length
  tools/brolls.txt         b-roll scenes: which clip plays over which stretch of the film (tools/broll_plate.sh)
  runtime-media/music-NN.mp3  each [[music]] track, loudness-matched to the voice so its gain is relative to it
  src/cues.rs              the film clock: SCENES, VOICE, TOTAL, TAKE and the named word cues the scenes build on
  tools/segments.txt       the same scene boundaries for tools/plate.sh, with each scene's source in-point and key

Three modes, one clock:
  eleven   each line is voiced by ElevenLabs (/with-timestamps gives every character a time). The plate comes from a
           stock take at the scene's take_in.
  edge     each line is voiced by Microsoft Edge's free neural voices (edge-tts, which reports every word's time). A
           stand-in for when there is no ElevenLabs plan or cloned voice; set [voice] edge_voice.
  footage  the presenter is you. tools/transcribe.py finds where each line was said in your take; that stretch of
           your own audio becomes the line, and the plate starts at the same moment, so picture and voice stay in
           sync without lip-sync.

Either way a change of wording or delivery retimes every scene, slide build, pointer move and plate cut by itself.
The key is ELEVEN_LABS_API_KEY, found by tools/keys.py (environment or a gitignored .env). It is sent in a header
and never printed. Transcription (footage mode) uses Deepgram first; see tools/transcribe.py.
"""
import atexit, base64, json, math, os, pathlib, re, shutil, subprocess, sys, tempfile, time, tomllib, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
# AXEL_SCRIPT picks another script (a draft from `axel init`, say); relative paths are from film/.
SCRIPT_PATH = ROOT / os.environ.get("AXEL_SCRIPT", "script.toml")
SCRIPT = tomllib.loads(SCRIPT_PATH.read_text())
VOICE_CFG, FOOT_CFG = SCRIPT["voice"], SCRIPT.get("footage", {"path": "none"})
MODE = os.environ.get("AXEL_VOICE_MODE", VOICE_CFG.get("mode", "eleven"))
VOICE_ID = os.environ.get("ELEVEN_VOICE", VOICE_CFG.get("eleven_voice", "yH7WW3zeKrRMuKt6sg5a"))
MODEL = os.environ.get("ELEVEN_MODEL", VOICE_CFG.get("eleven_model", "eleven_v3"))
EDGE_VOICE = os.environ.get("EDGE_VOICE", VOICE_CFG.get("edge_voice", "en-NG-AbeoNeural"))
EDGE_RATE = VOICE_CFG.get("edge_rate", "+0%")
SCENES = [(s["name"], s["lead"], s["tail"], s["shortest"], s.get("take_in", 0.0)) for s in SCRIPT["scene"]]
LINES = [s["line"] for s in SCRIPT["scene"]]
HOLD_AFTER = {s["name"]: (s["hold"]["cue"], s["hold"]["seconds"]) for s in SCRIPT["scene"] if "hold" in s}
_index = {s["name"]: i + 1 for i, s in enumerate(SCRIPT["scene"])}
CUES = [(c["name"], _index[c["scene"]], c["word"], c.get("nth", 1)) for c in SCRIPT.get("cue", [])]

# Scene kinds: the layout a scene uses (src/lib.rs dispatches on these). full, card and screen take any script;
# split, section, code and focus are this film's own slides, which build on the named cues below.
KINDS = [s.get("kind", "full") for s in SCRIPT["scene"]]
KNOWN_KINDS = {"full", "card", "split", "section", "code", "focus", "screen", "broll"}
# Kinds that show the presenter (src/lib.rs place_of). A script with none of them is faceless: it needs no take, and
# [footage] path may be "none".
PRESENTER_KINDS = {"full", "card", "split", "section", "focus", "screen"}
FACELESS = not any(k in PRESENTER_KINDS for k in KINDS)
PRESENTER = SCRIPT.get("presenter", {})
MUSIC = SCRIPT.get("music", [])
# Each bespoke kind's cues, with the values measured in the reference film. A script that does not use a kind still
# compiles its slide, so its cues get these values: a set the slide's own tests already pass on.
KIND_DEFAULTS = {
    "split": {"LEAD_SPLIT": 0.25, "SPLIT_SEQUENTIAL": 1.156, "SPLIT_PARALLEL": 3.333, "SPLIT_HIERARCHICAL": 5.984,
              "SPLIT_SPECIALIST": 8.225},
    "code": {"LEAD_CODE": 0.10, "CODE_CODE": 0.720, "CODE_NAME": 1.360, "CODE_MODEL": 2.160, "CODE_GOOGLE": 3.086,
             "CODE_INSTRUCTION": 5.247, "CODE_RUN": 6.020, "CODE_ANSWER": 7.349, "CODE_STATE": 8.400},
    "focus": {"LEAD_FOCUS": 0.20, "FOCUS_VERDE": 2.640, "FOCUS_LOTUS": 4.640, "FOCUS_BOTH": 6.320},
}
KIND_CUES = {k: [n for n in v if not n.startswith("LEAD_")] for k, v in KIND_DEFAULTS.items()}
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


VOICE_MODES = ("footage", "edge", "eleven")
SCENE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
CUE_NAME = re.compile(r"[A-Z][A-Z0-9_]*")
# The constants src/cues.rs always defines; a cue of the same name would define one twice.
GENERATED = {"SCENES", "TOTAL", "TAKE", "VOICE", "VOICE_SPOKEN", "KINDS", "SCREEN_TITLES", "SCREEN_ZOOMS", "CARDS",
             "BROLL_CAPTIONS", "MUSIC", "LOWER_THIRD"}


def rust_str(text):
    """A Rust string literal for any text: quotes, backslashes and control characters escaped, other Unicode kept as is
    (json.dumps would write \\u00e9, which Rust rejects)."""
    out = []
    for ch in text:
        if ch in ('"', "\\"):
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{{{ord(ch):x}}}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def stage_dir(prefix):
    """A staging directory beside the files it will replace (same filesystem, so publishing is a rename), removed when
    the run ends, whether it succeeded or not. Dot-named, so daytona.py never ships a leftover one."""
    d = pathlib.Path(tempfile.mkdtemp(prefix=prefix, dir=ROOT / "runtime-media"))
    atexit.register(shutil.rmtree, d, True)
    return d


def publish(staged):
    """Move every staged (temporary, final) pair into place, only once all of them exist: a run that fails part way
    leaves the last good set of files untouched instead of a mix of old and new."""
    for tmp, final in staged:
        if not pathlib.Path(tmp).exists():
            sys.exit(f"internal: staged file {tmp} missing; nothing published")
    for tmp, final in staged:
        pathlib.Path(final).parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, final)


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
    words, staged = {}, []
    stage = stage_dir(".voice-")
    for i, text in enumerate(LINES):
        audio, w = speak(key, text)
        with tempfile.NamedTemporaryFile(suffix=".mp3") as raw:
            raw.write(audio); raw.flush()
            loudnorm(raw.name, stage / f"vo{i + 1:02d}.mp3")
        staged.append((stage / f"vo{i + 1:02d}.mp3", ROOT / f"runtime-media/vo{i + 1:02d}.mp3"))
        words[f"vo{i + 1:02d}"] = w
        print(f"vo{i + 1:02d}: {len(w)} words, {w[-1][1] + w[-1][2]:.2f} s", file=sys.stderr)
    (stage / "words.json").write_text(json.dumps(words, indent=1))
    publish(staged + [(stage / "words.json", ROOT / "tools/words.json")])
    FOOTAGE.unlink(missing_ok=True)


EDGE_SAY = r'''
import asyncio, json, sys
import edge_tts

async def main(text, voice, rate, out):
    words = []
    with open(out, "wb") as f:
        async for chunk in edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary").stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                # offset and duration come in 100 ns ticks
                words.append([chunk["text"], round(chunk["offset"] / 1e7, 3), round(chunk["duration"] / 1e7, 3)])
    json.dump(words, sys.stdout)

asyncio.run(main(*sys.argv[1:5]))
'''


def edge_python():
    """The Python that has edge_tts: this one, or the one behind the edge-tts command (pipx and uv tool installs)."""
    try:
        import edge_tts  # noqa: F401
        return sys.executable
    except ImportError:
        pass
    exe = shutil.which("edge-tts")
    if exe:
        first = pathlib.Path(exe).read_text(errors="replace").splitlines()[0]
        if first.startswith("#!"):
            return first[2:].strip()
    sys.exit("edge mode needs edge-tts: pipx install edge-tts (or uv tool install edge-tts)")


def voice_edge():
    py = edge_python()
    words, staged = {}, []
    stage = stage_dir(".voice-")
    for i, text in enumerate(LINES):
        with tempfile.NamedTemporaryFile(suffix=".mp3") as raw:
            for attempt in range(4):
                # An argument list with no shell: the line's text, voice and rate reach the helper as argv entries it
                # reads as data (EDGE_SAY is a constant), so nothing here is parsed by a shell or evaluated.
                r = subprocess.run(  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-audit, python.lang.security.audit.dangerous-subprocess-use-tainted-env-args
                    [py, "-c", EDGE_SAY, text, EDGE_VOICE, EDGE_RATE, raw.name], capture_output=True, text=True)
                if r.returncode == 0 and r.stdout.strip() not in ("", "[]"):
                    break
                time.sleep(3 * (attempt + 1))
            else:
                sys.exit(f"edge-tts failed on line {i + 1}: {r.stderr[-400:]} (no voice file was changed)")
            w = json.loads(r.stdout)
            loudnorm(raw.name, stage / f"vo{i + 1:02d}.mp3")
        staged.append((stage / f"vo{i + 1:02d}.mp3", ROOT / f"runtime-media/vo{i + 1:02d}.mp3"))
        words[f"vo{i + 1:02d}"] = w
        print(f"vo{i + 1:02d}: {len(w)} words, {w[-1][1] + w[-1][2]:.2f} s ({EDGE_VOICE})", file=sys.stderr)
    (stage / "words.json").write_text(json.dumps(words, indent=1))
    publish(staged + [(stage / "words.json", ROOT / "tools/words.json")])
    FOOTAGE.unlink(missing_ok=True)


def voice_footage():
    """Cut each line from the presenter's own take, at the moment it was said."""
    from transcribe import align, transcribe

    take = (ROOT / FOOT_CFG["path"]).resolve()
    if not take.exists():
        sys.exit(f"footage mode: no take at {take} (script.toml [footage] path)")
    spans = align(LINES, transcribe(take))
    words, starts, staged = {}, [], []
    stage = stage_dir(".voice-")
    for i, (start, end, toks) in enumerate(spans):
        # A short pad either side keeps breaths and word onsets whole; times shift by the pad.
        pad0 = min(0.08, start)
        loudnorm(take, stage / f"vo{i + 1:02d}.mp3", start - pad0, end - start + pad0 + 0.08)
        staged.append((stage / f"vo{i + 1:02d}.mp3", ROOT / f"runtime-media/vo{i + 1:02d}.mp3"))
        words[f"vo{i + 1:02d}"] = [[t, round(s + pad0, 3), d] for t, s, d in toks]
        starts.append(round(start - pad0, 3))
        print(f"vo{i + 1:02d}: said at {start:.2f}-{end:.2f} s of the take", file=sys.stderr)
    (stage / "words.json").write_text(json.dumps(words, indent=1))
    (stage / "footage.json").write_text(json.dumps({"path": FOOT_CFG["path"], "length": round(length(take), 3),
                                                    "starts": starts}, indent=1))
    publish(staged + [(stage / "words.json", ROOT / "tools/words.json"), (stage / "footage.json", FOOTAGE)])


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


def check_script():
    """Fail early, with the fix, on a script the film cannot draw."""
    if MODE not in VOICE_MODES:
        sys.exit(f"voice mode {MODE!r} is not one of {', '.join(VOICE_MODES)} ([voice] mode or AXEL_VOICE_MODE)")
    names = [s["name"] for s in SCRIPT["scene"]]
    # Unique once upper-cased: Intro and intro would both define LEAD_INTRO.
    if len({n.upper() for n in names}) != len(names):
        sys.exit("script.toml: scene names must be unique (ignoring case)")
    for n in names:
        # Names become Rust constants (LEAD_<NAME>) and fields of the plate lists, so they are identifiers.
        if not SCENE_NAME.fullmatch(n):
            sys.exit(f"scene name {n!r}: use letters, digits and _ only, starting with a letter")
    cue_names = [c["name"] for c in SCRIPT.get("cue", [])]
    for n in cue_names:
        # Cue names are written as Rust constants as they stand; LEAD_ belongs to the scenes' leads.
        if not CUE_NAME.fullmatch(n) or n.startswith("LEAD_") or n in GENERATED:
            sys.exit(f"[[cue]] name {n!r}: use CAPITALS, digits and _ only, starting with a letter, not LEAD_ and "
                     f"not one of {', '.join(sorted(GENERATED))}")
    if len(set(cue_names)) != len(cue_names):
        sys.exit("script.toml: [[cue]] names must be unique")
    cue_scene = {c["name"]: c["scene"] for c in SCRIPT.get("cue", [])}
    for sc, kind in zip(SCRIPT["scene"], KINDS):
        if kind not in KNOWN_KINDS:
            sys.exit(f"scene {sc['name']}: kind {kind!r} is not one of {', '.join(sorted(KNOWN_KINDS))}")
        for need in KIND_CUES.get(kind, []):
            if cue_scene.get(need) != sc["name"]:
                sys.exit(f"scene {sc['name']} (kind {kind}) builds on cue {need}: add a [[cue]] with that name on a word "
                         f"of its line")
        if kind == "card":
            if not sc.get("heading"):
                sys.exit(f"scene {sc['name']} (kind card): set heading = \"...\" and points = [\"...\", ...]")
            if len(sc.get("points", [])) > 5:
                sys.exit(f"scene {sc['name']}: a card holds at most 5 points")
            for c in sc.get("reveal", []):
                if cue_scene.get(c) != sc["name"]:
                    sys.exit(f"scene {sc['name']}: reveal cue {c} must be a [[cue]] on this scene's line")
        if kind == "screen":
            if "screen" in sc and any(c.isspace() for c in sc["screen"]):
                sys.exit(f"scene {sc['name']}: the screen path must not contain spaces")
            if "screen" not in sc:
                sys.exit(f"scene {sc['name']} (kind screen): set screen = \"path/to/recording.mp4\"")
            for z in sc.get("zoom", []):
                if cue_scene.get(z["cue"]) != sc["name"]:
                    sys.exit(f"scene {sc['name']}: zoom cue {z['cue']} must be a [[cue]] on this scene's line")
        if kind == "broll":
            clips = sc.get("clips", [])
            if not clips:
                sys.exit(f"scene {sc['name']} (kind broll): set clips = [{{ path = \"runtime-media/broll/a.mp4\" }}, "
                         f"{{ path = \"...\", cue = \"CUE\" }}]")
            for k, c in enumerate(clips):
                path = c.get("path", "")
                if not path.startswith("runtime-media/broll/") or any(ch.isspace() for ch in path):
                    sys.exit(f"scene {sc['name']}: clip {path!r} must live in runtime-media/broll/ (it goes to the box with "
                             f"the voice lines) and have no spaces in its name")
                if not (ROOT / path).exists():
                    sys.exit(f"scene {sc['name']}: clip {path} not found (axel broll fetch gets the manifest's clips)")
                if k > 0 and cue_scene.get(c.get("cue")) != sc["name"]:
                    sys.exit(f"scene {sc['name']}: clip {k + 1} cuts in on a word: give it cue = \"NAME\", a [[cue]] on "
                             f"this scene's line")
    if FACELESS and not any(k == "broll" or k in KIND_CUES for k in KINDS):
        sys.exit("script.toml: no scene draws anything; use broll, code or a presenter kind")
    if not FACELESS and FOOT_CFG.get("path", "none") == "none":
        sys.exit("script.toml: presenter scenes need a take: set [footage] path")
    names = {s["name"] for s in SCRIPT["scene"]}
    froms = [m.get("from", SCRIPT["scene"][0]["name"]) for m in MUSIC]
    if len(set(froms)) != len(froms):
        sys.exit("[[music]]: two beds start on the same scene; give each its own from = \"Scene\"")
    for m in MUSIC:
        if m.get("from", SCRIPT["scene"][0]["name"]) not in names:
            sys.exit(f"[[music]] {m.get('path')}: from = {m.get('from')!r} is not a scene")
        track = (ROOT / m["path"]).resolve()
        if track.parent == (ROOT / "runtime-media").resolve() and re.fullmatch(r"music-.*\.mp3", track.name):
            # Those names are this script's own output, which each run replaces or removes.
            sys.exit(f"[[music]] {m['path']}: keep tracks out of runtime-media/music-*.mp3 (use music/)")
        if not (ROOT / m["path"]).exists():
            sys.exit(f"[[music]] {m['path']} not found")
        try:
            if length(ROOT / m["path"]) <= m.get("in", 0.0):
                sys.exit(f"[[music]] {m['path']}: in = {m.get('in', 0.0)} is past the end of the track")
        except subprocess.CalledProcessError:
            sys.exit(f"[[music]] {m['path']}: not a readable audio file")
    for kind in KIND_CUES:
        if KINDS.count(kind) > 1:
            sys.exit(f"kind {kind} is used twice: its slide builds on one set of cues; use it once")


def write_cues():
    words = json.loads((ROOT / "tools/words.json").read_text())
    cues = {name: cue_time(words, line, word, nth) for name, line, word, nth in CUES}
    footage = json.loads(FOOTAGE.read_text()) if FOOTAGE.exists() else None
    take_len = footage["length"] if footage else FOOT_CFG.get("length", 15.9)
    # A faceless film with a synthesized voice has no plate: no scene is cut from a take, so its length bounds nothing.
    # (Footage mode still cuts every line from the take, so the take's length still applies.)
    if FACELESS and not footage:
        take_len = None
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
        elif take_len is None:
            src = 0.0
        elif KINDS[i] not in PRESENTER_KINDS:
            # A synthesized-voice scene that does not draw the presenter (code, broll): the plate is blank here
            # (src -1, tools/plate.sh), so the take's length does not bound it.
            src = -1.0
        else:
            if dur > take_len:
                sys.exit(f"scene {name} needs {dur:.1f} s, longer than the {take_len} s take")
            src = min(src_in, round(take_len - dur, 1))
        rows.append((name, a, b)); voice.append((f"vo{i + 1:02d}.mp3", round(a + lead, 3), lead))
        segs.append((a, b, src, name)); t = b
    total = t
    source = (f"the presenter's own take, {footage['path']}" if footage else
              f"Edge neural voice {EDGE_VOICE}" if MODE == "edge" else f"ElevenLabs {MODEL}, voice {VOICE_ID}")
    if take_len is None:
        take_len = total
    out = ["// Generated by tools/voice.py from script.toml, tools/words.json and the voice files. Do not edit by hand.",
           f"// Voice: {source}.", "",
           "/// (scene, start second, end second).",
           f"pub const SCENES: [(&str, f32, f32); {len(rows)}] = ["]
    out += [f'    ("{n}", {a:.1f}, {b:.1f}),' for n, a, b in rows]
    out += ["];", f"pub const TOTAL: f32 = {total:.1f};",
            "/// Length of the presenter take in seconds; no plate segment may run past it.",
            f"pub const TAKE: f32 = {take_len + 0.05:.3f};", "",
            "/// (voice file, film second it starts).",
            f"pub const VOICE: [(&str, f32); {len(voice)}] = ["]
    out += [f'    ("{f}", {s:.3f}),' for f, s, _ in voice]
    out += ["];", "", "/// Each line's length as spoken (end of its last word), for the tests.",
            f"pub const VOICE_SPOKEN: [f32; {len(voice)}] = ["
            + ", ".join(f"{w[-1][1] + w[-1][2]:.3f}" for w in (words[f"vo{i + 1:02d}"] for i in range(len(voice)))) + "];"]
    out += ["", "/// Each scene's kind: the layout src/lib.rs draws it with.",
            f"pub const KINDS: [&str; {len(rows)}] = [" + ", ".join(f'"{k}"' for k in KINDS) + "];"]
    titles = [sc.get("title", "") for sc in SCRIPT["scene"]]
    out += ["/// The window title over a screen scene's recording (empty for other kinds).",
            f"pub const SCREEN_TITLES: [&str; {len(rows)}] = [" + ", ".join(rust_str(x) for x in titles) + "];"]
    zooms = []
    for i, sc in enumerate(SCRIPT["scene"]):
        for z in sc.get("zoom", []):
            # A move starts a beat before its word, so the frame has arrived when the word lands.
            at = max(leads[sc["name"]] + cues[z["cue"]] - z.get("early", 0.35), 0.0)
            zooms.append((i, at, z.get("x", 0.5), z.get("y", 0.5), z.get("zoom", 1.0)))
    zooms.sort()
    out += ["/// Screen-scene camera keys: (scene index, second in scene, x, y as fractions of the recording, zoom).",
            f"pub const SCREEN_ZOOMS: [(usize, f32, f32, f32, f32); {len(zooms)}] = ["]
    out += [f"    ({i}, {at:.3f}, {x:.4f}, {y:.4f}, {z:.3f})," for i, at, x, y, z in zooms]
    out += ["];"]
    cards = []
    for i, (sc, kind) in enumerate(zip(SCRIPT["scene"], KINDS)):
        if kind != "card":
            continue
        reveal = sc.get("reveal", [])
        pts = []
        for k, text in enumerate(sc.get("points", [])):
            # A point lands just before its cue word; without one, the points follow the heading in a short stagger.
            at = leads[sc["name"]] + cues[reveal[k]] - 0.15 if k < len(reveal) else 0.35 + 0.22 * k
            pts.append(f"({rust_str(text)}, {max(at, 0.0):.3f})")
        cards.append(f"    ({i}, {rust_str(sc['heading'])}, &[{', '.join(pts)}]),")
    out += ["/// Card scenes: (scene index, heading, [(point, second in scene it appears)]).",
            f"pub const CARDS: [(usize, &str, &[(&str, f32)]); {len(cards)}] = ["] + cards + ["];"]
    out += ["", "/// Seconds of picture before each scene's voice line starts."]
    out += [f"pub const LEAD_{n.upper()}: f32 = {leads[n]:.2f};" for n, *_ in rows]
    defined = {f"LEAD_{n.upper()}" for n, *_ in rows}
    for kind in KIND_CUES:
        # The kind's own slide reads LEAD_<KIND>: the lead of the scene of that kind, wherever it is named.
        if f"LEAD_{kind.upper()}" not in defined:
            if kind in KINDS:
                lead = next(leads[n] for (n, *_), k in zip(rows, KINDS) if k == kind)
                out.append(f"pub const LEAD_{kind.upper()}: f32 = {lead:.2f};")
            else:
                lead = KIND_DEFAULTS[kind][f"LEAD_{kind.upper()}"]
                out.append(f"pub const LEAD_{kind.upper()}: f32 = {lead:.2f};  // unused: no scene of this kind")
    out += ["", "/// Word starts, in seconds from the start of their own voice line."]
    out += [f"pub const {k}: f32 = {v:.3f};" for k, v in cues.items()]
    unused = [(kind, n) for kind, ns in KIND_CUES.items() if kind not in KINDS for n in ns if n not in cues]
    if unused:
        out += ["", "/// Cues of slide kinds this script does not use: never drawn, defined (with the reference film's",
                "/// values) so every slide compiles and passes its own tests."]
        out += [f"pub const {n}: f32 = {KIND_DEFAULTS[kind][n]:.3f};" for kind, n in unused]
    stage = stage_dir(".clock-")
    staged = []

    def put(final, text):
        tmp = stage / final.name
        tmp.write_text(text)
        staged.append((tmp, final))

    out += broll_and_music(rows, leads, cues, stage, staged, put)
    put(ROOT / "src/cues.rs", "\n".join(out) + "\n")
    key = FOOT_CFG.get("key", "green")
    put(ROOT / "tools/segments.txt",
        f"# film start, film end, source in-point (s), scene. Generated by tools/voice.py.\n"
        f"# take: {'none' if FACELESS else FOOT_CFG['path']}\n# key: {key} {FOOT_CFG.get('key_colour', '0x66DD09')}\n"
        + "".join(f"{a:.1f} {b:.1f} {s:.3f} {n}\n" for a, b, s, n in segs))
    # Screen scenes: which recording plays over which stretch of the film (tools/screen_plate.sh reads this).
    lines = ["# film start, film end, recording in-point (s), recording (or -), scene. Generated by tools/voice.py."]
    for (n, a, b), sc, kind in zip(rows, SCRIPT["scene"], KINDS):
        rec = sc.get("screen", "-") if kind == "screen" else "-"
        lines.append(f"{a:.1f} {b:.1f} {sc.get('screen_in', 0.0):.3f} {rec} {n}")
    put(ROOT / "tools/screens.txt", "\n".join(lines) + "\n")
    publish(staged)
    keep = {f.name for _, f in staged if f.name.startswith("music-")}
    for old in (ROOT / "runtime-media").glob("music-*.mp3"):
        if old.name not in keep:
            old.unlink()
    print("scenes: " + ", ".join(f"{n} {b - a:.1f}" for n, a, b in rows) + f" | total {total:.1f} s", file=sys.stderr)


def broll_and_music(rows, leads, cues, stage, staged, put):
    """The b-roll cut list (tools/brolls.txt), its captions, the music tracks and the lower third, as Rust consts."""
    plate = ["# film start, film end, clip in-point (s), clip (or -), scene. Generated by tools/voice.py."]
    captions = []
    for (n, a, b), sc, kind in zip(rows, SCRIPT["scene"], KINDS):
        if kind != "broll":
            plate.append(f"{a:.3f} {b:.3f} 0.000 - {n}")
            continue
        clips = sc["clips"]
        # Clip k cuts in on its cue word (a couple of frames early, as an editor cuts); the first opens the scene.
        starts = [a] + [round(a + leads[n] + cues[c["cue"]] - c.get("early", 0.05), 3) for c in clips[1:]]
        if any(s1 <= s0 for s0, s1 in zip(starts, starts[1:])) or starts[-1] >= b:
            sys.exit(f"scene {n}: its clips' cue words must come in order, each after the last, inside the scene")
        ends = starts[1:] + [b]
        for c, s, e in zip(clips, starts, ends):
            plate.append(f"{s:.3f} {e:.3f} {c.get('in', 0.0):.3f} {c['path']} {n}")
            if c.get("caption"):
                captions.append((s, e, c["caption"]))
    put(ROOT / "tools/brolls.txt", "\n".join(plate) + "\n")
    start_of = {n: a for n, a, _ in rows}
    ordered = sorted(MUSIC, key=lambda m: start_of[m.get("from", rows[0][0])])
    tracks = []
    for k, m in enumerate(ordered):
        a = start_of[m.get("from", rows[0][0])]
        e = start_of[ordered[k + 1].get("from")] if k + 1 < len(ordered) else rows[-1][2]
        f = f"music-{k + 1:02d}.mp3"
        # The same loudness as the voice lines (in stereo), starting `in` seconds into the track and cut a little past
        # its stretch, so gain_db reads as "this far under the voice" whatever the track's own mastering. A track
        # shorter than its stretch loops (the beds fade in and out, so the seam sits under the voice).
        src = ROOT / m["path"]
        loops = length(src) - m.get("in", 0.0) < e - a + 2
        # The loop repeats the track from `in`, not from its start: trim first, then loop what is left.
        repeat = ",aloop=loop=-1:size=2147483647" if loops else ""
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn",
                            "-af", f"atrim=start={m.get('in', 0.0):.3f},asetpts=PTS-STARTPTS{repeat},"
                                   "loudnorm=I=-16:TP=-1.5:LRA=11", "-t", f"{e - a + 2:.3f}",
                            "-ar", "48000", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(stage / f)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"[[music]] {m['path']}: ffmpeg failed: {r.stderr[-400:]} (no generated file was changed)")
        have = length(stage / f)
        if have < e - a:
            sys.exit(f"[[music]] {m['path']}: {have:.1f} s for a {e - a:.1f} s stretch (no generated file was changed)")
        if loops:
            print(f"[[music]] {m['path']}: shorter than its {e - a:.1f} s stretch; looped", file=sys.stderr)
        staged.append((stage / f, ROOT / "runtime-media" / f))
        tracks.append((f, a, e, m.get("gain_db", -11.0), m.get("duck_db", -4.0), m.get("fade", 1.5)))
    out = ["", "/// B-roll captions: (film second on, film second off, text), drawn over the clip.",
           f"pub const BROLL_CAPTIONS: [(f32, f32, &str); {len(captions)}] = ["]
    out += [f"    ({s:.3f}, {e:.3f}, {rust_str(t)})," for s, e, t in captions] + ["];"]
    out += ["/// Music beds: (file, film second it starts, film second it ends, gain dB against the voice, extra dB while the",
            "/// voice speaks, fade seconds). Each file is loudness-matched to the voice lines, so the gain is relative to them.",
            f"pub const MUSIC: [(&str, f32, f32, f32, f32, f32); {len(tracks)}] = ["]
    out += [f'    ("{f}", {a:.3f}, {e:.3f}, {g:.1f}, {d:.1f}, {fd:.2f}),' for f, a, e, g, d, fd in tracks] + ["];"]
    lt = (f'Some(({rust_str(PRESENTER["name"])}, {rust_str(PRESENTER.get("role", ""))}))'
          if PRESENTER.get("name") else "None")
    out += ["/// The name card (script.toml [presenter]); None draws no lower third.",
            f"pub const LOWER_THIRD: Option<(&str, &str)> = {lt};"]
    return out


if __name__ == "__main__":
    check_script()
    if "--cues-only" not in sys.argv:
        {"footage": voice_footage, "edge": voice_edge}.get(MODE, voice_eleven)()
    write_cues()
