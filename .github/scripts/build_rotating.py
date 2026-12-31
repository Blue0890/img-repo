#!/usr/bin/env python3
"""Builds station/rotating/list.json and station/rotating/sheets/ for the Blue Hub world's rotating posters.

Drop a picture in one of the folders in station/rotating/ and it joins the frames of that room:
  bar/  eclipse/  cinema/        that room's frames only
  anywhere/                      every room
A folder with four layers instead of a picture (1 back, 2 middle, 3 front, 4 text; png) becomes a deep poster.
Tall or wide is read from the picture's own shape. Take a picture out of its folder and it leaves the frames.

The world has 300 numbered addresses built in, so this gives every picture a number (numbers.json) and keeps it.
Each number has two sheets: sheets/001.jpg for PC and sheets/001-q.jpg for Quest (half the size).
Only what changed is rebuilt. Runs from .github/workflows/sheets.yml.

A sheet is one picture, bigger than the opening of a frame so that looking in from the side never shows its end:
  tall 0.90 x 1.23, wide 1.413 x 0.90 (units; a frame opening is 0.66 wide or 0.66 high). What lies past the picture is its mirror image.
A sheet with layers is 2048 x 2048: front and the masks (red middle, green front, blue text) at full size, back, middle and text colours small.
Keep the cells in step with Assets/BlueHub/Shaders/RotatingPoster.shader.
"""
import hashlib, io, json, os, re, sys
import numpy as np
from PIL import Image, ImageFilter, ImageOps

ROOT = os.environ.get("ROTATING_ROOT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "station", "rotating")
SLOTS, FORMAT = 300, "1"          # raise FORMAT when a sheet should come out differently: rebuilds all
PICS = (".jpg", ".jpeg", ".png", ".webp")
ROOMS_SKIP = {"sheets"}
TALL, WIDE = (0.90, 1.23), (1.413, 0.90)
Image.MAX_IMAGE_PIXELS = 200_000_000


def load(path):
    im = ImageOps.exif_transpose(Image.open(path))
    if im.mode in ("RGBA", "LA", "P", "PA"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (0, 0, 0)); bg.paste(im, mask=im.split()[-1]); return bg
    return im.convert("RGB")


def jpg(im, quality=90):
    b = io.BytesIO(); im.save(b, "JPEG", quality=quality, subsampling=0, optimize=True); return b.getvalue()


def flat(path):
    im = load(path); a = im.width / im.height; wide = a >= 1.0
    lo, hi, to = (1.45, 2.05, 16 / 9) if wide else (0.50, 0.76, 0.66)
    if not lo <= a <= hi:         # an odd shape: whole, on a soft blown-up copy of itself
        W, H = (1600, 900) if wide else (924, 1400)
        bg = ImageOps.fit(im, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40)); bg = Image.eval(bg, lambda v: int(v * .6))
        fg = ImageOps.contain(im, (W, H), Image.LANCZOS); bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2)); im = bg; a = W / H
    art = (0.66 * a, 0.66) if wide else (0.66, 0.66 / a)
    cu = WIDE if wide else TALL; px = (1920 if wide else 1400) / cu[0]
    w, h = min(round(art[0] * px), round(cu[0] * px)), min(round(art[1] * px), round(cu[1] * px)); W, H = round(cu[0] * px), round(cu[1] * px)
    # a very long picture reaches past the sheet: its ends are cut there
    k = max(w / im.width, h / im.height); im = im.resize((max(w, round(im.width * k)), max(h, round(im.height * k))), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2; arr = np.asarray(im.crop((l, t, l + w, t + h)))
    x, y = W - w, H - h; arr = np.pad(arr, ((y // 2, y - y // 2), (x // 2, x - x // 2), (0, 0)), mode="symmetric")
    return Image.fromarray(arr), wide, 0, (round(w / px, 4), round(h / px, 4))


def bleed(im):
    """Colours carried on under the clear parts, so that no dark rim shows at a soft edge."""
    a = np.asarray(im.convert("RGBA"), np.float32) / 255; al = a[..., 3:]; out = a[..., :3] * al; have = al.copy(); res = a[..., :3].copy(); done = al[..., 0] > 0.6
    base = Image.fromarray((np.concatenate([out, have], 2) * 255).astype(np.uint8), "RGBA")
    for r in (2, 6, 18, 54, 160):
        s = max(1, r // 4); sm = base.resize((max(1, base.width // s), max(1, base.height // s)), Image.BOX); f = [np.asarray(c.filter(ImageFilter.GaussianBlur(r / s)).resize(base.size, Image.BILINEAR), np.float32) for c in sm.split()]
        ok = (f[3] > 2) & ~done; c = np.stack([np.clip(f[i] / np.maximum(f[3], 1e-3), 0, 1) for i in range(3)], -1); res[ok] = c[ok]; done |= ok
    return Image.fromarray((np.clip(res, 0, 1) * 255).astype(np.uint8))


def layered(folder):
    f = {}
    for n in sorted(os.listdir(folder)):
        m = re.match(r"([1-4])\b", n)
        if m and n.lower().endswith(PICS): f.setdefault(int(m[1]), os.path.join(folder, n))
    if 1 not in f: raise ValueError("no '1 back' picture")
    back = load(f[1]); wide = back.width > back.height; L = [Image.open(f[i]).convert("RGBA") if i in f else Image.new("RGBA", (64, 64)) for i in (2, 3, 4)]
    S = Image.new("RGB", (2048, 2048))
    def put(im, x, y, w, h):
        if wide: x, y, w, h = y, x, h, w
        a = np.asarray(im.resize((w, h), Image.LANCZOS).convert("RGB")); S.paste(Image.fromarray(np.pad(a, ((8, 8), (8, 8), (0, 0)), mode="edge")), (x - 8, y - 8))
    big = (1378, 1008) if wide else (1008, 1378)
    put(bleed(L[1]), 8, 8, 1008, 1378); put(Image.merge("RGB", [i.resize(big, Image.LANCZOS).split()[3] for i in L]), 1032, 8, 1008, 1378)
    put(back, 8, 1402, 664, 638); put(bleed(L[0]), 688, 1402, 664, 638); put(bleed(L[2]), 1368, 1402, 664, 638)
    return S, wide, 1, (1.1733, 0.66) if wide else (0.66, 1.10)


def digest(path):
    h = hashlib.sha1(FORMAT.encode())
    for p in ([os.path.join(path, n) for n in sorted(os.listdir(path))] if os.path.isdir(path) else [path]):
        if os.path.isfile(p): h.update(os.path.basename(p).encode() if os.path.isdir(path) else b""); h.update(open(p, "rb").read())
    return h.hexdigest()[:10]


def save(path, data):
    if os.path.exists(path) and open(path, "rb").read() == data: return False
    os.makedirs(os.path.dirname(path), exist_ok=True); open(path, "wb").write(data); return True


def main():
    root = os.path.abspath(ROOT); sheets = os.path.join(root, "sheets"); nf, lf = os.path.join(root, "numbers.json"), os.path.join(root, "list.json")
    try: old = json.load(open(nf, encoding="utf-8"))
    except (OSError, ValueError): old = {}
    found = []
    for room in sorted(os.listdir(root)):
        d = os.path.join(root, room)
        if not os.path.isdir(d) or room in ROOMS_SKIP or room.startswith("."): continue
        for n in sorted(os.listdir(d), key=str.lower):
            p = os.path.join(d, n)
            if n.startswith(".") or not (os.path.isdir(p) or n.lower().endswith(PICS)): continue
            found.append((room.lower(), f"{room}/{n}", p))
    # a picture keeps its number; one moved to another room keeps it too; a new one takes the first free one
    nums, by = {}, {}
    now = {k for _, k, _ in found}
    for k, e in old.items():
        if k in now: nums[k] = e
        else: by.setdefault(e.get("v"), e)
    vs = {k: digest(p) for _, k, p in found}
    for _, k, _ in found:
        if k not in nums and vs[k] in by: nums[k] = by.pop(vs[k])
    used = {e["n"] for e in nums.values()}; free = (i for i in range(1, SLOTS + 1) if i not in used); out, keep, bad = {}, [], 0
    for room, k, p in found:
        e = dict(nums.get(k) or {}); n = e.get("n") or next(free, None)
        if n is None: print(f"::warning::FULL ({SLOTS}): {k} has no number and will not show"); bad += 1; continue
        a, b = os.path.join(sheets, f"{n:03d}.jpg"), os.path.join(sheets, f"{n:03d}-q.jpg")
        if e.get("v") != vs[k] or not (os.path.exists(a) and os.path.exists(b)):
            try: im, wide, lay, art = layered(p) if os.path.isdir(p) else flat(p)
            except Exception as x: print(f"::warning::{k} could not be read ({x}); left out"); bad += 1; continue
            save(a, jpg(im)); save(b, jpg(im.resize((im.width // 2, im.height // 2), Image.LANCZOS), 88)); e = {"n": n, "v": vs[k], "wide": int(wide), "layers": lay, "art": art}; print(f"{n:03d} {k}")
        out[k] = e; keep.append({"n": n, "name": os.path.splitext(k.split("/", 1)[1])[0], "room": room, **{x: e[x] for x in ("wide", "layers", "art", "v")}})
    keep.sort(key=lambda e: e["n"]); live = {f"{e['n']:03d}" for e in keep}
    if os.path.isdir(sheets):
        for f in os.listdir(sheets):
            if re.fullmatch(r"\d{3}(-q)?\.jpg", f) and f[:3] not in live: os.remove(os.path.join(sheets, f))
    save(nf, (json.dumps(out, indent=1, ensure_ascii=False) + "\n").encode()); save(lf, (json.dumps({"version": 1, "slots": SLOTS, "pictures": keep}, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
    t = sum(1 for e in keep if not e["wide"]); print(f"{len(keep)} pictures: {t} tall, {len(keep) - t} wide, {SLOTS - len(keep)} numbers free" + (f", {bad} left out" if bad else ""))


if __name__ == "__main__":
    main()
