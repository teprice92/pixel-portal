"""Turns console photos into the "photo" badges: background removed, trimmed, shrunk.

    python tools/make_photo_badges.py <folder with <console id>.png|jpg>   (needs: pip install pillow numpy)

Use photos on a transparent or plain white background, with a license that allows it, and list each one in
consoles/badges/photo/CREDITS.md. The app itself doesn't need this script.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "consoles" / "badges" / "photo"
SIZE, PAD = (400, 280), 4
KEY = (255, 0, 255)
# White that the outside can't reach (inside a cable loop): a point in it, as a fraction of the trimmed photo.
HOLES = {"n64": [(.303, .70)], "snes": [(.128, .528)]}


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


def cut(path: Path) -> Image.Image:
    img = Image.open(path).convert("RGBA")
    if img.getpixel((2, 2))[3] > 250:                       # white background, not a transparent one
        framed = Image.new("RGBA", (img.width + 4, img.height + 4), "white")
        framed.paste(img, (2, 2))
        img = clear(framed, [(0, 0)], 12 if path.stem == "snes" else 22)
    img = trim(img)
    if path.stem in HOLES:
        img = clear(img, [(int(x * img.width), int(y * img.height)) for x, y in HOLES[path.stem]], 22)
    img.thumbnail(SIZE, Image.LANCZOS)
    # a hairline light rim, so black consoles stand out on dark tiles
    mask = Image.new("L", (img.width + 2 * PAD, img.height + 2 * PAD))
    mask.paste(img.getchannel("A"), (PAD, PAD))
    out = Image.new("RGBA", mask.size, (225, 230, 255, 0))
    out.putalpha(mask.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(.6)).point(lambda v: int(v * .6)))
    top = Image.new("RGBA", mask.size)
    top.paste(img, (PAD, PAD))
    out.alpha_composite(top)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in Path(sys.argv[1]).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
    for p in files:
        cut(p).save(OUT / f"{p.stem}.webp", quality=84, method=6)
    print(f"wrote {len(files)} photo badges")


if __name__ == "__main__":
    main()
