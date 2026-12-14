"""Download the open-licensed (SIL OFL) pixel/retro fonts into web/fonts/.

Fonts are committed to the repo so the hub works fully offline; run this only
to add or refresh fonts. Source: the official google/fonts GitHub repository.
Add a font: append to FONTS, run this, then add an @font-face in web/css/fonts.css
and list the family in docs/THEMES.md.
"""
import sys
import urllib.request
from pathlib import Path

BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {
    "PressStart2P-Regular.ttf": "pressstart2p/PressStart2P-Regular.ttf",
    "VT323-Regular.ttf": "vt323/VT323-Regular.ttf",
    "Silkscreen-Regular.ttf": "silkscreen/Silkscreen-Regular.ttf",
    "Silkscreen-Bold.ttf": "silkscreen/Silkscreen-Bold.ttf",
    "Orbitron.ttf": "orbitron/Orbitron%5Bwght%5D.ttf",
    "Exo2.ttf": "exo2/Exo2%5Bwght%5D.ttf",
    "Bungee-Regular.ttf": "bungee/Bungee-Regular.ttf",
    "RussoOne-Regular.ttf": "russoone/RussoOne-Regular.ttf",
    "Audiowide-Regular.ttf": "audiowide/Audiowide-Regular.ttf",
    "Monoton-Regular.ttf": "monoton/Monoton-Regular.ttf",
}

out = Path(__file__).resolve().parents[1] / "web" / "fonts"
out.mkdir(parents=True, exist_ok=True)
failed = 0
for name, path in FONTS.items():
    dest = out / name
    if dest.exists() and "--force" not in sys.argv:
        print("have", name)
        continue
    try:
        with urllib.request.urlopen(BASE + path, timeout=30) as r:
            dest.write_bytes(r.read())
        print("got ", name, dest.stat().st_size, "bytes")
    except Exception as exc:  # noqa: BLE001
        failed += 1
        print("FAIL", name, exc)
sys.exit(1 if failed else 0)
