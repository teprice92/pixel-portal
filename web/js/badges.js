// Console badges: pixel-art images or modern vector badges drawn in the DOM.
//
// Badge styles
//   classic                 the original pixel sprites (consoles/badges/<id>.svg)
//   <pixel style>           themed pixel sets (consoles/badges/<style>/<id>.svg, tools/make_art.py)
//   smooth                  drawings of the consoles, not pixelated (tools/make_smooth_badges.py)
//   photo                   photos of the consoles (tools/make_photo_badges.py, credits next to them)
//   modern-card             solid gradient card in the console's color, big short label
//   modern-glass            frosted card with a glowing console-color border
//   modern-minimal          just the icon and label, no card
// A theme picks its default with "badges"; Settings → Display → Badge style can override it.
// Modern badges use the theme's fonts, so they always match and stay sharp at any size.

export const PICTURES = ["smooth", "photo"];   // shown bigger, and never with hard pixels
export const MODERN = ["modern-card", "modern-glass", "modern-minimal"];

// Original, generic line icons (24×24, stroke = currentColor).
const ICONS = {
  cartridge: '<rect x="5" y="2.5" width="14" height="19" rx="2"/><path d="M8.5 2.5v4h7v-4M8.5 12h7M8.5 15.5h7"/>',
  disc: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M12 5.5a6.5 6.5 0 0 1 6.5 6.5"/>',
  handheld: '<rect x="6" y="2" width="12" height="20" rx="2.5"/><rect x="8.5" y="4.5" width="7" height="6" rx="1"/><path d="M9.5 14.5v3M8 16h3"/><circle cx="15" cy="15" r=".9"/><circle cx="14" cy="17.5" r=".9"/>',
  cube: '<path d="M12 2.5l8.5 4.75v9.5L12 21.5l-8.5-4.75v-9.5z"/><path d="M3.5 7.25L12 12l8.5-4.75M12 12v9.5"/>',
  joystick: '<rect x="4" y="14" width="16" height="6.5" rx="2"/><path d="M12 14V7.5"/><circle cx="12" cy="5" r="2.5"/><circle cx="7.5" cy="17.25" r="1"/>',
  motion: '<rect x="9" y="2" width="6" height="20" rx="3"/><circle cx="12" cy="6.5" r="1.2"/><path d="M12 10.5v3M10.5 12h3"/><path d="M4.5 8.5a6 6 0 0 0 0 7M19.5 8.5a6 6 0 0 1 0 7"/>',
  controller: '<path d="M7 7.5h10a5 5 0 0 1 5 5 3.5 3.5 0 0 1-6.3 2.1L14.5 13h-5l-1.2 1.6A3.5 3.5 0 0 1 2 12.5a5 5 0 0 1 5-5z"/><path d="M7 9.8v3.4M5.3 11.5h3.4"/><circle cx="16" cy="10.5" r=".9"/><circle cx="18" cy="12.5" r=".9"/>',
};

function isLight(hex) {
  const m = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!m) return false;
  const n = parseInt(m[1], 16);
  return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255 > 0.62;
}

export function iconSvg(kind) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[kind] || ICONS.controller}</svg>`;
}

/** Which badge style applies: user override, else the theme's choice. */
export function resolveStyle(engine, uiOverride, themeId) {
  const theme = themeId ? engine.get(themeId) : engine.current;
  if (uiOverride && uiOverride !== "theme") return uiOverride;
  return theme?.badges || "classic";
}

/**
 * Build the badge element for a console.
 * @param {object} c console from consoles.json (id, name, short, icon, year, color)
 */
export function badgeEl(engine, c, { style, themeId, color, casing } = {}) {
  if (MODERN.includes(style)) {
    const el = document.createElement("span");
    el.className = `mbadge ${style}`;
    const bc = color || c.color || "var(--accent)";
    el.style.setProperty("--bc", bc);
    if (isLight(bc)) el.classList.add("light");
    const label = c.short || c.name;
    el.innerHTML = `<span class="mb-icon">${iconSvg(c.icon)}</span>`
      + `<b class="mb-label${label.length > 4 ? " long" : ""}"></b>`
      + (c.year ? `<small class="mb-year">${c.year}</small>` : "");
    el.querySelector(".mb-label").textContent = label;
    return el;
  }
  const img = document.createElement("img");
  img.alt = "";
  img.draggable = false;
  if (PICTURES.includes(style)) img.className = "picture";
  img.src = engine.badgeUrl(c.id, themeId, style, casing);
  return img;
}
