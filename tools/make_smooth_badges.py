"""Draws the "smooth" console badges: clean vector pictures of each console (original art, no logos).

    python tools/make_smooth_badges.py      ->  consoles/badges/smooth/<id>.svg
                                                consoles/badges/smooth/casings/<casing>/<id>.svg

Casings (consoles/casings.json) recolor the gray, black and white plastic and leave buttons and lights alone.
See-through ones also let the insides show: shapes marked SHELL turn translucent over a drawn board and drive.
"""
import json
import re
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "consoles" / "badges" / "smooth"
CASINGS = json.loads((OUT.parents[1] / "casings.json").read_text(encoding="utf-8"))["casings"]
EDGE = "#0c0c14"
SHELL = "{shell}"      # becomes a fill-opacity in see-through casings


def shade(c: str, f: float) -> str:
    """Lighter (f > 0) or darker (f < 0)."""
    v = [int(c[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (255 - x) * f if f > 0 else x * (1 + f)):02x}" for x in v)


def poly(pts, fill, extra=""):
    return f'<path d="M{"L".join(f"{x} {y}" for x, y in pts)}z" fill="{fill}" {extra}/>'


def rect(x, y, w, h, fill, r=1.0, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" {extra}/>'


def oval(x, y, rx, ry, fill, extra=""):
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}" {extra}/>'


def line(pts, color, w=1.0):
    return f'<path d="M{"L".join(f"{x} {y}" for x, y in pts)}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'


def quad(p, a, b, c, d, fill, extra=""):
    """A box from (a, b) to (c, d), in 0..1 across the four corners p (back left, back right, front right, front left)."""
    def at(u, v):
        return tuple(round((1 - v) * ((1 - u) * p[0][i] + u * p[1][i]) + v * ((1 - u) * p[3][i] + u * p[2][i]), 1) for i in (0, 1))
    return poly([at(a, b), at(c, b), at(c, d), at(a, d)], fill, extra)


def insides(p, disc=True):
    """Circuit board, drive (or cartridge slot), chips and power supply, laid out across p. Only see-through casings keep it."""
    s = quad(p, 0, 0, 1, 1, "#20262e") + quad(p, .05, .06, .95, .94, "#1d7a50")
    s += "".join(quad(p, .08, v, .92, v + .012, "#49b57f") for v in (.16, .3, .72, .84))
    s += quad(p, .3, .1, .72, .66, "#9aa3ad") + quad(p, .33, .14, .69, .6, "#c6cdd4")
    if disc:
        cx, cy = (sum(q[i] for q in p) / 4 for i in (0, 1))
        s += oval(cx + .4, cy - 2, 9, 4.6, "#7d8791") + oval(cx + .4, cy - 2, 3, 1.6, "#2a3038")
    else:
        s += quad(p, .36, .26, .66, .46, "#2a3038") + "".join(quad(p, .38 + i * .04, .29, .4 + i * .04, .43, "#e3b34a") for i in range(7))
    s += quad(p, .1, .2, .24, .42, "#15181d") + quad(p, .1, .52, .2, .7, "#15181d") + quad(p, .78, .5, .9, .74, "#15181d")
    s += "".join(quad(p, .76 + i * .035, .12, .78 + i * .035, .4, "#e3e8ec") for i in range(5))
    s += quad(p, .3, .76, .4, .9, "#e3b34a") + quad(p, .46, .76, .52, .9, "#d2563f") + quad(p, .56, .76, .7, .9, "#15181d")
    return f"<!--in-->{s}<!--/in-->"


def body(x, y, w, depth, front, inset, top, face=None, r=3, disc=True):
    """A console seen from the front and above: a top that narrows towards the back, and its front."""
    face = face or shade(top, -.25)
    a, b, yf, yb = x, x + w, y + depth, y + depth + front
    return (f'<!--in-->{rect(a, yf - r, w, front + r, "#39424d", r)}<!--/in-->'
            + insides([(a + inset, y), (b - inset, y), (b, yf + front * .55), (a, yf + front * .55)], disc)
            + rect(a, yf - r, w, front + r, face, r, SHELL)
            + poly([(a + inset, y), (b - inset, y), (b, yf), (a, yf)], top, SHELL + f' stroke="{top}" stroke-width="2.4" stroke-linejoin="round"')
            + line([(a + inset, y - .4), (b - inset, y - .4)], shade(top, .45), .9)
            + line([(a + .5, yf + 1), (b - .5, yf + 1)], shade(top, .22), .8)
            + rect(a + 4, yb - .2, 8, 1.8, EDGE, .8) + rect(b - 12, yb - .2, 8, 1.8, EDGE, .8))


def lid(x, y, rx, ry, c, ring=None):
    """A round disc lid."""
    return (oval(x, y + 1.2, rx, ry, shade(c, -.45), SHELL) + oval(x, y, rx, ry, ring or shade(c, .12), SHELL)
            + oval(x, y, rx - 1.6, ry - 1, c, SHELL) + oval(x, y, rx * .28, ry * .28, shade(c, -.18)))


def port(x, y, w=9, h=5, c="#17171f"):
    return rect(x, y, w, h, c, 1.4) + rect(x + 1.5, y + 1.5, w - 3, h - 3.4, "#4a4a58", .6)


def pad(x, y, s=5, c="#22222b"):
    return rect(x - s, y - s / 3, 2 * s, s * 2 / 3, c, .7) + rect(x - s / 3, y - s, s * 2 / 3, 2 * s, c, .7)


def dots(items, r=1.8):
    return "".join(oval(x, y, r, r, c) for x, y, c in items)


def atari2600():
    s = body(8, 18, 78, 32, 13, 7, "#2b2826", "#7a4524", disc=False)
    s += "".join(line([(16 - i * .9, 33 + i * 3.3), (78 + i * .9, 33 + i * 3.3)], "#141210", 1.3) for i in range(5))
    s += rect(38, 21, 20, 5, "#0e0d0c", 1) + "".join(rect(x, 20.5, 2.2, 6, "#c9c9cf", 1) for x in (22, 29, 65, 72))
    s += line([(15, 29.5), (79, 29.5)], "#e8892b", 1) + "".join(line([(10, y), (84, y)], "#5c3219", .7) for y in (54, 57, 60))
    return s + rect(88, 56, 26, 11, "#24211f", 3) + oval(101, 56, 11, 3.6, "#3a3633") + line([(101, 55), (101, 37)], "#1a1816", 4.6) \
        + line([(100, 53), (100, 38)], "#55504c", 1) + oval(101, 35.5, 3.6, 3.2, "#2b2826") + oval(93, 60.5, 2.4, 2, "#ff5a26")


def nes():
    s = body(12, 16, 96, 28, 24, 8, "#dcd9d2", "#c9c5bd", disc=False)
    s += rect(12, 56, 96, 12, "#77747a", 2) + poly([(80, 15), (90, 15), (95, 44), (84, 44)], "#26252b") + rect(84, 44, 11, 12, "#1c1b20", 0)
    s += "".join(line([(81 + i, 19 + i * 5), (90 + i * .8, 19 + i * 5)], "#45434c", .9) for i in range(5))
    s += rect(17, 46, 60, 9, "#b9b5ad", 1) + line([(18, 47), (76, 47)], "#efece6", .8) + rect(20, 50, 18, 1.8, "#d8372f", .8)
    s += oval(18.5, 61.5, 1.3, 1.3, "#ff3b30") + rect(22, 59, 9, 5, "#3f3d44", 1) + rect(33, 59, 9, 5, "#3f3d44", 1)
    return s + port(66, 59) + port(78, 59)


def sms():
    s = body(9, 20, 102, 30, 15, 9, "#26262d", "#17171d", disc=False)
    s += poly([(62, 22), (96, 22), (102, 45), (64, 45)], "#c9252d") + rect(66, 24.5, 27, 5, "#0d0d11", 1)
    s += "".join(line([(18 - i, 26 + i * 5), (56, 26 + i * 5)], "#3d3d47", .8) for i in range(4))
    s += poly([(72, 35), (72, 43), (80, 39)], "none", 'stroke="#fff" stroke-width="1" stroke-linejoin="round"') + rect(84, 36, 11, 5, "#8f161d", 1)
    return s + port(18, 54) + port(30, 54) + rect(88, 55, 14, 3.4, "#3a3a44", 1) + oval(82, 56.7, 1.2, 1.2, "#ff3b30")


def tg16():
    s = body(14, 19, 92, 34, 13, 6, "#2f2e33", "#1d1c21", disc=False)
    s += oval(60, 37, 21, 11, "#1b1a1e", SHELL) + oval(60, 38, 17, 8.4, "#29282d", SHELL) + rect(47, 34, 26, 11, "#111014", 1.5) + rect(50, 36, 20, 8, "#e5e2dc", 1)
    s += rect(53, 38, 14, 2.4, "#ff8a1f", .6) + rect(24, 26, 9, 5, "#111014", 1) + rect(26, 26.6, 4, 3.8, "#77747c", .8)
    s += "".join(line([(84 + i * 3, 25), (86 + i * 3.4, 45)], "#19181c", 1.1) for i in range(5))
    return s + port(20, 57) + rect(84, 58, 16, 2.6, "#ff8a1f", .8)


def genesis():
    s = body(9, 21, 102, 30, 14, 8, "#24242b", "#15151a", disc=False)
    s += oval(48, 36, 31, 12.6, "#0e0e12", SHELL) + oval(48, 35, 29, 11.4, "#34343d", SHELL) + oval(48, 35, 25.5, 9.6, "#1d1d23", SHELL)
    s += rect(31, 31, 34, 5.4, "#08080a", 1.6) + line([(32, 31.2), (64, 31.2)], "#5b5b68", .8) + line([(24, 41), (72, 41)], "#e9e9f0", .8)
    s += rect(86, 25, 5, 12, "#0e0e12", 1.4) + rect(87, 28, 3, 4, "#8d8d99", .8) + oval(98, 41, 4.6, 2.6, "#d9242d") + rect(83, 43, 9, 3, "#3f3f49", 1)
    return s + rect(18, 55, 5, 4, "#33333c", 1) + port(66, 54) + port(80, 54) + oval(27, 57, 1.2, 1.2, "#ff3b30")


def gameboy():
    s = rect(33, 3, 54, 78, "#a9a79f", 5) + insides([(35, 5), (84, 5), (84, 78), (35, 78)], False) + rect(33, 3, 52.4, 76.6, "#d4d1c8", 5, SHELL) + line([(37, 4), (81, 4)], "#f5f3ec", 1) + line([(34, 9), (84.6, 9)], "#b5b2a8", .8)
    s += rect(38, 13, 43, 31, "#66667a", 3) + rect(46, 17, 27, 23, "#8fa31c", 1) + rect(46, 17, 27, 6, "#a4b82a", 1) + oval(42, 27, 1.2, 1.2, "#ff3b30")
    s += line([(40, 15), (78, 15)], "#a3265e", .7) + pad(46, 57, 6.6, "#24242c") + dots([(68, 59, "#a3265e"), (77, 55, "#a3265e")], 3.7)
    s += "".join(f'<rect x="{x}" y="68" width="7" height="2.4" rx="1.2" fill="#77747c" transform="rotate(-24 {x + 3} 69)"/>' for x in (50, 60))
    return s + "".join(line([(69 + i * 3.4, 76), (73 + i * 3.4, 69)], "#97948b", 1.4) for i in range(4))


def neogeo():
    s = body(8, 22, 104, 27, 15, 9, "#26262c", "#141418", disc=False)
    s += rect(29, 26, 62, 10, "#0a0a0d", 2) + rect(32, 28, 56, 4, "#33333c", 1) + line([(20, 41), (100, 41)], "#c9a24a", 1.4)
    s += "".join(line([(16 - i, 27 + i * 4), (24, 27 + i * 4)], "#3c3c46", .9) for i in range(3)) + "".join(line([(96, 27 + i * 4), (104 + i, 27 + i * 4)], "#3c3c46", .9) for i in range(3))
    return s + port(18, 53) + port(32, 53) + rect(80, 54, 8, 4, "#3c3c46", 1) + rect(91, 54, 8, 4, "#3c3c46", 1) + dots([(74, 56, "#ff3b30")], 1.3)


def snes():
    s = body(12, 20, 96, 29, 17, 8, "#d3d0da", "#aeabb8", disc=False)
    s += poly([(34, 17), (86, 17), (91, 40), (29, 40)], "#e4e2ea", SHELL + ' stroke="#e4e2ea" stroke-width="2" stroke-linejoin="round"') + line([(34, 16.4), (86, 16.4)], "#fff", 1)
    s += rect(38, 22, 44, 5.6, "#55525f", 1.6) + rect(38, 22, 44, 2, "#34323c", 1) + rect(33, 33, 13, 4.6, "#6d55c4", 1.2) + rect(74, 33, 13, 4.6, "#6d55c4", 1.2)
    s += line([(34, 34), (45, 34)], "#a08df0", .9) + line([(75, 34), (86, 34)], "#a08df0", .9) + rect(52, 31, 16, 7, "#c3c0cc", 1.4) + rect(17, 53, 86, 9, "#8d8a98", 2)
    return s + port(24, 55) + port(38, 55) + dots([(95, 57.5, "#ff3b30")], 1.3)


def segacd():
    s = body(6, 22, 108, 29, 15, 8, "#26262d", "#15151a")
    s += oval(38, 36, 24, 10.6, "#0e0e12", SHELL) + oval(38, 35, 22, 9.4, "#33333c", SHELL) + rect(24, 31.4, 28, 5, "#08080a", 1.5)
    s += line([(66, 22), (67, 51)], "#0b0b0e", 1.4) + lid(88, 36, 18.5, 11.5, "#2c2c34", "#5d5d6a") + line([(76, 31), (84, 28)], "#8b8b99", 1.2)
    return s + port(14, 55) + port(27, 55) + rect(74, 55.5, 28, 3, "#5d5d6a", 1) + dots([(70, 57, "#ff3b30"), (106, 57, "#36d26a")], 1.3)


def saturn():
    s = body(11, 17, 98, 34, 15, 9, "#2d2d35", "#1a1a20")
    s += lid(60, 34, 29, 14, "#26262e", "#4b4b57") + line([(42, 27), (56, 22.6)], "#777785", 1.2)
    s += "".join(line([(17 - i * .8, 29 + i * 4), (25 - i * .5, 29 + i * 4)], "#17171c", 1.4) for i in range(5))
    s += oval(26, 57, 6, 2.8, "#55556a") + oval(94, 57, 6, 2.8, "#55556a") + oval(94, 56.6, 4, 1.6, "#3f51ff")
    return s + port(44, 55, 12) + port(62, 55, 12) + dots([(36, 57, "#36d26a"), (84, 57, "#ff9f1c")], 1.2)


def ps1():
    s = body(10, 18, 100, 33, 15, 8, "#c4c4cb", "#a5a5ae")
    s += lid(60, 34.5, 27, 13.4, "#cfcfd6", "#94949e") + oval(27, 40, 7, 4, "#9b9ba5") + oval(27, 39.4, 6, 3.2, "#dcdce2") + oval(93, 40, 7, 4, "#9b9ba5") + oval(93, 39.4, 6, 3.2, "#dcdce2")
    s += "".join(line([(22 - i * .4, 23 + i * 2.6), (31 - i * .2, 23 + i * 2.6)], "#a0a0aa", .9) for i in range(4)) + dots([(27, 45.6, "#36d26a")], 1.1)
    return s + rect(37, 54, 20, 3, "#4a4a55", 1) + rect(63, 54, 20, 3, "#4a4a55", 1) + port(41, 58.6, 12, 4.6) + port(67, 58.6, 12, 4.6)


def n64():
    c = "#45454d"
    s = ('<path d="M10 66C6 50 14 30 26 26L38 21C52 17 68 17 82 21L94 26C106 30 114 50 110 66C109 70 100 70 97 66L94 62H26L23 66C20 70 11 70 10 66z" fill="#2b2b32"/>'
         + insides([(36, 22), (84, 22), (104, 60), (16, 60)], False) +
         f'<path {SHELL} d="M12 56C12 42 18 30 28 26L39 20.6C52 17 68 17 81 20.6L92 26C102 30 108 42 108 56C96 60 24 60 12 56z" fill="{c}"/>'
         '<path d="M29 25.6L39 20.6C52 17 68 17 81 20.6L91 25.6" fill="none" stroke="#8a8a96" stroke-width="1"/>')
    s += rect(38, 26, 44, 6, "#141418", 2) + line([(39, 26.6), (81, 26.6)], "#777784", .9) + rect(47, 37, 26, 9, "#393941", 1.6)
    s += rect(28, 38, 8, 5, "#6a6a76", 1.4) + rect(84, 38, 8, 5, "#6a6a76", 1.4) + rect(51, 49, 18, 7, "#1a1a20", 1.6) + dots([(56, 52.5, "#e2352c"), (60, 52.5, "#2fb24c"), (64, 52.5, "#2f62e0")], 1.5)
    return s + "".join(oval(x, 56, 4.4, 3.6, "#b9b9c4") + oval(x, 56.4, 2.8, 2.2, "#1a1a20") for x in (26, 40, 80, 94))


def dreamcast():
    s = body(17, 13, 86, 38, 17, 9, "#eceaf0", "#cfcdd6")
    s += lid(60, 31, 29, 16, "#f6f5f9", "#bcbac6") + oval(60, 31, 6, 3.2, "#ff7a1a") + oval(60, 31, 3.6, 1.8, "#f6f5f9")
    s += poly([(55, 48), (65, 48), (60, 44)], "#ff9a3d") + oval(28, 46, 4.6, 2.4, "#c3c1cc") + oval(92, 46, 4.6, 2.4, "#c3c1cc")
    return s + "".join(port(x, 57, 10, 6) for x in (26, 42, 68, 84))


def ps2():
    s = body(9, 25, 102, 21, 24, 8, "#23232a", "#121217")
    s += rect(9, 46, 102, 8, "#1b1b21", 1) + "".join(line([(12, y), (108, y)], "#33333d", .8) for y in (49, 52)) + rect(9, 56, 102, 12, "#0e0e12", 2)
    s += rect(62, 57.6, 36, 4, "#23232b", 1) + rect(18, 58, 16, 3, "#2f62e0", .8) + rect(18, 63, 7, 3, "#3b3b46", .6) + rect(28, 63, 7, 3, "#3b3b46", .6)
    s += "".join(line([(17 - i * 1.6, 29 + i * 4), (103 + i * 1.6, 29 + i * 4)], "#2e2e37", .8) for i in range(4))
    return s + dots([(103, 59.6, "#36d26a"), (103, 64, "#3aa0ff")], 1.4) + line([(48, 57), (48, 67)], "#2b2b34", 1)


def gamecube():
    s = ('<path d="M42 13C42 5 78 5 78 13" fill="none" stroke="#2b2442" stroke-width="5" stroke-linecap="round"/>')
    s += body(24, 13, 72, 24, 40, 9, "#7c6bd0", "#5a49ad")
    s += oval(60, 25, 20, 8.6, "#4a3b94", SHELL) + oval(60, 24.4, 17.5, 7.2, "#1d1a28", SHELL) + oval(60, 24, 7, 2.8, "#3b3750")
    s += dots([(33, 31, "#cfcce0"), (87, 31, "#cfcce0")], 2.6) + rect(30, 44, 60, 14, "#d5d3e2", 4)
    s += "".join(oval(x, 51, 4.6, 4.6, "#8b88a2") + oval(x, 51, 3.2, 3.2, "#1d1a28") for x in (38, 52.6, 67.4, 82))
    return s + rect(36, 63, 22, 9, "#4a3b94", 1.6) + rect(62, 63, 22, 9, "#4a3b94", 1.6)


def xbox():
    s = body(9, 19, 102, 33, 17, 8, "#25282a", "#141617")
    s += line([(19, 21), (49, 33)], "#0c0d0e", 7) + line([(101, 21), (71, 33)], "#0c0d0e", 7) + line([(13, 49), (48, 37)], "#0c0d0e", 7) + line([(107, 49), (72, 37)], "#0c0d0e", 7)
    s += line([(19, 19.6), (49, 31.4)], "#4b5154", 1) + line([(101, 19.6), (71, 31.4)], "#4b5154", 1)
    s += oval(60, 35, 15, 8, "#0c0d0e") + oval(60, 34.4, 13, 6.6, "#4fae1e") + oval(60, 33, 9, 3.4, "#9be24a")
    return s + rect(20, 55, 32, 3.6, "#2f3335", 1) + dots([(60, 57, "#7ddc2f")], 2.2) + "".join(port(x, 60, 10, 5) for x in (20, 34, 72, 86)) + rect(69, 55, 30, 3, "#2f3335", 1)


def xbox360():
    s = ('<path d="M38 4H82C79 28 79 54 82 79H38C41 54 41 28 38 4z" fill="#b9bcc2"/>'
         + insides([(39, 6), (77, 6), (77, 77), (39, 77)]) +
         f'<path {SHELL} d="M36 4H79C76 28 76 54 79 79H36C39 54 39 28 36 4z" fill="#eef0f3"/>'
         + '<path d="M37 5C40 28 40 54 37 78" fill="none" stroke="#fff" stroke-width="1.2"/>')
    s += rect(46, 9, 6, 42, "#a7abb3", 1.6) + rect(47.6, 11, 1.6, 38, "#dfe2e6", .8) + rect(58, 10, 3.4, 14, "#c4c8ce", 1) + rect(58, 27, 3.4, 14, "#c4c8ce", 1)
    s += oval(60, 63, 8.6, 8.6, "#c4c8ce") + oval(60, 63, 6, 6, "#f7f8fa") + '<path d="M60 55.8A7.2 7.2 0 0 0 52.8 63" fill="none" stroke="#7ddc2f" stroke-width="2.2" stroke-linecap="round"/>'
    return s + poly([(77.4, 14), (90, 18), (90, 66), (77.4, 70)], "#d5d8dd") + "".join(oval(83.6, 24 + i * 6, 1.6, 1.8, "#8d929b") for i in range(7))


def wii():
    s = poly([(30, 70), (72, 70), (78, 80), (24, 80)], "#9b9fa8", 'stroke="#9b9fa8" stroke-width="2" stroke-linejoin="round"') + poly([(62, 5), (74, 9), (74, 72), (62, 74)], "#c3c8d0", SHELL)
    s += insides([(36, 6), (72, 9), (72, 71), (36, 72)]) + rect(34, 4, 29, 70, "#f3f5f8", 2.4, SHELL) + line([(35.4, 6), (35.4, 72)], "#fff", 1.2) + rect(43, 11, 3.6, 40, "#26bdf2", 1.6) + rect(44.2, 12.6, 1.2, 37, "#0d1a24", .6)
    s += rect(52, 12, 5, 2.4, "#c3c8d0", 1) + dots([(54.5, 56, "#c3c8d0"), (54.5, 63, "#36d26a")], 1.7)
    s += rect(83, 18, 15, 56, "#c3c8d0", 3.4) + rect(82, 17, 14.6, 56, "#fbfcfd", 3.4) + pad(89.3, 26.4, 4, "#b2b8c2") + oval(89.3, 36.6, 3.4, 3.4, "#d9dde3")
    return s + dots([(85.5, 45, "#26bdf2"), (89.3, 45, "#b2b8c2"), (93.1, 45, "#b2b8c2")], 1.2) + dots([(89.3, 56, "#c3c8d0"), (89.3, 62, "#c3c8d0")], 2)


def other():
    s = ('<path d="M34 25H86C104 25 114 48 111 63C109 73 98 73 92 65L85 56H35L28 65C22 73 11 73 9 63C6 48 16 25 34 25z" fill="#2b2748"/>'
         + insides([(30, 26), (90, 26), (100, 50), (20, 50)], False) +
         f'<path {SHELL} d="M34 23H86C103 23 112 45 110 58C108 68 98 68 92 60.6L85 52H35L28 60.6C22 68 12 68 10 58C8 45 17 23 34 23z" fill="#5b4fb0"/>'
         + '<path d="M33 24.4H87" stroke="#a79df0" stroke-width="1.4" stroke-linecap="round"/>')
    s += pad(33, 37, 8, "#1c1930") + dots([(87, 30, "#ffd23f"), (94, 37, "#ff4b5c"), (80, 37, "#37c8ff"), (87, 44, "#4be07a")], 3.8)
    return s + "".join(oval(x, 49, 6.4, 6, "#1c1930") + oval(x, 48.2, 4.4, 4, "#3b356a") for x in (48, 72)) + rect(53, 33, 5, 3, "#1c1930", 1.4) + rect(62, 33, 5, 3, "#1c1930", 1.4)


DRAW = [atari2600, nes, sms, tg16, genesis, gameboy, neogeo, snes, segacd, saturn, ps1, n64, dreamcast, ps2, gamecube, xbox, xbox360, wii, other]


PURPLE = {"gamecube", "other"}      # everything else has gray, black or white plastic
SHELL_LUMA = {"atari2600": .16, "sms": .16, "tg16": .18, "genesis": .15, "neogeo": .15, "segacd": .15, "saturn": .18, "n64": .27,
              "ps2": .14, "xbox": .15, "gamecube": .45, "other": .36}      # how bright the plastic is; .82 for the light ones


def luma(rgb) -> float:
    return .299 * rgb[0] + .587 * rgb[1] + .114 * rgb[2]


def mix(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def recase(art: str, console: str, casing: dict) -> str:
    base = [int(casing["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)]
    ref = SHELL_LUMA.get(console, .82)

    def plastic(m):
        rgb = [int(m[1][i:i + 2], 16) / 255 for i in (0, 2, 4)]
        top, low = max(rgb), min(rgb)
        sat = (top - low) / top if top else 0
        purple = console in PURPLE and rgb[2] == top and rgb[0] > rgb[1] and sat > .2
        if not purple and sat > .3 and top > .2:
            return m[0]                                   # a button, light or label
        t = luma(rgb) / ref
        out = mix([c * .16 for c in base], base, t) if t < 1 else mix(base, [1, 1, 1], min(.75, (t - 1) * .28))
        return "#" + "".join(f"{round(max(0, min(1, c)) * 255):02x}" for c in out)

    def inner(m):
        # seen through colored plastic
        return "#" + "".join(f"{round(c * 255):02x}" for c in mix([int(m[1][i:i + 2], 16) / 255 for i in (0, 2, 4)], base, .18))

    hexes = re.compile(r"#([0-9a-f]{6})")
    parts = re.split(r"<!--in-->(.*?)<!--/in-->", art)
    out = ""
    for i, part in enumerate(parts):
        if i % 2 == 0:
            out += hexes.sub(plastic, part)
        elif casing["clear"]:
            out += hexes.sub(inner, part)
    return out.replace(SHELL, 'fill-opacity=".5"' if casing["clear"] else "")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for d in DRAW:
        art = d()
        plain = re.sub(r"<!--in-->.*?<!--/in-->", "", art).replace(SHELL, "")
        # a thin light rim, so dark consoles stand out on dark themes
        rim = '<filter id="r" x="-10%" y="-10%" width="120%" height="120%"><feMorphology in="SourceAlpha" operator="dilate" radius="1.1"/><feGaussianBlur stdDeviation=".35"/><feComponentTransfer result="a"><feFuncA type="linear" slope=".8"/></feComponentTransfer><feFlood flood-color="#dfe4ff"/><feComposite in2="a" operator="in"/><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        for folder, picture in [(OUT, plain)] + [(OUT / "casings" / c["id"], recase(art, d.__name__, c)) for c in CASINGS]:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{d.__name__}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 84">{rim}<g filter="url(#r)">{picture}</g></svg>\n', encoding="utf-8")
    print(f"wrote {len(DRAW)} smooth badges in {len(CASINGS) + 1} casings")


if __name__ == "__main__":
    main()
