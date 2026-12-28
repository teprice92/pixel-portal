# Pixel Portal themes

A theme is **one folder** in `themes/`. The server lists every `themes/<id>/theme.json`
at `/api/themes`, so adding a folder is the entire registration. No code changes.

```
themes/my-theme/
  theme.json     required — the settings below
  theme.css      optional — extra CSS, loaded only while this theme is active
  badges/        optional — hand-made console badges for this theme: <console id>.svg|png|webp (e.g. badges/n64.png)
  bg.webp        optional — background art referenced by background.image (webp/svg/png/jpg; ~1600×900, <200 KB)
```

Quick start: `python tools/new_theme.py my-theme --name "My Theme" --extends pixel-portal`,
edit `theme.json`, run `python tools/validate_themes.py`, then pick it under 🎨 Theme.

## Inheritance
`"extends": "pixel-portal"` starts from another theme; you only list what's different.
Objects merge key-by-key; arrays and plain values replace. Set a value to `null` to clear it
(e.g. `"background": { "image": null }` drops the parent's picture). An inherited
`background.image` is loaded from the parent's folder. `pixel-portal` is the base theme and
must stay complete.

## theme.json reference

| Key | Type | Notes |
|---|---|---|
| `name` | string | Shown in the picker |
| `tagline` | string | Under the logo |
| `extends` | theme id \| null | Parent theme |
| `order` | number | Picker position (low first) |
| `badges` | badge style | Console badge style: `modern-card` `modern-glass` `modern-minimal` (vector, drawn in the theme's fonts), `classic` pixel, `smooth` (drawn consoles, not pixelated), `photo` (photos of the consoles), or a themed pixel set in `consoles/badges/` — `phosphor` `neon` `chrome` `hologram` `noir` `gold` `ink` `vapor` `amber`. Files in the theme's own `badges/` folder override single consoles |
| `colors.bg` | hex | Page background |
| `colors.panel`, `colors.panel2` | hex | Tiles, buttons, sheets (panel2 = lighter, used in gradients) |
| `colors.fg`, `colors.muted` | hex | Main and secondary text — keep `fg` on `bg` ≥ 4.5:1 contrast |
| `colors.accent`, `colors.accent2` | hex | Highlights, glows, selected buttons; accent2 = second color for art |
| `colors.accentFg` | hex | Text on accent-colored buttons |
| `colors.danger` | hex | Destructive buttons, errors |
| `colors.line` | hex | Borders |
| `colors.glow` | hex | Logo/title glow |
| `fonts.display` | font | Headings, tile names. One of the installed fonts below |
| `fonts.body` | font | Everything else |
| `fonts.nameSize` | px 10–40 | Tile name size (pixel fonts look best ~14–16) |
| `type.caps` | bool | Uppercase display text |
| `type.tracking` | em −0.1–0.5 | Letter spacing for display text |
| `type.weight` | 100–900 | Display weight |
| `shape.radius` | px 0–40 | Corner roundness |
| `shape.border` | px 0–8 | Border width |
| `shape.tileStyle` | `flat` `bevel` `glass` `cartridge` `neon` | Console tile look. `neon` borders glow in each console's color |
| `background.image` | filename \| null | Image in the theme folder, layered over the gradient |
| `background.gradient` | CSS gradient | Any `linear-gradient(...)`/`radial-gradient(...)` |
| `background.overlay` | `none` `scanlines` `crt` `grid` | Screen effect (`grid` = synthwave floor) |
| `background.drift` | bool | Slow pan/zoom of the background |
| `background.dim` | 0–90 | % darkening over the background so text stays readable (photos: 40–55) |
| `particles.kind` | `none` `pixels` `stars` `coins` `sparkles` `bubbles` `snow` `rain` `petals` | Ambient animation |
| `particles.colors` | hex[] | Defaults to accent, accent2, fg |
| `particles.density` | 0–3 | Multiplier |
| `sounds.wave` | `square` `sine` `triangle` `sawtooth` | Synth voice |
| `sounds.volume` | number | Relative loudness (sawtooth is loud — try 0.5) |
| `sounds.select` / `tap` / `boot` | `[[hz, seconds, delayMs], …]` | Notes for: switching consoles, button taps, applying the theme |
| `lights.ambient` | hex \| null | When the theme is applied, sets the "other cubes" light color |
| `copy.switchVerb` | string | Toast text: "Warping to N64…" |
| `copy.selectedText` | string | Ribbon on the active tile + "Now playing" label |
| `copy.bootText` | string | Blinking screensaver text |

Installed fonts (offline, SIL OFL): `Press Start 2P`, `VT323`, `Silkscreen`, `Orbitron`, `Exo 2`,
`Bungee`, `Russo One`, `Audiowide`, `Monoton` (decorative — use for the logo/title only), `system-ui`.
New font: add it to `tools/fetch_fonts.py`, run it, add an `@font-face` to `web/css/fonts.css`,
and add the family to `FONTS` in both `web/js/theme-engine.js` and `tools/validate_themes.py`.

Note frequencies: C4 262, E4 330, G4 392, A4 440, C5 523, E5 659, G5 784, C6 1047, E6 1319.

## Console badges
Each theme picks a badge **style**. `tools/make_art.py` re-renders every console sprite in each style
(see `STYLES` there: a shade ramp, warm/cool accent colors for buttons and lights, outline, sticker edge,
optional CRT scanlines and glow). New style: add an entry to `STYLES`, run `python tools/make_art.py`, set
`"badges": "<style>"`. For one-off art (e.g. a painted badge for a single console), drop
`themes/<id>/badges/<console id>.png` — it beats the style for that console. Uploaded user logos always win.

Modern badges (`web/js/badges.js`) show the console's `short` label and `icon` from `consoles/consoles.json`, colored
with the console color. `smooth` badges are drawn by `tools/make_smooth_badges.py`; `photo` badges are made from photos by
`tools/make_photo_badges.py`, with sources and licenses in `consoles/badges/photo/CREDITS.md`. Both come in every
**casing** of `consoles/casings.json` (picked per input): add one there, then run `tools/make_smooth_badges.py` and
`tools/make_photo_badges.py --casings`. Users can override any theme in *Settings → Display → Badge style*.

## theme.css
Loaded only while the theme (or a theme that extends it) is active, so use plain selectors.
Useful hooks: `.tile` (console tile; `--c` = that console's color), `.tile.active`, `.tile .name`,
`.brand h1` (title), `#nowName`, `.btn`, `.seg`, `.sheet`, `#bg-art`, `#overlay`.
Use theme variables (`var(--accent)`) rather than repeating colors. No URLs to the internet.

## Checklist for a good theme
- `python tools/validate_themes.py` passes with no errors.
- Preview it at 1280×720: names readable on every tile, active tile clearly stands out.
- Open Settings and the on-screen keyboard — sheets use the same tokens.
- Respect `prefers-reduced-motion` in custom animations (base CSS already disables animations).
