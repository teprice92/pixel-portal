---
name: add-theme
description: Add a new visual theme to Pixel Portal (the retro game switch hub) — colors, fonts, tile style, background art, particles, synth sounds and copy. Use when asked to make, design, tweak or add a theme/skin/look.
---

# Add a Pixel Portal theme

Themes are folders in `themes/`; the server auto-discovers them. Full field reference: `docs/THEMES.md`.

1. **Pick an id** (lowercase-with-dashes) and a parent. Most themes extend `pixel-portal`.
   ```
   .venv\Scripts\python tools/new_theme.py <id> --name "<Name>" --tagline "<one line>" --extends pixel-portal
   ```
2. **Edit `themes/<id>/theme.json`.** Only keep keys that differ from the parent. Decide:
   - palette: `bg`, `panel`, `panel2`, `fg`, `muted`, `accent`, `accent2`, `accentFg`, `line`, `glow`
     (`fg` on `bg` ≥ 4.5:1; `accentFg` on `accent` ≥ 3:1)
   - fonts from the installed list only (pixel fonts: Press Start 2P, Silkscreen, VT323)
   - `shape.tileStyle` (`flat`/`bevel`/`glass`/`cartridge`/`neon`), `radius`, `border`
   - `background` gradient and/or an image file in the folder, `overlay`, `drift`
   - `particles.kind`, `sounds` note lists, `lights.ambient`, `copy` strings
   - `badges`: a console badge style matching the theme (`phosphor`, `neon`, `chrome`, `hologram`, `noir`,
     `gold`, `ink`, `vapor`, `amber`, or `classic`). If none fits, add a style to `STYLES` in
     `tools/make_art.py` (shade ramp + warm/cool accents + outline/edge + scan/glow) and run it.
3. **HD art (optional):** generate an original 16:9 scene (no text, logos or franchise characters;
   ask for a dark, calm center so tiles stay readable), save it in the theme folder as `bg.webp` (~1600px wide, under 200 KB):
   `python -c "from PIL import Image; Image.open('in.png').convert('RGB').resize((1600,900)).save('themes/<id>/bg.webp', quality=80)"`
   then set `"background": {"image": "bg.webp", "dim": 45}` (raise `dim` if text is hard to read).
   **Simple art (optional):** write `themes/<id>/bg.svg` (320×180 viewBox, `preserveAspectRatio="xMidYMid slice"`,
   low opacity shapes so tiles stay readable) and set `"background": {"image": "bg.svg"}`.
   Optional `theme.css` for extra touches (plain selectors; see docs). Never reference internet URLs.
4. **Validate:** `.venv\Scripts\python tools/validate_themes.py` — fix every error; consider warnings.
5. **Preview:** start the `pixel-portal-mock` launch config, viewport 1280×720, open 🎨 Theme, pick it,
   tap a tile, open ✎ editor and ⚙ Settings. Screenshot the main screen to check readability.
6. Run `.venv\Scripts\python -m pytest -q` (includes a test that every theme validates).

Don't copy a real game's or company's logos, characters or trademarked art — evoke an era instead.
