"""Draw the boot animation (deploy/splash/*.png), a swirling pixel portal, and the matching desktop wallpaper. Needs Pillow; run on the dev box.

Frames come in four rotations because the boot screen (Plymouth) draws on the bare panel, before the desktop
rotates it. 90 matches `wlr-randr --transform 90`: the picture turned a quarter turn counter-clockwise.
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "deploy" / "splash"
FRAMES, W, H, PX = 24, 640, 480, 8
CYAN, MAGENTA, PURPLE, DEEP, WHITE = (57, 245, 255), (255, 61, 240), (124, 60, 255), (34, 16, 92), (255, 255, 255)
RX, RY = 15, 17                       # portal radii, in art pixels
CX, CY = W // PX // 2 - .5, 21.5

rnd = random.Random(8)
SPARKS = [(rnd.random() * math.tau, rnd.random(), rnd.choice((CYAN, MAGENTA, WHITE))) for _ in range(26)]


def frame(n: int, lights: bool = True) -> Image.Image:
    t = n / FRAMES
    art = Image.new("RGB", (W // PX, H // PX))
    px = art.load()
    for y in range(art.height):
        for x in range(art.width):
            dx, dy = (x - CX) / RX, (y - CY) / RY
            r = math.hypot(dx, dy)
            if r <= .9:                # swirl: three arms, turning one arm's width per loop
                s = math.sin(3 * math.atan2(dy, dx) + 9 * r - math.tau * t)
                px[x, y] = WHITE if r < .1 else MAGENTA if s > .55 else PURPLE if s > -.2 else DEEP
            elif r <= 1.03:
                px[x, y] = CYAN
    for angle, phase, color in SPARKS:  # pulled in from outside
        k = (phase + t) % 1
        r, a = 1.75 - .7 * k, angle + .9 * k
        x, y = round(CX + math.cos(a) * r * RX), round(CY + math.sin(a) * r * RY)
        if 0 <= x < art.width and 0 <= y < 44:
            px[x, y] = tuple(int(c * (.35 + .65 * k)) for c in color)
    img = art.resize((W, H), Image.NEAREST)
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(ROOT / "web/fonts/PressStart2P-Regular.ttf"), 32)
    d.fontmode = "1"
    d.text((W / 2 + 4, 392 + 4), "PIXEL PORTAL", MAGENTA, font, "mm")
    d.text((W / 2, 392), "PIXEL PORTAL", CYAN, font, "mm")
    for i in range(8 if lights else 0):  # loading lights, one running through
        lit = (n * 8 // FRAMES - i) % 8
        c = (CYAN, PURPLE, DEEP)[lit] if lit < 3 else (24, 18, 48)
        d.rectangle((W / 2 - 124 + i * 32, 440, W / 2 - 124 + i * 32 + 23, 455), c)
    return img


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    for n in range(FRAMES):
        img = frame(n)
        for rot in (0, 90, 180, 270):
            img.rotate(rot, expand=True).quantize(48).save(OUT / f"r{rot}-{n}.png", optimize=True)
    # Wallpaper: same picture, same place and size as the animation has on the 5" screen (1280x720)
    art = frame(0, lights=False).resize((960, 720), Image.NEAREST)
    wall = Image.new("RGB", (1280, 720))
    wall.paste(art, (160, 0))
    wall.quantize(48).save(OUT.parent / "wallpaper.png", optimize=True)
    print(f"{FRAMES} frames × 4 rotations, {sum(f.stat().st_size for f in OUT.glob('*.png')) // 1024} KB")
