// Pixel Portal theme engine.
//
// A theme is a folder: themes/<id>/theme.json (+ optional theme.css, images).
// The server lists every folder at /api/themes, so adding a folder is the whole
// registration. This engine validates each theme, resolves `extends`, turns it
// into CSS custom properties on [data-theme="<id>"], and applies it.
// Schema reference: docs/THEMES.md. Keep DEFAULTS and that doc in sync.

export const FONTS = [
  "Press Start 2P", "VT323", "Silkscreen", "Orbitron", "Exo 2", "Bungee",
  "Russo One", "Audiowide", "Monoton", "system-ui",
];
const FALLBACK = { "VT323": "monospace", "Press Start 2P": "monospace", "Silkscreen": "monospace" };

export const DEFAULTS = {
  name: "Untitled", tagline: "", extends: null, badges: "classic",
  colors: {
    bg: "#0b0620", panel: "#1a1040", panel2: "#26185a", fg: "#f4f0ff", muted: "#a99ccf",
    accent: "#39f5ff", accent2: "#ff3df0", accentFg: "#0b0620", danger: "#ff4d6d", line: "#3b2a7a", glow: "#39f5ff",
  },
  fonts: { display: "Press Start 2P", body: "Exo 2", nameSize: 18 },
  type: { caps: true, tracking: 0.04, weight: 400 },
  shape: { radius: 14, border: 2, tileStyle: "bevel" },
  background: { image: null, gradient: "radial-gradient(circle at 50% 0%, #2a1470, #0b0620 70%)", overlay: "scanlines", drift: true, dim: 35 },
  particles: { kind: "pixels", colors: [], density: 1 },
  sounds: {
    wave: "square", volume: 1,
    select: [[523, 0.08, 0], [659, 0.08, 80], [784, 0.08, 160], [1047, 0.16, 240]],
    tap: [[880, 0.04, 0]],
    boot: [[392, 0.1, 0], [523, 0.1, 110], [659, 0.1, 220], [784, 0.25, 330]],
  },
  lights: { ambient: null },
  copy: { switchVerb: "Warping to", selectedText: "Now playing", bootText: "Press start" },
};

const ENUMS = {
  tileStyle: ["flat", "bevel", "glass", "cartridge", "neon"],
  overlay: ["none", "scanlines", "crt", "grid"],
  particles: ["none", "pixels", "stars", "coins", "sparkles", "bubbles", "snow", "rain", "petals"],
  wave: ["square", "sine", "triangle", "sawtooth"],
};

const isObj = (v) => v && typeof v === "object" && !Array.isArray(v);
function merge(base, over) {
  const out = structuredClone(base);
  for (const [k, v] of Object.entries(over || {})) {
    out[k] = isObj(v) && isObj(out[k]) ? merge(out[k], v) : structuredClone(v);
  }
  return out;
}
const okColor = (v) => typeof v === "string" && CSS.supports("color", v);
const clamp = (v, lo, hi, d) => (typeof v === "number" && isFinite(v) ? Math.min(hi, Math.max(lo, v)) : d);

/** Fix every field so a typo can never break the UI; returns {theme, warnings}. */
export function validate(raw, parent = DEFAULTS) {
  const warnings = [];
  const t = merge(parent, raw);
  const D = parent;
  for (const [k, v] of Object.entries(t.colors)) {
    if (!okColor(v)) { warnings.push(`colors.${k} "${v}" is not a color`); t.colors[k] = D.colors[k] ?? DEFAULTS.colors[k]; }
  }
  for (const k of ["display", "body"]) {
    if (!FONTS.includes(t.fonts[k])) { warnings.push(`fonts.${k} "${t.fonts[k]}" not installed`); t.fonts[k] = D.fonts[k]; }
  }
  t.fonts.nameSize = clamp(t.fonts.nameSize, 10, 40, D.fonts.nameSize);
  t.type.tracking = clamp(t.type.tracking, -0.1, 0.5, D.type.tracking);
  t.type.weight = clamp(t.type.weight, 100, 900, D.type.weight);
  t.shape.radius = clamp(t.shape.radius, 0, 40, D.shape.radius);
  t.shape.border = clamp(t.shape.border, 0, 8, D.shape.border);
  if (!ENUMS.tileStyle.includes(t.shape.tileStyle)) { warnings.push(`shape.tileStyle "${t.shape.tileStyle}"`); t.shape.tileStyle = D.shape.tileStyle; }
  if (!ENUMS.overlay.includes(t.background.overlay)) { warnings.push(`background.overlay "${t.background.overlay}"`); t.background.overlay = "none"; }
  if (!ENUMS.particles.includes(t.particles.kind)) { warnings.push(`particles.kind "${t.particles.kind}"`); t.particles.kind = "none"; }
  t.particles.density = clamp(t.particles.density, 0, 3, 1);
  t.background.dim = clamp(t.background.dim, 0, 90, 35);
  t.particles.colors = (t.particles.colors || []).filter(okColor);
  if (!ENUMS.wave.includes(t.sounds.wave)) t.sounds.wave = "square";
  for (const k of ["select", "tap", "boot"]) {
    if (!Array.isArray(t.sounds[k]) || !t.sounds[k].every((n) => Array.isArray(n) && n.length === 3 && n.every((x) => typeof x === "number"))) {
      warnings.push(`sounds.${k} must be [[freqHz, seconds, delayMs], ...]`); t.sounds[k] = D.sounds[k];
    }
  }
  if (t.lights.ambient && !okColor(t.lights.ambient)) t.lights.ambient = null;
  if (typeof t.badges !== "string" || !/^[a-z0-9-]+$/.test(t.badges)) t.badges = "classic";
  if (contrast(t.colors.fg, t.colors.bg) < 4.5) warnings.push("fg/bg contrast is low — text may be hard to read");
  if (contrast(t.colors.accentFg, t.colors.accent) < 3) warnings.push("accentFg on accent contrast is low");
  return { theme: t, warnings };
}

function lum(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  if (!m) return 0.5;
  const n = parseInt(m[1], 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => {
    c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}
export function contrast(a, b) {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

// "PP Icons" (web/css/icon-fonts.css) supplies the button symbols/emoji, so they show even where
// the device has no emoji font (Raspberry Pi OS).
const fontStack = (f) => `"${f}", "PP Icons", ${FALLBACK[f] || "system-ui, sans-serif"}`;

const TILE_STYLES = {
  flat: { "--tile-bg": "var(--panel)", "--tile-border": "var(--border-w) solid var(--line)", "--tile-shadow": "none" },
  bevel: {
    "--tile-bg": "linear-gradient(180deg, var(--panel-2), var(--panel))",
    "--tile-border": "var(--border-w) solid var(--line)",
    "--tile-shadow": "inset 3px 3px 0 rgba(255,255,255,.14), inset -3px -3px 0 rgba(0,0,0,.35), 0 5px 0 rgba(0,0,0,.45)",
  },
  glass: {
    "--tile-bg": "color-mix(in srgb, var(--panel) 50%, transparent)",
    "--tile-border": "1px solid rgba(255,255,255,.22)",
    "--tile-shadow": "inset 0 1px 0 rgba(255,255,255,.3), 0 10px 30px rgba(0,0,0,.35)",
    "--tile-blur": "blur(10px) saturate(1.3)",
  },
  cartridge: {
    "--tile-bg": "repeating-linear-gradient(180deg, transparent 0 18px, rgba(0,0,0,.08) 18px 20px), linear-gradient(180deg, var(--panel-2), var(--panel))",
    "--tile-border": "var(--border-w) solid var(--line)",
    "--tile-shadow": "inset 0 -10px 0 rgba(0,0,0,.25), 0 6px 0 rgba(0,0,0,.45)",
    "--tile-notch": "1",
  },
  neon: {
    "--tile-bg": "color-mix(in srgb, var(--bg) 60%, transparent)",
    "--tile-border": "2px solid var(--c)",
    "--tile-shadow": "0 0 12px color-mix(in srgb, var(--c) 60%, transparent), inset 0 0 18px color-mix(in srgb, var(--c) 25%, transparent)",
  },
};

export function tokens(t) {
  const c = t.colors;
  const art = [];
  if (t.background.image) art.push(`url("/themes/${t.imageBase || t.id}/${t.background.image}")`);
  if (t.background.gradient) art.push(t.background.gradient);
  return {
    "--bg": c.bg, "--panel": c.panel, "--panel-2": c.panel2, "--fg": c.fg, "--muted": c.muted,
    "--accent": c.accent, "--accent-2": c.accent2, "--accent-fg": c.accentFg, "--danger": c.danger,
    "--line": c.line, "--glow": c.glow,
    "--font-display": fontStack(t.fonts.display), "--font-body": fontStack(t.fonts.body),
    "--name-size": `${t.fonts.nameSize}px`,
    "--display-case": t.type.caps ? "uppercase" : "none", "--display-track": `${t.type.tracking}em`,
    "--display-weight": String(t.type.weight),
    "--radius": `${t.shape.radius}px`, "--border-w": `${t.shape.border}px`,
    "--bg-art": art.length ? art.join(", ") : "none", "--bg-dim": `${t.background.dim}%`,
    "--tile-notch": "0", "--tile-blur": "none",
    ...TILE_STYLES[t.shape.tileStyle],
  };
}

export class ThemeEngine {
  constructor() {
    this.themes = new Map();  // id -> resolved theme
    this.styles = new Set();  // badge style folders in consoles/badges/
    this.current = null;
    this.listeners = [];
    this.style = document.getElementById("theme-tokens");
    this.extra = document.getElementById("theme-extra");
  }

  async load() {
    const [list, styles] = await Promise.all([
      fetch("/api/themes").then((r) => r.json()),
      fetch("/api/badge-styles").then((r) => r.json()).catch(() => []),
    ]);
    this.styles = new Set(Array.isArray(styles) ? styles : []);
    const raw = new Map(list.map((t) => [t.id, t]));
    const resolving = new Set();
    const resolve = (id) => {
      if (this.themes.has(id)) return this.themes.get(id);
      const r = raw.get(id);
      if (!r || resolving.has(id)) return null;
      resolving.add(id);
      const parent = r.extends ? resolve(r.extends) : null;
      if (r.extends && !parent) console.warn(`[theme ${id}] extends unknown theme "${r.extends}"`);
      const { theme, warnings } = validate(r, parent || DEFAULTS);
      theme.id = id; theme.hasCss = !!r.hasCss; theme.badgeFiles = r.badgeFiles || {};
      // an inherited background image still lives in the parent's folder
      theme.imageBase = r.background && "image" in r.background ? id : (parent?.imageBase || id);
      warnings.forEach((w) => console.warn(`[theme ${id}] ${w}`));
      theme.warnings = warnings;
      this.themes.set(id, theme);
      return theme;
    };
    for (const id of raw.keys()) resolve(id);
    // Tile tokens are also emitted on the tiles themselves so they can use
    // each tile's console color var(--c).
    const decl = (o) => Object.entries(o).map(([k, v]) => `${k}:${v}`).join(";");
    this.style.textContent = [...this.themes.values()].map((t) => {
      const all = tokens(t);
      const tile = Object.fromEntries(Object.entries(all).filter(([k]) => k.startsWith("--tile-")));
      const sel = `[data-theme="${t.id}"]`;
      return `${sel}{${decl(all)}}\n${sel} .tile,${sel} .tc-tiles span{${decl(tile)}}`;
    }).join("\n");
    return this.list();
  }

  /** URL of a console badge in a theme's style (theme files > style set > classic). */
  badgeUrl(consoleId, themeId, style, casing) {
    const t = themeId ? this.get(themeId) : this.current;
    const s = style || t?.badges;
    if (t?.badgeFiles?.[consoleId] && s === t.badges) return `/themes/${t.id}/badges/${t.badgeFiles[consoleId]}`;
    // photos: a console without one ("other") uses its drawing
    if (s === "photo" || s === "smooth") {
      const photo = s === "photo" && consoleId !== "other";
      return `/consoles/badges/${photo ? "photo" : "smooth"}/${casing ? `casings/${casing}/` : ""}${consoleId}.${photo ? "webp" : "svg"}`;
    }
    if (s && s !== "classic" && this.styles.has(s)) return `/consoles/badges/${s}/${consoleId}.svg`;
    return `/consoles/badges/${consoleId}.svg`;
  }

  list() { return [...this.themes.values()].sort((a, b) => (a.order ?? 50) - (b.order ?? 50) || a.name.localeCompare(b.name)); }
  get(id) { return this.themes.get(id) || this.themes.get("pixel-portal") || this.list()[0]; }

  apply(id) {
    const t = this.get(id);
    if (!t) return null;
    const html = document.documentElement;
    html.dataset.theme = t.id;
    html.dataset.overlay = t.background.overlay;
    html.dataset.drift = String(!!t.background.drift);
    // theme.css is only loaded while that theme (or a theme extending it) is
    // active, so it can use plain selectors like `.tile` (see docs/THEMES.md).
    const chain = [];
    for (let x = t; x; x = x.extends ? this.themes.get(x.extends) : null) if (x.hasCss) chain.unshift(x.id);
    this.extra.innerHTML = chain.map((cid) => `<link rel="stylesheet" href="/themes/${cid}/theme.css">`).join("");
    this.current = t;
    this.listeners.forEach((fn) => fn(t));
    return t;
  }

  onChange(fn) { this.listeners.push(fn); }
}
