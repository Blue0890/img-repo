#!/usr/bin/env python3
"""Builds station/feed.json and the picture sheets in station/sheets/ for the Blue Hub world.

The world may only download one picture every 5 seconds, so instead of one download per photo it fetches a few
"sheets": each sheet is one picture with several photos laid out on it, and feed.json says where each photo sits
on its sheet. feed.json also carries the events and the world text, so the world needs one text download, and a
version tag per sheet, so a world that is already open notices a change and fetches only the sheet that changed.

You keep uploading single files exactly as before (photos/01.jpg, shame/04.jpg, posters/02.jpg); this script
stitches them. It runs from .github/workflows/sheets.yml (when you upload) and events.yml (when an event changes).
The old single files and events.json / world.json are left alone: worlds uploaded before the sheets still read them.

Sheets (all at most 2048 px, VRChat's limit):
  photos-a.jpg  photo frames 01-04, 1024 x 768 each (2 x 2)
  photos-b.jpg  photo frames 05-08
  shame.jpg     the wall of shame: 01-03 wide (16:9, 682 x 384), 04-06 tall (9:16, 682 x 1212)
  flyers.jpg    the event board's flyers 1-6, each fitted into a 682 x 1024 cell (3 x 2), shape kept
  poster-01.jpg ... one per big poster (posters/01.jpg ...), full size up to 2048 on the long side

A photo is stretched to its slot, as the world always did (crop it to the slot's shape first).
Only files whose content changes are rewritten, so nothing is committed when nothing changed.
"""
import hashlib
import io
import json
import os
import re

from PIL import Image, ImageOps

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ST = os.path.join(ROOT, "station")
OUT = os.path.join(ST, "sheets")
FEED = os.path.join(ST, "feed.json")
QUALITY = 88
MAX = 2048
POSTERS = 11       # 01-03 the Eclipse room's light boxes, 04-11 the Cinema lobby's poster boxes (2026-11-30)


def load_json(name, default):
    p = os.path.join(ST, name)
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return default


def open_rgb(path):
    try:
        im = Image.open(path)
        im = ImageOps.exif_transpose(im)      # phone photos: respect their rotation
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (0, 0, 0))
            bg.paste(im, mask=im.split()[-1])
            return bg
        return im.convert("RGB")
    except (OSError, ValueError):
        return None


def jpeg_bytes(im):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=QUALITY, optimize=True, progressive=False)
    return buf.getvalue()


def write_if_changed(path, data):
    if os.path.exists(path):
        with open(path, "rb") as fh:
            if fh.read() == data:
                return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    return True


def version(data):
    return hashlib.sha1(data).hexdigest()[:10]


def rect(x, y, w, h, W, H):
    """Unity-style rectangle on the sheet: [u, v, width, height] in 0..1, v measured from the bottom."""
    return [round(x / W, 6), round(1 - (y + h) / H, 6), round(w / W, 6), round(h / H, 6)]


def sheet(name, W, H, cells, fit=False):
    """cells: list of (key, file path, x, y, w, h). Returns the sheet entry for feed.json, or None if empty."""
    canvas = Image.new("RGB", (W, H), (0, 0, 0))
    items = {}
    for key, path, x, y, w, h in cells:
        im = open_rgb(path) if path and os.path.exists(path) else None
        if im is None:
            continue
        if fit:   # keep the picture's shape inside the cell (flyers)
            s = min(w / im.width, h / im.height)
            iw, ih = max(1, round(im.width * s)), max(1, round(im.height * s))
            ix, iy = x + (w - iw) // 2, y + (h - ih) // 2
        else:     # stretch to the slot (photo frames, wall of shame)
            iw, ih, ix, iy = w, h, x, y
        canvas.paste(im.resize((iw, ih), Image.LANCZOS), (ix, iy))
        items[key] = {"r": rect(ix, iy, iw, ih, W, H), "a": round(im.width / im.height if fit else w / h, 4)}
    path = os.path.join(OUT, name + ".jpg")
    if not items:
        if os.path.exists(path):
            os.remove(path)
        return None
    data = jpeg_bytes(canvas)
    if write_if_changed(path, data):
        print(f"sheets/{name}.jpg rebuilt ({len(items)} picture(s))")
    with open(path, "rb") as fh:
        data = fh.read()
    return {"file": f"sheets/{name}.jpg", "v": version(data), "items": items}


def poster(n):
    key = f"{n:02d}"
    src = None
    for ext in ("jpg", "jpeg", "png", "JPG", "JPEG", "PNG"):
        p = os.path.join(ST, "posters", f"{key}.{ext}")
        if os.path.exists(p):
            src = p
            break
    path = os.path.join(OUT, f"poster-{key}.jpg")
    im = open_rgb(src) if src else None
    if im is None:
        if os.path.exists(path):
            os.remove(path)
        return None
    if max(im.size) > MAX:
        im.thumbnail((MAX, MAX), Image.LANCZOS)
    data = jpeg_bytes(im)
    if write_if_changed(path, data):
        print(f"sheets/poster-{key}.jpg rebuilt")
    return {"file": f"sheets/poster-{key}.jpg", "v": version(data), "items": {key: {"r": [0, 0, 1, 1], "a": round(im.width / im.height, 4)}}}


def build():
    events = load_json("events.json", {"events": []})
    world = load_json("world.json", {})

    sheets = {}
    ph = os.path.join(ST, "photos")
    for name, keys in (("photos-a", ["01", "02", "03", "04"]), ("photos-b", ["05", "06", "07", "08"])):
        cells = [(k, os.path.join(ph, k + ".jpg"), (i % 2) * 1024, (i // 2) * 768, 1024, 768) for i, k in enumerate(keys)]
        sheets[name] = sheet(name, 2048, 1536, cells)

    sh = os.path.join(ST, "shame")
    cells = [(f"{i + 1:02d}", os.path.join(sh, f"{i + 1:02d}.jpg"), i * 683, 0, 682, 384) for i in range(3)]
    cells += [(f"{i + 4:02d}", os.path.join(sh, f"{i + 4:02d}.jpg"), i * 683, 388, 682, 1212) for i in range(3)]
    sheets["shame"] = sheet("shame", 2048, 1600, cells)

    # flyers, keyed by their slot number on the board (events.json "flyer": "flyers/3.jpg" -> "3")
    fl = []
    for e in events.get("events", []):
        m = re.fullmatch(r"flyers/(\d+)\.jpg", e.get("flyer") or "")
        if m:
            n = int(m[1])
            if 1 <= n <= 6:
                fl.append((str(n), os.path.join(ST, "flyers", f"{n}.jpg"), ((n - 1) % 3) * 683, ((n - 1) // 3) * 1024, 682, 1024))
    sheets["flyers"] = sheet("flyers", 2048, 2048, fl, fit=True)

    for n in range(1, POSTERS + 1):
        sheets[f"poster-{n:02d}"] = poster(n)

    feed = {
        "version": 2,
        "updated": events.get("updated", ""),
        "events": events.get("events", []),
        "world": world,
        "sheets": {k: v for k, v in sheets.items() if v},
    }
    data = (json.dumps(feed, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    print("feed.json " + ("updated" if write_if_changed(FEED, data) else "unchanged"))


if __name__ == "__main__":
    build()
