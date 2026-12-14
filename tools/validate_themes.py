"""Check every theme folder against the schema in docs/THEMES.md.

  python tools/validate_themes.py        # exit code 1 if any theme has errors

The browser engine (web/js/theme-engine.js) also repairs bad values at
runtime, so a mistake can't break the hub — but this catches them early.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THEMES = ROOT / "themes"
FONTS = {"Press Start 2P", "VT323", "Silkscreen", "Orbitron", "Exo 2", "Bungee", "Russo One", "Audiowide", "Monoton", "system-ui"}
COLOR_KEYS = {"bg", "panel", "panel2", "fg", "muted", "accent", "accent2", "accentFg", "danger", "line", "glow"}
TOP_KEYS = {"name", "tagline", "extends", "order", "badges", "colors", "fonts", "type", "shape", "background", "particles", "sounds", "lights", "copy"}
ENUMS = {
    ("shape", "tileStyle"): {"flat", "bevel", "glass", "cartridge", "neon"},
    ("background", "overlay"): {"none", "scanlines", "crt", "grid"},
    ("particles", "kind"): {"none", "pixels", "stars", "coins", "sparkles", "bubbles", "snow", "rain", "petals"},
    ("sounds", "wave"): {"square", "sine", "triangle", "sawtooth"},
}
HEX = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def lum(h: str) -> float:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def contrast(a: str, b: str) -> float:
    x, y = sorted([lum(a), lum(b)], reverse=True)
    return (x + 0.05) / (y + 0.05)


def merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_all() -> dict[str, dict]:
    out = {}
    for p in sorted(THEMES.glob("*/theme.json")):
        out[p.parent.name] = json.loads(p.read_text(encoding="utf-8"))
    return out


def resolved(themes: dict, tid: str, seen=()) -> dict:
    t = themes[tid]
    parent = t.get("extends")
    if parent and parent in themes and parent not in seen:
        return merge(resolved(themes, parent, seen + (tid,)), t)
    return t


def check(tid: str, themes: dict) -> tuple[list[str], list[str]]:
    errors, warns = [], []
    raw = themes[tid]
    folder = THEMES / tid
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", tid):
        errors.append("folder name must be lowercase-with-dashes")
    for k in raw:
        if k not in TOP_KEYS:
            warns.append(f"unknown key '{k}' (ignored)")
    if raw.get("extends") and raw["extends"] not in themes:
        errors.append(f"extends unknown theme '{raw['extends']}'")
    if not raw.get("name"):
        errors.append("missing name")
    t = resolved(themes, tid)
    colors = t.get("colors", {})
    for k, v in colors.items():
        if k not in COLOR_KEYS:
            warns.append(f"colors.{k} is not a known token")
        if not isinstance(v, str) or not HEX.match(v):
            errors.append(f"colors.{k} should be a hex color like #ff00aa (got {v!r})")
    for k in ("display", "body"):
        f = t.get("fonts", {}).get(k)
        if f and f not in FONTS:
            errors.append(f"fonts.{k} '{f}' isn't installed — use one of: {', '.join(sorted(FONTS))}")
    for (sec, key), allowed in ENUMS.items():
        v = t.get(sec, {}).get(key)
        if v is not None and v not in allowed:
            errors.append(f"{sec}.{key} '{v}' must be one of {sorted(allowed)}")
    style = t.get("badges", "classic")
    if style not in ("classic", "modern-card", "modern-glass", "modern-minimal") and not (ROOT / "consoles" / "badges" / style).is_dir():
        errors.append(f"badges '{style}' is not a badge style — run tools/make_art.py or use one of: "
                      + ", ".join(["classic", "modern-card", "modern-glass", "modern-minimal"] + sorted(p.name for p in (ROOT / "consoles" / "badges").iterdir() if p.is_dir())))
    bdir = folder / "badges"
    if bdir.is_dir():
        known = {c["id"] for c in json.loads((ROOT / "consoles" / "consoles.json").read_text(encoding="utf-8"))["consoles"]}
        for f in bdir.iterdir():
            if f.stem not in known:
                warns.append(f"badges/{f.name} doesn't match a console id in consoles/consoles.json")
    img = raw.get("background", {}).get("image")
    if img and not (folder / img).exists():
        errors.append(f"background.image '{img}' not found in {folder}")
    for k in ("select", "tap", "boot"):
        notes = t.get("sounds", {}).get(k)
        if notes is not None and not (isinstance(notes, list) and all(isinstance(n, list) and len(n) == 3 for n in notes)):
            errors.append(f"sounds.{k} must be a list of [freqHz, seconds, delayMs]")
    if all(HEX.match(str(colors.get(k, ""))) for k in ("fg", "bg")) and contrast(colors["fg"], colors["bg"]) < 4.5:
        warns.append(f"fg/bg contrast {contrast(colors['fg'], colors['bg']):.1f}:1 is low (aim for 4.5+)")
    if all(HEX.match(str(colors.get(k, ""))) for k in ("accentFg", "accent")) and contrast(colors["accentFg"], colors["accent"]) < 3:
        warns.append("accentFg on accent contrast is low (buttons may be hard to read)")
    if (folder / "theme.css").exists():
        css = (folder / "theme.css").read_text(encoding="utf-8")
        if re.search(r"https?://|@import", css):
            errors.append("theme.css must not load anything from the internet (hub must work offline)")
    return errors, warns


def main() -> int:
    themes = load_all()
    if "pixel-portal" not in themes:
        print("✗ the base theme 'pixel-portal' is missing")
        return 1
    bad = 0
    for tid in themes:
        errors, warns = check(tid, themes)
        mark = "✗" if errors else "✓"
        print(f"{mark} {tid}")
        for e in errors:
            print(f"    error: {e}")
        for w in warns:
            print(f"    warn:  {w}")
        bad += bool(errors)
    print(f"\n{len(themes)} themes, {bad} with errors")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
