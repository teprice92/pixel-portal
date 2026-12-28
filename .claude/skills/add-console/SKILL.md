---
name: add-console
description: Add a console to Pixel Portal's badge catalog (new pixel-art badge + name/year/light color). Use when asked to add a console, handheld or system to the list of badges.
---

# Add a console badge

1. In `tools/make_art.py`, add an entry to `SPRITES`:
   ```python
   "id": {"pal": {"X": "#hex"}, "map": """
   ...ascii rows...
   """},
   ```
   - Up to ~16×16 characters; `.` = transparent. Built-in palette keys: K black, D dark gray,
     G gray, L light gray, W white, R red, B blue, Y yellow, V green, O orange. Add custom keys in `pal`.
   - Draw the hardware's silhouette (or controller) in an original pixel style. **No company logos or wordmarks.**
   - The script centers the sprite and adds the dark + white sticker outline automatically.
2. Add the console to `consoles/consoles.json` in release order: `id` (same as above), `name`, `maker`,
   `year`, `color` (default cube light/glow — pick a hue not already used nearby), `short` (≤ 6 chars, the big
   label on modern badges, e.g. "N64") and `icon` (`cartridge` `disc` `handheld` `cube` `joystick` `motion`
   `controller`; add a new original line icon to `ICONS` in `web/js/badges.js` if none fits).
3. Run `.venv\Scripts\python tools/make_art.py` (also renders the console in every theme badge style) then `.venv\Scripts\python -m pytest -q`
   (a test checks every console has a badge).
4. Add a drawing to `tools/make_smooth_badges.py` (a function named after the id, listed in `DRAW`) and run it. Add a photo with
   `tools/make_photo_badges.py` (public domain or CC BY-SA only) and its line in `consoles/badges/photo/CREDITS.md`, and add its
   main face to `FACES` there (and to `DISC` if it plays discs), so see-through casings show the insides.
5. Preview: open a tile's ✎ editor in the mock app and check the badge reads at small size.
