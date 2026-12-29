"""Draws the phone icons (web/img/app-*.png, and the Android app's) from web/img/logo.svg. Needs Pillow.

  python tools/make_app_icons.py
"""
import re
from pathlib import Path

from PIL import Image

IMG = Path(__file__).resolve().parents[1] / "web" / "img"
BG, TOP, BOTTOM = (13, 8, 32), (255, 61, 240), (26, 16, 64)
W, H = 15, 16                   # the logo's size in its own pixels


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def icon(size: int, share: float, clear: bool = False) -> Image.Image:
    """`share`: how much of the icon's height the logo takes. Phones round the corners themselves."""
    mode, back = ("RGBA", (0, 0, 0, 0)) if clear else ("RGB", BG)
    logo = Image.new(mode, (W, H), back)
    for x, y, w, h, fill in re.findall(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)" fill="([^"]+)"',
                                       (IMG / "logo.svg").read_text(encoding="utf-8")):
        fixed = re.search(r"#[0-9a-fA-F]{6}", fill)
        for py in range(int(y), int(y) + int(h)):
            t = py / (H - 1)
            color = rgb(fixed.group()) if fixed else tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM))
            for px in range(int(x), int(x) + int(w)):
                logo.putpixel((px, py), color)
    scale = max(1, int(size * share / H))
    big = logo.resize((W * scale, H * scale), Image.NEAREST)
    out = Image.new(mode, (size, size), back)
    out.paste(big, ((size - big.width) // 2, (size - big.height) // 2))
    return out


if __name__ == "__main__":
    for name, size, share in (("app-180", 180, .72), ("app-192", 192, .75), ("app-512", 512, .75), ("app-maskable-512", 512, .57)):
        icon(size, share).save(IMG / f"{name}.png", optimize=True)
        print(name)
    android = IMG.parents[1] / "android/app/src/main/res/drawable-nodpi"
    android.mkdir(exist_ok=True)
    icon(432, .45, clear=True).save(android / "icon.png", optimize=True)       # Android shows the middle two thirds
    icon(512, 1, clear=True).save(android / "logo.png", optimize=True)
