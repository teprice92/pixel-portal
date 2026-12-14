"""Generate Pixel Portal's pixel art as crisp SVGs.

  python tools/make_art.py            # writes consoles/badges/*.svg, web/img/logo.svg, web/img/favicon.svg

Console badges are ORIGINAL pixel-art hardware sprites (no company logos).
Each sprite is an ASCII map; '.' is transparent, every other character is a
palette key. The generator auto-centers the sprite and adds a two-pixel
"sticker" outline (dark, then white) so it reads on any theme.

Add a console: add an entry to SPRITES below, add it to consoles/consoles.json,
run this script. See .claude/skills/add-console/SKILL.md.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BASE = {
    "K": "#121218", "D": "#3c3c46", "G": "#8a8a96", "L": "#c8c8d2", "W": "#f4f4f8",
    "R": "#e02a33", "B": "#2f6bff", "Y": "#f4c20d", "V": "#3ddc3d", "O": "#ff7a1a",
}

SPRITES: dict[str, dict] = {
    "atari2600": {"pal": {"N": "#9a5a2a", "M": "#6e3b17", "S": "#d8d8e0"}, "map": """
..KKKKKKKKKKKK..
.KDKDKDKDKDKDKK.
.KKKKKKKKKKKKKK.
.KDKDKDKDKDKDKK.
.KKKKKKKKKKKKKK.
.KSSKSSKKKSSKKK.
.KKKKKKKKKKKKKK.
.NNNNNNNNNNNNNN.
.NMNNNMNNNNMNNN.
.NNNMNNNNMNNNNN.
.NNNNNNNNNNNNNN.
.KKKKKKKKKKKKKK.
"""},
    "nes": {"pal": {}, "map": """
KKKKKKKKKKKKKKKK
KLLLLLLLLLLLLLLK
KLLLLLLLLLLLLLLK
KLLLLLLLLLLLLLLK
KDDDDDDDDDDDDDDK
KDKKKKKKKKKKKKDK
KDDDDDDDDDDDDDDK
KKKKKKKKKKKKKKKK
KLLLLLLLLLLLLLLK
KLRLGLLLLLDKDKDK
KLLLLLLLLLLLLLLK
KKKKKKKKKKKKKKKK
"""},
    "sms": {"pal": {}, "map": """
..KKKKKKKKKKKK..
.KKKKKKKKKKKKKK.
KKKKKKKKKKKKKKKK
KDDDDDDDDDDDDDDK
KRRRRRRRRRRRRRRK
KRRRRRRRRRRRRRRK
KDDDDDDDDDDDDDDK
KKKKKKKKKKKKKKKK
KKKRKKKKKKKKGGKK
KKKKKKKKKKKKKKKK
.KKKKKKKKKKKKKK.
"""},
    "genesis": {"pal": {}, "map": """
..KKKKKKKKKKKK..
.KKKKKDDDDKKKKK.
KKKKDDGGGGDDKKKK
KKKDGGKKKKGGDKKK
KKKDGKKRRKKGDKKK
KKKDGGKKKKGGDKKK
KKKKDDGGGGDDKKKK
KKKKKKDDDDKKKKKK
KRRKKKKKKKKKKDKK
.KKKKKKKKKKKKKK.
"""},
    "tg16": {"pal": {}, "map": """
WWWWWWWWWWWW
WLLLLLLLLLLW
WLKKKKKKKKLW
WLLLLLLLLLLW
WLLLLLLLLLLW
WLLOLLLLLDLW
WLLLLLLLLLLW
WWWWWWWWWWWW
GDDDDDDDDDDG
"""},
    "snes": {"pal": {"P": "#7a5cc8", "Q": "#b9a7ec", "E": "#3fae49"}, "map": """
.LLLLLL..LLLLLL.
LLLLLLLLLLLLLLLL
LLDLLLLLLLLLBLLL
LDDDLLGGLLLELRLL
LLDLLLLLLLLLYLLL
LLLLLLLLLLLLLLLL
.LLLLLL..LLLLLL.
"""},
    "gameboy": {"pal": {"S": "#8bac0f", "T": "#306230", "M": "#a0205a"}, "map": """
LLLLLLLLLLLL
LDDDDDDDDDDL
LDSSSSSSSSDL
LDSTSSSTSSDL
LDSSSSSSSSDL
LDSSTTTSSSDL
LDDDDDDDDDDL
LLLLLLLLLLLL
LLKLLLLLLMLL
LKKKLLLLMLLL
LLKLLLLLLLLL
LLLLLDLDLLLL
LLLLLLLLLLLL
"""},
    "neogeo": {"pal": {"Y": "#d4a017"}, "map": """
KKKKKKKKKKKKKK
KYYYYYYYYYYYYK
KKKKKKKKKKKKKK
KDDDDDDDDDDDDK
KDKKKKKKKKKKDK
KDDDDDDDDDDDDK
KKKKKKKKKKKKKK
KKYYKKKKKKKRKK
KKKKKKKKKKKKKK
"""},
    "segacd": {"pal": {}, "map": """
KKKKKKKKKKKKKK
KKKKKGGGGKKKKK
KKKKGLLLLGKKKK
KKKGLLKKLLGKKK
KKKGLKKKKLGKKK
KKKGLLKKLLGKKK
KKKKGLLLLGKKKK
KKKKKGGGGKKKKK
KKKKKKKKKKKKKK
KRKKKKKKKKKDDK
KKKKKKKKKKKKKK
"""},
    "saturn": {"pal": {}, "map": """
.DDDDDDDDDDDDDD.
DDDDGGGGGDDDDDDD
DDDGKKKKKGDDDDDD
DDGKKKKKKKGDDBDD
DDGKKKKKKKGDDDDD
DDGKKKKKKKGDDODD
DDDGKKKKKGDDDDDD
DDDDGGGGGDDDDDDD
DDDDDDDDDDDDDDDD
.DDDDDDDDDDDDDD.
"""},
    "ps1": {"pal": {}, "map": """
LLLLLLLLLLLLLLLL
LLLLGGGGGGLLLLLL
LLLGLLLLLLGLLLLL
LLGLLLLLLLLGLLLL
LLGLLLDDLLLGLDLL
LLGLLLLLLLLGLLLL
LLLGLLLLLLGLLDLL
LLLLGGGGGGLLLLLL
LLLLLLLLLLLLLLLL
LDDLLLLLLLLLLLLL
LLLLLLLLLLLLLLLL
"""},
    "n64": {"pal": {}, "map": """
..GGGGGGGGGGGG..
.GGGGGGGGGGGGGG.
GGKGGGGRGGGGYGGG
GKKKGGGGGGGYGYGG
GGKGGGGGGGBGYGGG
GGGGGGGDDGGGBGGG
.GGGG.GDDG.GGGG.
.GGG..GGGG..GGG.
.GG...GGGG...GG.
..G....GG....G..
"""},
    "dreamcast": {"pal": {}, "map": """
.WWWWWWWWWWWWWW.
WWWWWWWLLLLWWWWW
WWWWWWLLLLLLWWWW
WWWWWWLLOOLLWWWW
WWWWWWLLLLLLWWWW
WWWWWWWLLLLWWWWW
WWWWWWWWWWWWWWWW
WDWDWDWDWWWWWWOW
WWWWWWWWWWWWWWWW
.LLLLLLLLLLLLLL.
"""},
    "ps2": {"pal": {}, "map": """
KKKKKKKKKKKKKKKK
KDDDDDDDDDDDDDDK
KKKKKKKKKKKKKKKK
KDDDDDDDDDDDDDDK
KKKKKKKKKKKKKKKK
KGGGGGGGGGGGGGKK
KKKKKKKKKKKKKKKK
KDDDDDDDDDDDDDDK
KKKKKKKKKKKKKBKK
KDDDDDDDDDDDDDDK
KKKKKKKKKKKKKKKK
"""},
    "gamecube": {"pal": {"P": "#5a2ca0", "M": "#8a5cd8", "Q": "#3a1a70"}, "map": """
..QQQQQQQQQQ..
..Q........Q..
PPPPPPPPPPPPPP
PPPPMMMMMMPPPP
PPPMMMMMMMMPPP
PPPMMMKKMMMPPP
PPPMMMMMMMMPPP
PPPPMMMMMMPPPP
PPPPPPPPPPPPPP
PQQQQQQQQQQQQP
PPPPPPPPPPPPPP
QQQQQQQQQQQQQQ
"""},
    "xbox": {"pal": {}, "map": """
KKKKKKKKKKKKKKKK
KDDDDDDDDDDDDDDK
KDKKKKKVVKKKKKDK
KDKKKKVVVVKKKKDK
KDKKKKKVVKKKKKDK
KDDDDDDDDDDDDDDK
KKKKKKKKKKKKKKKK
KDKDKDKKKKKKDKDK
KKKKKKKKKKKKKKKK
"""},
    "xbox360": {"pal": {}, "map": """
WWWWWWWWWWWWWWWW
WLLLLLLLLLLLLLLW
WWWWWWWWWWWWWWWW
WWWWWWWWWWWVVVWW
WWWWWWWWWWVWWWVW
WWWWWWWWWWVWLWVW
WWWWWWWWWWVWWWVW
WWWWWWWWWWWVVVWW
WWWWWWWWWWWWWWWW
WLLWLLWWWWWWWWWW
WWWWWWWWWWWWWWWW
"""},
    "wii": {"pal": {"C": "#4fc3ff"}, "map": """
WWWW...WW
WLLW...WW
WLLW...WK
WCCW...WW
WLLW...WW
WLLW...WW
WLLW...WW
WLLW...WW
WLLW...WW
WWWW...WW
LLLL.....
"""},
    "other": {"pal": {"P": "#6a5acd", "Q": "#9d8cff"}, "map": """
..PPPPPPPPPPPP..
.PPPPPPPPPPPPPP.
PPPWPPPPPPPPRPPP
PPWWWPPQQPPRPYPP
PPPWPPPPPPPPYPPP
.PPPPP....PPPPP.
.PPPP......PPPP.
"""},
}

# Logo: a pixel portal with a tiny player stepping in. Colors are CSS vars
# with fallbacks, so the inline logo re-skins with the theme and the file
# still renders correctly as a plain <img>.
LOGO = """
.....OOOOO.....
...OOIIIIIOO...
..OIIIIIIIIIO..
.OIIISIIIIIIIO.
.OIIIIIIIIISIO.
OIIIIIIIIIIIIIO
OISIIIIIIIIIIIO
OIIIIIIFIIIIIIO
OIIIIIFFFIIISIO
OIIIIIIFIIIIIIO
OIIIIIFIFIIIIIO
OIIIIIFIFIIIIIO
OIIIIIIIIIIIIIO
OOOOOOOOOOOOOOO
.BBBBBBBBBBBBB.
BBBBBBBBBBBBBBB
"""
LOGO_FILLS = {
    "O": "var(--accent, #39f5ff)", "I": "url(#ppPortal)", "S": "var(--fg, #ffffff)",
    "F": "var(--bg, #0b0620)", "B": "var(--line, #3b2a7a)",
}


def grid(text: str) -> list[str]:
    rows = [r for r in text.strip("\n").splitlines()]
    w = max(len(r) for r in rows)
    return [r.ljust(w, ".") for r in rows]


def rects(rows: list[str], fills: dict[str, str], ox: int = 0, oy: int = 0) -> str:
    """Merge horizontal runs of the same color into one rect each."""
    out = []
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            ch = row[x]
            if ch == "." or ch not in fills:
                x += 1
                continue
            start = x
            while x < len(row) and row[x] == ch:
                x += 1
            out.append(f'<rect x="{start + ox}" y="{y + oy}" width="{x - start}" height="1" fill="{fills[ch]}"/>')
    return "".join(out)


def outline(rows: list[str], ch: str) -> list[str]:
    h, w = len(rows), len(rows[0])
    new = [list(r) for r in rows]
    for y in range(h):
        for x in range(w):
            if rows[y][x] != ".":
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and rows[ny][nx] not in ".":
                    new[y][x] = ch
                    break
    return ["".join(r) for r in new]


# ---- badge styles ----------------------------------------------------------
# A style re-renders every console sprite in a theme's art direction, so the
# console stays recognizable by its silhouette while matching the theme.
#   ramp     dark -> light shades; neutral pixels map here by brightness
#   warm     color for saturated red/orange/yellow/magenta pixels (buttons, lights)
#   cool     color for saturated green/cyan/blue/purple pixels
#   outline  inner outline color;  edge: outer sticker edge (None = no edge)
#   scan     darken every other row (CRT look);  glow: SVG glow color (None = off)
# Themes pick a style with "badges": "<style>" in theme.json. Add a style here,
# run this script, and it appears in consoles/badges/<style>/.
STYLES: dict[str, dict] = {
    "phosphor": {"ramp": ["#06200f", "#0f4a24", "#1f8a45", "#3dff8f", "#c8ffdc"], "warm": "#eaffef", "cool": "#9cffc4",
                 "outline": "#021008", "edge": "#3dff8f", "scan": True, "glow": "#3dff8f"},
    "neon":     {"ramp": ["#0a0218", "#1a0730", "#2c0f4d", "#4a1a6e", "#8a4ab8"], "warm": "#ff2bd6", "cool": "#00f0ff",
                 "outline": "#ff2bd6", "edge": None, "scan": False, "glow": "#ff2bd6"},
    "chrome":   {"ramp": ["#2a3a4c", "#5d7590", "#9fb4c8", "#d9e6f2", "#ffffff"], "warm": "#9cff2e", "cool": "#3aa0ff",
                 "outline": "#14202e", "edge": "#e8f4ff", "scan": False, "glow": None},
    "hologram": {"ramp": ["#062a26", "#0d5a50", "#1fa08f", "#4fd6c0", "#c9fff5"], "warm": "#f2b33d", "cool": "#9ff7ff",
                 "outline": "#031a16", "edge": "#f2b33d", "scan": True, "glow": "#4fd6c0"},
    "noir":     {"ramp": ["#1a0820", "#4a1440", "#a02a6a", "#ff7aa8", "#ffd6a0"], "warm": "#ffb347", "cool": "#ff4fa3",
                 "outline": "#0b0712", "edge": "#ff4fa3", "scan": True, "glow": None},
    "gold":     {"ramp": ["#2a1c06", "#5e4210", "#a37d24", "#d9b44a", "#fff1b8"], "warm": "#c8142e", "cool": "#fff1b8",
                 "outline": "#0a0706", "edge": "#d9b44a", "scan": False, "glow": None},
    "ink":      {"ramp": ["#100606", "#3a0e0e", "#7a1812", "#d8c8b0", "#f6efe2"], "warm": "#ff3b2f", "cool": "#5fc8ff",
                 "outline": "#050202", "edge": "#f2e6d0", "scan": False, "glow": None},
    "vapor":    {"ramp": ["#2b1060", "#5a3aa8", "#8f7ae0", "#c3b5ff", "#ffffff"], "warm": "#ff5fa2", "cool": "#00d1b2",
                 "outline": "#120a2e", "edge": "#00d1b2", "scan": False, "glow": None},
    "amber":    {"ramp": ["#1a0f00", "#4d2e00", "#a86600", "#ffb000", "#ffe7a8"], "warm": "#fff4d6", "cool": "#2ec4ff",
                 "outline": "#0d0800", "edge": "#ffb000", "scan": True, "glow": None},
}


def _rgb(c: str) -> tuple[float, float, float]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _hex(r: float, g: float, b: float) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(v * 255))) for v in (r, g, b)))


def restyle(color: str, style: dict, detail: bool = True) -> str:
    """detail=False for large body areas: always shade from the ramp, never the accent."""
    import colorsys
    r, g, b = _rgb(color)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if detail and s > 0.45 and v > 0.3:
        return style["warm"] if (h < 0.17 or h > 0.83) else style["cool"]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    ramp = style["ramp"]
    return ramp[min(len(ramp) - 1, round(lum ** 0.85 * (len(ramp) - 1)))]


def darken(color: str, f: float = 0.72) -> str:
    return _hex(*(c * f for c in _rgb(color)))


def pixel_rects(colors: list[list[str | None]]) -> str:
    out = []
    for y, row in enumerate(colors):
        x = 0
        while x < len(row):
            c = row[x]
            if c is None:
                x += 1
                continue
            start = x
            while x < len(row) and row[x] == c:
                x += 1
            out.append(f'<rect x="{start}" y="{y}" width="{x - start}" height="1" fill="{c}"/>')
    return "".join(out)


def padded_sprite(spec: dict) -> list[str]:
    rows = grid(spec["map"])
    w, h = len(rows[0]), len(rows)
    size = max(w, h) + 4
    blank = "." * size
    ox, oy = (size - w) // 2, (size - h) // 2
    return [(blank[:ox] + rows[y - oy] + blank[ox + w:]) if oy <= y < oy + h else blank for y in range(size)]


def badge(spec: dict, style_name: str | None = None) -> str:
    padded = padded_sprite(spec)
    size = len(padded)
    style = STYLES.get(style_name or "")
    padded = outline(padded, "1")             # inner outline
    if not style or style["edge"]:
        padded = outline(padded, "2")         # sticker edge
    pal = {**BASE, **spec["pal"]}
    # palette keys covering >15% of the sprite are "body" colors, not details
    counts: dict[str, int] = {}
    for row in padded:
        for ch in row:
            if ch not in ".12":
                counts[ch] = counts.get(ch, 0) + 1
    total = sum(counts.values()) or 1
    body_keys = {k for k, n in counts.items() if n / total > 0.15}
    colors: list[list[str | None]] = []
    for y, row in enumerate(padded):
        line: list[str | None] = []
        for ch in row:
            if ch == ".":
                line.append(None)
            elif ch == "1":
                line.append(style["outline"] if style else "#101018")
            elif ch == "2":
                line.append(style["edge"] if style else "#ffffff")
            else:
                c = pal.get(ch, "#ff00ff")
                if style:
                    c = restyle(c, style, detail=ch not in body_keys)
                    if style["scan"] and y % 2:
                        c = darken(c)
                line.append(c)
        colors.append(line)
    body = pixel_rects(colors)
    if style and style["glow"]:
        body = (f'<defs><filter id="g" x="-20%" y="-20%" width="140%" height="140%">'
                f'<feGaussianBlur stdDeviation="0.7" result="b"/><feFlood flood-color="{style["glow"]}" flood-opacity=".8"/>'
                f'<feComposite in2="b" operator="in" result="c"/><feMerge><feMergeNode in="c"/>'
                f'<feMergeNode in="SourceGraphic"/></feMerge></filter></defs><g filter="url(#g)">{body}</g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
            f'shape-rendering="crispEdges">{body}</svg>\n')


def logo_svg() -> str:
    rows = grid(LOGO)
    w, h = len(rows[0]), len(rows)
    grad = ('<defs><linearGradient id="ppPortal" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" style="stop-color:var(--accent-2, #ff3df0)"/>'
            '<stop offset="1" style="stop-color:var(--panel, #1a1040)"/></linearGradient></defs>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" shape-rendering="crispEdges" '
            f'class="pp-logo">{grad}{rects(rows, LOGO_FILLS)}</svg>\n')


def main() -> None:
    out = ROOT / "consoles" / "badges"
    out.mkdir(parents=True, exist_ok=True)
    for key, spec in SPRITES.items():
        (out / f"{key}.svg").write_text(badge(spec), encoding="utf-8")
    for style in STYLES:
        folder = out / style
        folder.mkdir(exist_ok=True)
        for key, spec in SPRITES.items():
            (folder / f"{key}.svg").write_text(badge(spec, style), encoding="utf-8")
    print(f"wrote {len(STYLES)} badge styles: {', '.join(STYLES)}")
    img = ROOT / "web" / "img"
    img.mkdir(parents=True, exist_ok=True)
    (img / "logo.svg").write_text(logo_svg(), encoding="utf-8")
    (img / "favicon.svg").write_text(logo_svg(), encoding="utf-8")
    print(f"wrote {len(SPRITES)} badges + logo")


if __name__ == "__main__":
    main()
