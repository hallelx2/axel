"""Licensed stock for b-roll and music beds, from Mixkit (free for commercial use, no attribution, no account).

    python3 tools/stock.py videos <tag> [n]    clips for a tag, each with the licence read from its own page
    python3 tools/stock.py music <tag> [n]     tracks for a tag or genre: title, artist, length, mood
    python3 tools/stock.py fetch <stock.toml>  download everything in the manifest, refusing any clip not under the
                                               Free licence, and record each in runtime-media/broll/LICENCES.md

A manifest (scripts/hook.stock.toml is one) is what goes in git; the media does not, since Mixkit's licence lets you use the files
in a film but not hand them out on their own:

    [[clip]]
    name = "crew"                                         # saved as runtime-media/broll/crew.mp4
    mixkit = "film-crew-preparing-show-for-tv-22973"      # the slug at the end of the clip's mixkit.co address
    quality = 1080                                        # 360, 720 or 1080 (default 720: a 1080 clip is about
                                                          # 3.5 MB a second, and every byte goes to the build box)

    [[track]]
    name = "bed"                                          # saved as music/bed.mp3
    mixkit = 443                                          # the track's number (stock.py music lists them)

Mixkit marks every video Free (commercial use) or Restricted (personal, non-commercial only), so each clip's page is
read and a Restricted one is refused. All Mixkit music is under its one Free licence. For anything else (Pexels,
Pixabay, a clip you made), put the file in runtime-media/broll/ yourself and note its licence in LICENCES.md, outside
the block fetch maintains (fetch keeps every line you write there).

Each download lands under a temporary name and is renamed into place only when whole, and a .source file beside it
records which Mixkit item it is: change a manifest entry's mixkit (or quality) and the next fetch replaces the file
instead of keeping the old clip under the new clip's licence row.
"""
import html
import os
import pathlib
import re
import sys
import time
import tomllib
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
BROLL = ROOT / "runtime-media/broll"
MUSIC = ROOT / "music"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) axel-stock"}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
BEGIN, END = "<!-- stock.py fetch: begin (rewritten on every fetch) -->", "<!-- stock.py fetch: end -->"


def get(url, binary=False, tries=4, fatal=True):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                data = r.read()
            return data if binary else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):  # not published at this size: no point retrying
                if fatal:
                    sys.exit(f"could not fetch {url}: {e}")
                return None
            err = e
        except Exception as e:  # rate limits and resets: back off, then give up with the address
            err = e
        if k == tries - 1:
            if fatal:
                sys.exit(f"could not fetch {url}: {err}")
            return None
        time.sleep(2 * (k + 1))


def clip_licence(slug):
    """'videoFree', 'videoRestricted' or None, from the clip's own page (search pages mislabel it)."""
    page = get(f"https://mixkit.co/free-stock-video/{slug}/")
    m = re.search(r'"license":"https://mixkit\.co/license/#([A-Za-z]+)"', page)
    d = re.search(r'"duration":"PT(\d+)M(\d+)S"', page)
    name = re.search(r'"@type":"VideoObject"[^}]*?"name":"([^"]+)"', page)
    return (m.group(1) if m else None), (int(d.group(1)) * 60 + int(d.group(2)) if d else None), \
        (html.unescape(name.group(1)) if name else slug)


def videos(tag, n=12):
    page = get(f"https://mixkit.co/free-stock-video/{tag}/")
    slugs = list(dict.fromkeys(re.findall(r'href="/free-stock-video/([a-z0-9-]+-\d+)/"', page)))[:n]
    if not slugs:
        sys.exit(f"no clips under {tag!r}: try a single word, e.g. programmer, server-room, film-crew")
    for slug in slugs:
        lic, secs, name = clip_licence(slug)
        mark = "FREE      " if lic == "videoFree" else "RESTRICTED" if lic == "videoRestricted" else "unknown   "
        print(f"{mark} {secs or '?':>3} s  {slug}  ({name})")
        time.sleep(0.4)


def music(tag, n=12):
    path = tag if "/" in tag else f"tag/{tag}"
    page = get(f"https://mixkit.co/free-stock-music/{path}/")
    shown = 0
    for block in page.split('class="item-grid__item"')[1:]:
        m = re.search(r'data-audio-player-item-id-value="(\d+)"', block)
        if not m:
            continue
        words = [html.unescape(x.strip()) for x in re.findall(r">([^<>]{2,80})<", re.sub(r"<script.*?</script>", "", block, flags=re.S))
                 if x.strip() and x.strip() != "Download Free Music"]
        length = next((w for w in words if re.fullmatch(r"\d+:\d\d", w)), "?")
        title, artist = words[0], words[1].removeprefix("by ") if len(words) > 1 else ""
        mood = ", ".join(w for w in words[2:] if w != length)[:60]
        print(f"{m.group(1):>5}  {length:>5}  {title} by {artist}  [{mood}]")
        shown += 1
        if shown == n:
            break
    if not shown:
        sys.exit(f"no tracks under {tag!r}: try a genre such as ambient, hip-hop, downtempo, or a tag such as chill")


def dest_for(kind, name, folder, ext):
    """The file a manifest entry is saved as: a bare name inside its media folder, never a path out of it."""
    if not isinstance(name, str) or not NAME.fullmatch(name):
        sys.exit(f"{kind} name {name!r}: use letters, digits, - and _ only (it becomes {folder.name}/<name>{ext})")
    dest = (folder / f"{name}{ext}").resolve()
    if dest.parent != folder.resolve():
        sys.exit(f"{kind} {name}: resolves outside {folder}")
    return dest


def current(dest, source):
    """Whether dest is a whole download of exactly this source (its .source file says so)."""
    side = dest.with_name(dest.name + ".source")
    return dest.exists() and side.exists() and side.read_text().strip() == source


def save(dest, data, source):
    """Write to a temporary name, then rename into place: an interrupted fetch never leaves a partial file at dest."""
    part = dest.with_name(f".{dest.name}.part")
    part.write_bytes(data)
    # The old marker goes first and the new one only after the media is in place: interrupted anywhere, dest is never
    # vouched for by the wrong source, so the next fetch downloads it again.
    side = dest.with_name(dest.name + ".source")
    side.unlink(missing_ok=True)
    os.replace(part, dest)
    side.with_name(side.name + ".part").write_text(source + "\n")
    os.replace(side.with_name(side.name + ".part"), side)


def write_licences(rows):
    """Rewrite only fetch's own block of LICENCES.md, keeping every line written outside it, after each asset, so the
    record always matches what is on disk."""
    path = BROLL / "LICENCES.md"
    text = path.read_text() if path.exists() else "# Licences of the b-roll and music in this film\n\nAdd your own clips' licences outside the block below.\n"
    block = "\n".join([BEGIN,
                       "Mixkit Free licence: commercial use, no attribution required, not to be redistributed as standalone",
                       "files (https://mixkit.co/license/).", "",
                       "| File | Source | Licence |", "|---|---|---|", *rows.values(), END])
    if BEGIN in text and END in text:
        head, rest = text.split(BEGIN, 1)
        text = head + block + rest.split(END, 1)[1]
    else:
        text = text.rstrip("\n") + "\n\n" + block + "\n"
    part = path.with_name(".LICENCES.md.part")
    part.write_text(text)
    os.replace(part, path)


def fetch(manifest):
    spec = tomllib.loads(pathlib.Path(manifest).read_text())
    BROLL.mkdir(parents=True, exist_ok=True)
    MUSIC.mkdir(parents=True, exist_ok=True)
    rows = {}
    path = BROLL / "LICENCES.md"
    if path.exists() and BEGIN in (old := path.read_text()):
        # Rows of earlier fetches (other manifests) stay while their files are still here.
        for line in old.split(BEGIN, 1)[1].split(END, 1)[0].splitlines():
            m = re.match(r"\| (broll|music)/([^ |]+) \|", line)
            if m and ((BROLL if m.group(1) == "broll" else MUSIC) / m.group(2)).exists():
                rows[f"{m.group(1)}/{m.group(2)}"] = line
    for c in spec.get("clip", []):
        slug, q = c["mixkit"], int(c.get("quality", 720))
        dest = dest_for("clip", c.get("name"), BROLL, ".mp4")
        cid = slug.rsplit("-", 1)[-1]
        lic, secs, title = clip_licence(slug)
        if lic != "videoFree":
            sys.exit(f"clip {c['name']}: {slug} is under {lic or 'an unknown licence'}, not Mixkit's Free licence; pick "
                     f"another (tools/stock.py videos <tag> marks them)")
        source = f"mixkit-video {slug} {q}"
        if not current(dest, source):
            # Not every clip is published at every size, and newer ones live at another address: the sizes the clip's
            # page offers, the asked one first, then down.
            page = get(f"https://mixkit.co/free-stock-video/{slug}/")
            offered = {int(s): u for u, s in re.findall(r'(https://assets\.mixkit\.co/[^"]+?-(\d+)\.mp4)', page)}
            offered.setdefault(q, f"https://assets.mixkit.co/videos/{cid}/{cid}-{q}.mp4")
            for size in sorted((s for s in offered if s <= q), reverse=True):
                data = get(offered[size], binary=True, fatal=False)
                if data:
                    save(dest, data, source)
                    break
            else:
                sys.exit(f"clip {c['name']}: {slug} has no download at {q}p or below")
        print(f"clip  {dest.relative_to(ROOT)}  {dest.stat().st_size / 1e6:5.1f} MB  {secs} s  {title}", file=sys.stderr)
        rows[f"broll/{dest.name}"] = f"| broll/{dest.name} | [{title}](https://mixkit.co/free-stock-video/{slug}/) | Mixkit Video Free |"
        write_licences(rows)
    for t in spec.get("track", []):
        tid = int(t["mixkit"])
        dest = dest_for("track", t.get("name"), MUSIC, ".mp3")
        source = f"mixkit-music {tid}"
        if not current(dest, source):
            save(dest, get(f"https://assets.mixkit.co/music/{tid}/{tid}.mp3", binary=True), source)
        print(f"track {dest.relative_to(ROOT)}  {dest.stat().st_size / 1e6:5.1f} MB  mixkit music {tid}", file=sys.stderr)
        rows[f"music/{dest.name}"] = f"| music/{dest.name} | Mixkit music {tid} | Mixkit Stock Music Free |"
        write_licences(rows)
    write_licences(rows)
    print(BROLL / "LICENCES.md")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        sys.exit(__doc__)
    if a[0] == "videos" and len(a) > 1:
        videos(a[1], int(a[2]) if len(a) > 2 else 12)
    elif a[0] == "music" and len(a) > 1:
        music(a[1], int(a[2]) if len(a) > 2 else 12)
    elif a[0] == "fetch" and len(a) > 1:
        fetch(a[1])
    else:
        sys.exit(__doc__)
