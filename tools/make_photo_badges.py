"""Turns console photos into the "photo" badges: background removed, trimmed, shrunk.

    python tools/make_photo_badges.py <folder with <console id>.png|jpg>   (needs: pip install pillow numpy)
    python tools/make_photo_badges.py --casings     recolor the photos already there -> photo/casings/<casing>/<id>.webp

Use photos on a transparent or plain white background, with a license that allows it, and list each one in
consoles/badges/photo/CREDITS.md. The app itself doesn't need this script.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "consoles" / "badges" / "photo"
SIZE, PAD = (400, 280), 4
KEY = (255, 0, 255)
# White that the outside can't reach (inside a cable loop): a point in it, as a fraction of the trimmed photo.
HOLES = {"n64": [(.303, .70)], "snes": [(.128, .528)]}

CASINGS = json.loads((OUT.parents[1] / "casings.json").read_text(encoding="utf-8"))["casings"]
# The biggest face of each console (back left, back right, front right, front left; 0..1 across the badge):
# where the insides show through a see-through casing.
FACES = {
    "atari2600": [(0.398, 0.087), (0.969, 0.436), (0.776, 0.869), (0.163, 0.461)],
    "dreamcast": [(0.633, 0.034), (0.986, 0.275), (0.724, 0.755), (0.373, 0.446)],
    "gameboy": [(0.365, 0.025), (0.968, 0.157), (0.652, 0.972), (0.019, 0.818)],
    "gamecube": [(0.694, 0.018), (0.986, 0.201), (0.694, 0.467), (0.435, 0.237)],
    "genesis": [(0.5, 0.039), (0.986, 0.234), (0.816, 0.745), (0.347, 0.575)],
    "n64": [(0.602, 0.037), (0.98, 0.221), (0.755, 0.658), (0.388, 0.405)],
    "neogeo": [(0.602, 0.044), (0.99, 0.458), (0.827, 0.826), (0.439, 0.521)],
    "nes": [(0.531, 0.027), (0.99, 0.292), (0.704, 0.642), (0.286, 0.37)],
    "ps1": [(0.48, 0.032), (0.98, 0.27), (0.827, 0.81), (0.327, 0.54)],
    "ps2": [(0.48, 0.041), (0.99, 0.339), (0.878, 0.75), (0.337, 0.391)],
    "saturn": [(0.48, 0.03), (0.99, 0.245), (0.776, 0.822), (0.239, 0.487)],
    "segacd": [(0.235, 0.028), (0.986, 0.322), (0.888, 0.818), (0.02, 0.5)],
    "sms": [(0.224, 0.03), (0.945, 0.275), (0.827, 0.671), (0.076, 0.426)],
    "snes": [(0.602, 0.033), (0.986, 0.222), (0.745, 0.766), (0.357, 0.515)],
    "tg16": [(0.255, 0.026), (0.986, 0.153), (0.929, 0.584), (0.102, 0.376)],
    "wii": [(0.219, 0.031), (0.751, 0.055), (0.731, 0.492), (0.219, 0.692)],
    "xbox": [(0.48, 0.032), (0.99, 0.293), (0.786, 0.698), (0.276, 0.338)],
    "xbox360": [(0.344, 0.185), (0.836, 0.062), (0.826, 0.677), (0.344, 0.969)],
}
# Things standing in front of that face.
IN_FRONT = {
    "wii": [(0.387, 0.231), (0.489, 0.197), (0.536, 0.222), (0.751, 0.785), (0.59, 0.855)],
    "xbox360": [(0.381, 0.892), (0.436, 0.708), (0.551, 0.652), (0.872, 0.652), (0.987, 0.862), (0.895, 0.969), (0.413, 0.969)],
}
DISC = {"segacd", "saturn", "ps1", "dreamcast", "ps2", "gamecube", "xbox", "xbox360", "wii"}


def clear(img: Image.Image, seeds, thresh: int) -> Image.Image:
    """Make the flat area around each seed transparent."""
    rgb = img.convert("RGB")
    for seed in seeds:
        ImageDraw.floodfill(rgb, seed, KEY, thresh=thresh)
    keep = ~(np.asarray(rgb) == KEY).all(2)
    mask = Image.fromarray((keep * 255).astype("uint8")).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(.8))
    alpha = np.minimum(np.asarray(mask), np.asarray(img.getchannel("A")))
    img.putalpha(Image.fromarray(alpha))
    return img


def trim(img: Image.Image) -> Image.Image:
    ys, xs = np.where(np.asarray(img)[..., 3] > 40)
    return img.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


# Real photos of a special edition (casing, console), used instead of recoloring. Not remade by --casings.
REAL = {("ocean", "ps2"), ("smoke", "xbox"), ("smoke", "dreamcast"), ("clear", "gamecube")}


def finish(img: Image.Image) -> Image.Image:
    """Shrink, and add a hairline light rim, so black consoles stand out on dark tiles."""
    img.thumbnail(SIZE, Image.LANCZOS)
    mask = Image.new("L", (img.width + 2 * PAD, img.height + 2 * PAD))
    mask.paste(img.getchannel("A"), (PAD, PAD))
    out = Image.new("RGBA", mask.size, (225, 230, 255, 0))
    out.putalpha(mask.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(.6)).point(lambda v: int(v * .6)))
    top = Image.new("RGBA", mask.size)
    top.paste(img, (PAD, PAD))
    out.alpha_composite(top)
    return out


def cut(path: Path) -> Image.Image:
    img = Image.open(path).convert("RGBA")
    if img.getpixel((2, 2))[3] > 250:                       # white background, not a transparent one
        framed = Image.new("RGBA", (img.width + 4, img.height + 4), "white")
        framed.paste(img, (2, 2))
        img = clear(framed, [(0, 0)], 12 if path.stem == "snes" else 22)
    img = trim(img)
    if path.stem in HOLES:
        img = clear(img, [(int(x * img.width), int(y * img.height)) for x, y in HOLES[path.stem]], 22)
    return finish(img)


def insides(disc: bool) -> Image.Image:
    """A made-up circuit board with a drive or cartridge slot, chips and wiring."""
    im = Image.new("RGB", (600, 400), "#1d7a50")
    d = ImageDraw.Draw(im)
    for y in range(14, 400, 26):
        d.line([(10, y), (120 + y % 90, y), (150 + y % 90, y + 18), (590, y + 18)], fill="#43b07b", width=3)
    if disc:
        d.rounded_rectangle((165, 40, 445, 320), 16, fill="#a3acb5", outline="#e8edf0", width=6)
        d.ellipse((195, 70, 415, 290), fill="#c9d0d6", outline="#7b858f", width=5)
        d.ellipse((275, 150, 335, 210), fill="#2a3038", outline="#eef2f4", width=6)
        d.line([(330, 200), (420, 300)], fill="#2a3038", width=14)
    else:
        d.rounded_rectangle((130, 110, 470, 230), 10, fill="#aab3bb", outline="#eef2f4", width=6)
        d.rectangle((155, 140, 445, 200), fill="#22272e")
        for x in range(165, 440, 18):
            d.rectangle((x, 148, x + 9, 192), fill="#ecbd52")
    for box in ((30, 60, 120, 140), (40, 230, 110, 300), (500, 220, 580, 320), (200, 338, 290, 385), (330, 338, 380, 385)):
        d.rectangle(box, fill="#14171c", outline="#59626c", width=4)
    for x in range(492, 590, 16):
        d.rectangle((x, 40, x + 8, 170), fill="#eef2f4")
    for x, c in ((420, "#ecbd52"), (450, "#d2563f"), (480, "#ecbd52"), (140, "#3a8fe0"), (165, "#d2563f")):
        d.ellipse((x, 350, x + 24, 374), fill=c, outline="#14171c", width=3)
    return im


def onto(im: Image.Image, face, size) -> tuple[np.ndarray, np.ndarray]:
    """Lay a flat picture on a face of the console, in perspective; also returns where it lies (0..1)."""
    w, h = im.size
    rows, rhs = [], []
    for (x, y), (u, v) in zip([(a * size[0], b * size[1]) for a, b in face], [(0, 0), (w, 0), (w, h), (0, h)]):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        rhs += [u, v]
    k = np.linalg.solve(np.array(rows, float), np.array(rhs, float))
    lay = im.convert("RGBA").transform(size, Image.PERSPECTIVE, list(k), Image.BICUBIC)
    a = np.asarray(lay, float) / 255
    where = np.asarray(lay.getchannel("A").filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(3)), float) / 255
    return a[..., :3], where[..., None]


def recase(img: Image.Image, console: str, casing: dict) -> Image.Image:
    """Swap the plastic's color; buttons, labels and lights (anything colorful) stay."""
    a = np.asarray(img, float) / 255
    rgb, alpha = a[..., :3], a[..., 3:]
    luma = rgb @ [.299, .587, .114]
    top, low = rgb.max(2), rgb.min(2)
    sat = (top - low) / np.maximum(top, .12)
    if console == "gamecube":                                   # purple plastic
        purple = (rgb[..., 2] >= top - .01) & (rgb[..., 0] > rgb[..., 1] - .03)
        sat = np.where(purple, 0, sat)
    shell = np.clip((.42 - sat) / .14, 0, 1)
    shell = np.asarray(Image.fromarray((shell * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(.7)), float)[..., None] / 255
    seen = luma[(alpha[..., 0] > .9) & (shell[..., 0] > .9)]
    lo, mid, hi = np.percentile(seen, [3, 55, 98])
    # 0 = the darkest slots, .62 = ordinary plastic, 1 = highlights
    t = np.interp(luma, [lo * .6, mid, max(hi, mid + .12), 1.01], [0, .62, .9, 1])[..., None]
    base = np.array([int(casing["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)])
    ramp = np.where(t < .62, base * (.12 + .88 * t / .62), base + (1 - base) * (t - .62) / .38 * .75)
    if casing["clear"]:
        pic, where = onto(insides(console in DISC), FACES[console], img.size)
        if console in IN_FRONT:
            cover = Image.new("L", img.size, 255)
            ImageDraw.Draw(cover).polygon([(x * img.width, y * img.height) for x, y in IN_FRONT[console]], fill=0)
            where = where * np.asarray(cover.filter(ImageFilter.GaussianBlur(1)), float)[..., None] / 255
        pic = pic * (.72 + .28 * base)
        flat = np.clip((t - .15) / .3, 0, 1)                    # keep slots and seams crisp
        ramp = ramp * (1 - .46 * where * flat) + pic * .46 * where * flat
        ramp = np.clip(ramp + .10 * np.clip((t - .6) / .4, 0, 1), 0, 1)
        alpha = alpha * (1 - .12 * shell)
    out = rgb * (1 - shell) + ramp * shell
    return Image.fromarray((np.concatenate([out, alpha], 2) * 255).round().astype("uint8"), "RGBA")


def casings() -> None:
    photos = sorted(OUT.glob("*.webp"))
    for c in CASINGS:
        folder = OUT / "casings" / c["id"]
        folder.mkdir(parents=True, exist_ok=True)
        for p in photos:
            if (c["id"], p.stem) in REAL:
                continue
            recase(Image.open(p).convert("RGBA"), p.stem, c).save(folder / p.name, quality=76, method=5)
    print(f"wrote {len(photos)} photos in {len(CASINGS)} casings")


def main() -> None:
    if sys.argv[1:] == ["--casings"]:
        return casings()
    OUT.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in Path(sys.argv[1]).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
    for p in files:
        cut(p).save(OUT / f"{p.stem}.webp", quality=84, method=6)
    print(f"wrote {len(files)} photo badges")
    casings()


if __name__ == "__main__":
    main()
