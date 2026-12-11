#!/usr/bin/env python3
"""Builds the Fifth Star listening room's record crate (station/vinyl/) from the repo's open "record" issues.

Runs in GitHub Actions (see .github/workflows/records.yml). Only issues opened by people in ALLOWED_AUTHORS count;
anything else is ignored, so only those people can put records in the crate.

What it writes (all published by GitHub Pages, which VRChat trusts for pictures and text):
  station/vinyl/records.json       the crate: one entry per record (slot, title, artist, song, pictures, sheet spot)
  station/vinyl/sleeves/NNN.jpg    each record's sleeve, 1024 x 1024
  station/vinyl/discs/NNN.jpg      each record's disc art, 1024 x 1024 (a picture disc or a centre label)
  station/vinyl/sheets/sleeves-K.jpg  every sleeve shrunk to 256 x 256, 64 to a 2048 sheet (8 x 8), so the
                                   world fills the whole record wall with 4 downloads instead of 200
  station/vinyl/state.json         the robot's notes (which issue owns which slot, where its pictures came from)

Slots are fixed: a record keeps its slot (001-200) until its issue is closed; the next new record takes the
lowest free slot. The world bakes each slot's song link at upload time (VRChat cannot make a playable link
from text while the world runs); the pictures, names and sheets update live.

Env:
  GITHUB_TOKEN, GITHUB_REPOSITORY  - set by Actions
  ALLOWED_AUTHORS                  - comma-separated GitHub logins
  RECORD_ISSUE                     - issue number that triggered the run (optional; gets a status comment)
  ISSUES_FILE                      - read issues (and their "_comments") from this JSON file instead of the API
"""
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from PIL import Image, ImageDraw, ImageOps

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VINYL = os.path.join(ROOT, "station", "vinyl")
SLEEVES = os.path.join(VINYL, "sleeves")
DISCS = os.path.join(VINYL, "discs")
SHEETS = os.path.join(VINYL, "sheets")
RECORDS_JSON = os.path.join(VINYL, "records.json")
STATE_JSON = os.path.join(VINYL, "state.json")

CAP = 200            # slots in the crate (her call, 12-10: "a 200 cap is probably good currently")
FULL = 1024          # px, a sleeve or disc on its own (VRChat allows up to 2048; smaller = less memory)
CELL = 256           # px, a sleeve on a sheet
GRID = 8             # cells per side of a sheet: 8 x 8 x 256 = 2048, VRChat's limit
PER_SHEET = GRID * GRID
SHEET_COUNT = (CAP + PER_SHEET - 1) // PER_SHEET
EMPTY = (11, 16, 48)  # an empty cell: the Fifth Star's midnight navy
QUALITY = 88
LABEL = "record"
MARKER = "<!-- blue-crate-bot -->"

TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "Blue0890/img-repo")
ALLOWED = {a.strip().lower() for a in os.environ.get("ALLOWED_AUTHORS", "Blue0890").split(",") if a.strip()}
LOCAL = bool(os.environ.get("ISSUES_FILE"))
API = "https://api.github.com"

DISC_KINDS = {"full": "picture", "centre": "label", "center": "label", "label": "label", "none": "none"}


# ---------------------------------------------------------------- GitHub API

def api(path, method="GET", body=None):
    req = urllib.request.Request(API + path, method=method)
    req.add_header("Accept", "application/vnd.github+json")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, data=data, timeout=30) as r:
        txt = r.read().decode()
        return json.loads(txt) if txt else None


def ensure_label():
    """The form can only tag issues with a label that exists; make it once."""
    if LOCAL or not TOKEN:
        return
    try:
        api(f"/repos/{REPO}/labels", "POST", {"name": LABEL, "color": "1b2a6b",
                                             "description": "A record in the Fifth Star listening room"})
    except urllib.error.HTTPError as e:
        if e.code != 422:          # 422 = it already exists
            print(f"label: {e}", file=sys.stderr)


def open_record_issues():
    if LOCAL:
        with open(os.environ["ISSUES_FILE"]) as f:
            return json.load(f)
    out, page = [], 1
    while True:
        batch = api(f"/repos/{REPO}/issues?state=open&per_page=100&page={page}")
        for i in batch:
            if "pull_request" in i:
                continue
            labels = {l["name"] for l in i.get("labels", [])}
            if LABEL in labels or re.match(r"\s*record\s*:", i.get("title") or "", re.I):
                out.append(i)
        if len(batch) < 100:
            return out
        page += 1


def issue_comments(issue):
    if LOCAL:
        return issue.get("_comments", [])
    if not issue.get("comments"):
        return []
    return api(f"/repos/{REPO}/issues/{issue['number']}/comments?per_page=100")


def set_status_comment(number, text):
    """Keeps one bot comment per issue up to date instead of piling up new ones."""
    if LOCAL or not TOKEN:
        print(f"[comment #{number}]\n{text}\n")
        return
    body = f"{MARKER}\n{text}"
    for c in api(f"/repos/{REPO}/issues/{number}/comments?per_page=100"):
        if MARKER in (c.get("body") or ""):
            api(f"/repos/{REPO}/issues/comments/{c['id']}", "PATCH", {"body": body})
            return
    api(f"/repos/{REPO}/issues/{number}/comments", "POST", {"body": body})


# ---------------------------------------------------------------- parsing

def form_fields(body):
    """Issue forms render as '### Label\\n\\nvalue' blocks."""
    fields = {}
    body = re.sub(r"\s*-{3,}\s*_Generated by \[[^\]]*\]\([^)]*\)_\s*$", "", body or "")
    for block in re.split(r"^###\s+", body, flags=re.M)[1:]:
        label, _, value = block.partition("\n")
        value = value.strip()
        if value == "_No response_":
            value = ""
        fields[label.strip().lower()] = value
    return fields


def first_image_url(s):
    m = re.search(r"!\[[^\]]*\]\((\S+?)\)", s or "") or re.search(r"<img[^>]+src=\"([^\"]+)\"", s or "")
    if m:
        return m[1]
    m = re.search(r"https?://\S+\.(?:png|jpe?g|webp|gif)\b", s or "", re.I) or \
        re.search(r"https://github\.com/user-attachments/assets/[0-9a-fA-F-]+", s or "")
    return m[0] if m else ""


def disc_kind(s):
    s = (s or "").lower()
    for key, kind in DISC_KINDS.items():
        if key in s:
            return kind
    return "picture"


def clean_text(s, n):
    return re.sub(r"\s+", " ", (s or "").replace("​", "")).strip()[:n]


def resolve(url):
    """Follows a short link to where it lands (on.soundcloud.com, youtu.be stay checkable)."""
    if LOCAL:
        return url
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0 blue-crate"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.geturl()
    except Exception:  # noqa: BLE001
        return url


def check_song(raw):
    """Returns (link, problem). VRChat's video player only plays links from its allowlist without asking."""
    raw = (raw or "").strip()
    if not raw:
        return "", ""
    m = re.search(r"https?://\S+", raw)
    if not m:
        return "", f'"{clean_text(raw, 60)}" doesn\'t look like a link. Paste the full soundcloud.com address.'
    url = m[0].rstrip(".,>)")
    host = urllib.parse.urlparse(url).hostname or ""
    if host == "on.soundcloud.com":
        url = resolve(url)
        host = urllib.parse.urlparse(url).hostname or ""
    p = urllib.parse.urlparse(url)
    if host in ("soundcloud.com", "www.soundcloud.com", "m.soundcloud.com"):
        path = p.path.rstrip("/")
        if path.count("/") < 2:
            return "", "That SoundCloud link points to a profile, not a track. Open the track and copy its link."
        return f"https://soundcloud.com{path}", ""      # VRChat's list has soundcloud.com, not www. or m.
    if host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"):
        return url, ("YouTube links work, but SoundCloud is the house rule (YouTube keeps breaking video "
                     "players). It's in the crate; swap it for a SoundCloud link if you can.")
    return "", (f"VRChat won't play links from {host} without every guest changing a setting. "
                "Use a soundcloud.com link.")


# ---------------------------------------------------------------- pictures

def fetch(url):
    if url.startswith("file://") or os.path.isfile(url):
        with open(url.replace("file://", ""), "rb") as f:
            return f.read()
    last = None
    for auth in (False, True):        # attachment links redirect to signed storage; token only for GitHub itself
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "blue-crate"})
            if auth and TOKEN:
                req.add_header("Authorization", f"Bearer {TOKEN}")
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
    raise last


def square(data, size):
    im = Image.open(io.BytesIO(data))
    im.seek(0)
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (0, 0, 0))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    im = im.convert("RGB")
    return ImageOps.fit(im, (size, size), Image.LANCZOS, centering=(0.5, 0.5))


def disc_image(data):
    """Square, with everything outside the circle black (the world masks the hole and the edge itself)."""
    im = square(data, FULL)
    mask = Image.new("L", (FULL * 2, FULL * 2), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, FULL * 2 - 1, FULL * 2 - 1), fill=255)
    mask = mask.resize((FULL, FULL), Image.LANCZOS)
    out = Image.new("RGB", (FULL, FULL), (0, 0, 0))
    out.paste(im, mask=mask)
    return out


def save_jpg(im, path):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=QUALITY, optimize=True, progressive=False)
    data = buf.getvalue()
    if os.path.exists(path) and open(path, "rb").read() == data:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return True


def file_hash(path):
    if not os.path.exists(path):
        return ""
    return hashlib.sha1(open(path, "rb").read()).hexdigest()[:10]


def rm(path):
    if os.path.exists(path):
        os.remove(path)


# ---------------------------------------------------------------- main

def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def write_if_changed(path, obj, ignore=("updated",)):
    old = load(path, None)
    strip = lambda o: {k: v for k, v in (o or {}).items() if k not in ignore}  # noqa: E731
    if old is not None and strip(old) == strip(obj):
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.write("\n")
    return True


def cell_rect(slot):
    """Where a slot sits on its sheet: [u, v, w, h] in Unity UVs (v counted from the bottom)."""
    i = (slot - 1) % PER_SHEET
    col, row = i % GRID, i // GRID
    w = 1.0 / GRID
    return [round(col * w, 6), round(1.0 - (row + 1) * w, 6), w, w]


def build():
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ensure_label()
    state = load(STATE_JSON, {"slots": {}, "issues": {}})
    slots = {int(k): v for k, v in state.get("slots", {}).items()}       # issue -> slot
    seen = {int(k): v for k, v in state.get("issues", {}).items()}      # issue -> {updated, sleeveSrc, discSrc}
    problems, notes = {}, {}

    issues = {}
    for i in open_record_issues():
        if i["user"]["login"].lower() in ALLOWED:
            issues[i["number"]] = i

    # Closed (or no longer allowed) issues give their slot back. A freed slot goes to the back of the line:
    # the world keeps the old song baked into that slot until Blue's next upload, so a fresh slot is safer.
    retired = [s for s in state.get("retired", []) if s not in slots.values()]
    for num in [n for n in slots if n not in issues]:
        s = slots.pop(num)
        seen.pop(num, None)
        retired.append(s)
        rm(os.path.join(SLEEVES, f"{s:03d}.jpg"))
        rm(os.path.join(DISCS, f"{s:03d}.jpg"))
    # New issues take the lowest never-used slot (oldest issue first); only when those run out, the longest-freed one.
    for num in sorted(issues):
        if num in slots:
            continue
        taken = set(slots.values())
        fresh = [s for s in range(1, CAP + 1) if s not in taken and s not in retired]
        free = fresh + [s for s in retired if s not in taken]
        if free and free[0] in retired:
            retired.remove(free[0])
        if not free:
            problems[num] = (f"The crate is full ({CAP} records). Close a record you can live without, "
                             "or ask Blue to raise the cap.")
            continue
        slots[num] = free[0]

    old_records = {r["issue"]: r for r in load(RECORDS_JSON, {}).get("records", [])}
    records = []
    for num, slot in sorted(slots.items(), key=lambda kv: kv[1]):
        issue = issues[num]
        f = form_fields(issue.get("body"))
        prev = seen.get(num, {})
        changed = prev.get("updated") != issue.get("updated_at") or num not in old_records

        title = clean_text(f.get("title") or re.sub(r"^\s*record\s*:\s*", "", issue["title"], flags=re.I), 80)
        if not title:
            title = "Untitled"
            problems.setdefault(num, "The record has no title, so it shows as Untitled. Edit the issue to add one.")
        kind = disc_kind(f.get("disc art is"))
        song, song_note = check_song(f.get("soundcloud link"))
        if song_note:
            (notes if song else problems).setdefault(num, song_note)

        sleeve_src = first_image_url(f.get("sleeve art"))
        disc_src = first_image_url(f.get("disc art"))
        if changed:
            for c in issue_comments(issue):       # oldest first, so the newest picture wins
                if c["user"]["login"].lower() not in ALLOWED or MARKER in (c.get("body") or ""):
                    continue
                url = first_image_url(c.get("body"))
                if url:
                    if re.search(r"\bdisc\b|\blabel\b|\bdisk\b", c.get("body") or "", re.I):
                        disc_src = url
                    else:
                        sleeve_src = url
        else:
            sleeve_src = prev.get("sleeveSrc", sleeve_src)
            disc_src = prev.get("discSrc", disc_src)

        sp, dp = os.path.join(SLEEVES, f"{slot:03d}.jpg"), os.path.join(DISCS, f"{slot:03d}.jpg")
        if not sleeve_src:
            rm(sp)
        elif sleeve_src != prev.get("sleeveSrc") or not os.path.exists(sp):
            try:
                save_jpg(square(fetch(sleeve_src), FULL), sp)
            except Exception as e:  # noqa: BLE001
                problems.setdefault(num, f"I couldn't load the sleeve picture ({e}). Try uploading it again.")
                sleeve_src = prev.get("sleeveSrc", "")
        if kind == "none" or not disc_src:
            rm(dp)
        elif disc_src != prev.get("discSrc") or not os.path.exists(dp):
            try:
                save_jpg(disc_image(fetch(disc_src)), dp)
            except Exception as e:  # noqa: BLE001
                problems.setdefault(num, f"I couldn't load the disc picture ({e}). Try uploading it again.")
                disc_src = prev.get("discSrc", "")
        if kind != "none" and not os.path.exists(dp):
            notes.setdefault(num, "No disc art yet, so it plays as plain black vinyl.")

        seen[num] = {"updated": issue.get("updated_at"), "sleeveSrc": sleeve_src, "discSrc": disc_src}
        records.append({
            "slot": slot,
            "issue": num,
            "title": title,
            "artist": clean_text(f.get("artist"), 60),
            "song": song,
            "disc": kind if os.path.exists(dp) or kind == "none" else "none",
            "sleeve": f"sleeves/{slot:03d}.jpg" if os.path.exists(sp) else "",
            "discArt": f"discs/{slot:03d}.jpg" if os.path.exists(dp) else "",
            "v": (file_hash(sp) + file_hash(dp))[:12],
            "sheet": (slot - 1) // PER_SHEET + 1,
            "r": cell_rect(slot),
            "by": issue["user"]["login"],
        })

    # Sheets: rebuild one only when a sleeve on it changed.
    old = load(RECORDS_JSON, {})
    old_sheets = {s["file"]: s for s in old.get("sheets", [])}
    sheets = []
    by_slot = {r["slot"]: r for r in records}
    for k in range(1, SHEET_COUNT + 1):
        name = f"sheets/sleeves-{k}.jpg"
        path = os.path.join(VINYL, name)
        first = (k - 1) * PER_SHEET + 1
        span = range(first, min(first + PER_SHEET, CAP + 1))
        key = "".join(f"{s}:{file_hash(os.path.join(SLEEVES, f'{s:03d}.jpg'))};"
                      for s in span if s in by_slot and os.path.exists(os.path.join(SLEEVES, f"{s:03d}.jpg")))
        if not key:                       # nothing on this sheet yet: no file, nothing for the world to fetch
            rm(path)
            sheets.append({"file": name, "v": "", "slots": [span.start, span.stop - 1]})
            continue
        v = hashlib.sha1(key.encode()).hexdigest()[:10]
        if old_sheets.get(name, {}).get("v") != v or not os.path.exists(path):
            sheet = Image.new("RGB", (GRID * CELL, GRID * CELL), EMPTY)
            for s in span:
                p = os.path.join(SLEEVES, f"{s:03d}.jpg")
                if s in by_slot and os.path.exists(p):
                    i = s - first
                    sheet.paste(Image.open(p).convert("RGB").resize((CELL, CELL), Image.LANCZOS),
                                ((i % GRID) * CELL, (i // GRID) * CELL))
            save_jpg(sheet, path)
        sheets.append({"file": name, "v": v, "slots": [span.start, span.stop - 1]})

    out = {
        "version": 1,
        "updated": now,
        "cap": CAP,
        "count": len(records),
        "grid": GRID,
        "sheets": sheets,
        "records": records,
    }
    if write_if_changed(RECORDS_JSON, out):
        print(f"records.json updated: {len(records)} record(s)")
    else:
        print("records.json unchanged")
    write_if_changed(STATE_JSON, {"slots": {str(k): v for k, v in sorted(slots.items())},
                                  "retired": retired,
                                  "issues": {str(k): v for k, v in sorted(seen.items())}}, ignore=())

    # Status comment on the issue that triggered this run (only for allowed people).
    trig = os.environ.get("RECORD_ISSUE")
    if trig and trig.isdigit() and int(trig) in issues:
        n = int(trig)
        r = next((x for x in records if x["issue"] == n), None)
        if not r:
            set_status_comment(n, f"**Not in the crate yet.** {problems.get(n, '')}\n\nEdit this page to fix it.")
        else:
            disc = {"picture": "picture disc", "label": "centre label", "none": "plain black vinyl"}[r["disc"]]
            lines = [
                f"**In the crate, slot {r['slot']:03d}.** The world and the crate page pick it up within a few minutes.",
                "",
                f"- **{r['title']}**" + (f" by {r['artist']}" if r["artist"] else ""),
                f"- Sleeve: {'yes' if r['sleeve'] else 'none yet (a plain sleeve with the title)'}",
                f"- Disc: {disc}",
                f"- Song: {'yes, plays after the next world upload' if r['song'] else 'none yet'}",
            ]
            for msg in (problems.get(n), notes.get(n)):
                if msg:
                    lines.append(f"\nNote: {msg}")
            set_status_comment(n, "\n".join(lines))
    for n, msg in problems.items():
        print(f"#{n}: {msg}", file=sys.stderr)


if __name__ == "__main__":
    build()
