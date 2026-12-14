"""Scaffold a new theme folder.

  python tools/new_theme.py galaxy-quest --name "Galaxy Quest" --extends pixel-portal

Creates themes/<id>/theme.json that extends a parent, so you only change what's
different. Then edit it, run tools/validate_themes.py, and pick it in the app.
"""
import argparse
import json
import re
import sys
from pathlib import Path

THEMES = Path(__file__).resolve().parents[1] / "themes"

ap = argparse.ArgumentParser()
ap.add_argument("id", help="folder name: lowercase-with-dashes")
ap.add_argument("--name")
ap.add_argument("--extends", default="pixel-portal")
ap.add_argument("--tagline", default="")
a = ap.parse_args()

if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}", a.id):
    sys.exit("id must be lowercase letters, numbers and dashes")
folder = THEMES / a.id
if folder.exists():
    sys.exit(f"{folder} already exists")
if not (THEMES / a.extends / "theme.json").exists():
    sys.exit(f"parent theme '{a.extends}' not found")
parent = json.loads((THEMES / a.extends / "theme.json").read_text(encoding="utf-8"))
folder.mkdir()
theme = {
    "name": a.name or a.id.replace("-", " ").title(),
    "tagline": a.tagline,
    "extends": a.extends,
    "order": 60,
    "colors": parent.get("colors", {}),
    "fonts": parent.get("fonts", {}),
    "shape": parent.get("shape", {}),
    "background": {"image": None, "gradient": parent.get("background", {}).get("gradient"), "overlay": "scanlines", "drift": True},
    "particles": parent.get("particles", {}),
    "lights": parent.get("lights", {}),
    "copy": parent.get("copy", {}),
}
(folder / "theme.json").write_text(json.dumps(theme, indent=2) + "\n", encoding="utf-8")
print(f"created {folder / 'theme.json'} — edit it, then run: python tools/validate_themes.py")
