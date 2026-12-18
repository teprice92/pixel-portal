// Background particle layer. Kinds: none | pixels | stars | coins | sparkles | bubbles | snow | rain | petals.
// Colors default to the theme accents. Pauses when hidden or reduced motion is on.

const canvas = document.getElementById("particles");
const ctx = canvas.getContext("2d");
let parts = [];
let kind = "none";
let colors = [];
let raf = 0;
let paused = false;   // lite mode
const reduced = matchMedia("(prefers-reduced-motion: reduce)");

function size() {
  canvas.width = innerWidth;
  canvas.height = innerHeight;
}
addEventListener("resize", size);
size();

const rnd = (a, b) => a + Math.random() * (b - a);
const pick = (arr) => arr[Math.floor(Math.random() * arr.length)];

function spawn(initial) {
  const w = canvas.width, h = canvas.height;
  const p = { x: rnd(0, w), y: initial ? rnd(0, h) : h + 20, c: pick(colors), t: rnd(0, 6.28) };
  switch (kind) {
    case "pixels": Object.assign(p, { s: Math.round(rnd(3, 8)), vy: rnd(-0.6, -0.15), vx: rnd(-0.1, 0.1), a: rnd(0.25, 0.7) }); break;
    case "stars": Object.assign(p, { y: rnd(0, h), s: rnd(0.6, 2.4), vy: 0, vx: rnd(-0.35, -0.05), a: rnd(0.3, 1) }); if (!initial) p.x = w + 5; break;
    case "coins": Object.assign(p, { s: rnd(8, 14), vy: rnd(-0.7, -0.3), vx: 0, a: 0.55 }); break;
    case "sparkles": Object.assign(p, { y: rnd(0, h), s: rnd(2, 5), vy: rnd(-0.15, 0.15), vx: rnd(-0.15, 0.15), a: 0, life: 0, max: rnd(120, 300) }); break;
    case "bubbles": Object.assign(p, { s: rnd(4, 16), vy: rnd(-0.5, -0.15), vx: 0, a: rnd(0.15, 0.4) }); break;
    case "snow": Object.assign(p, { y: initial ? rnd(0, h) : -10, s: rnd(1.5, 4), vy: rnd(0.4, 1.4), vx: rnd(-0.4, 0.2), a: rnd(0.4, 0.9) }); break;
    case "rain": Object.assign(p, { y: initial ? rnd(0, h) : -30, s: rnd(10, 22), vy: rnd(7, 12), vx: -1.2, a: rnd(0.15, 0.35) }); break;
    case "petals": Object.assign(p, { y: initial ? rnd(0, h) : -10, s: rnd(4, 8), vy: rnd(0.5, 1.2), vx: rnd(-0.9, -0.2), a: rnd(0.5, 0.9) }); break;
  }
  return p;
}

function draw() {
  raf = 0;
  if (kind === "none" || paused || document.hidden || reduced.matches) { ctx.clearRect(0, 0, canvas.width, canvas.height); return; }
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const w = canvas.width, h = canvas.height;
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i];
    p.x += p.vx; p.y += p.vy; p.t += 0.05;
    ctx.fillStyle = p.c;
    if (kind === "pixels") {
      ctx.globalAlpha = p.a;
      ctx.fillRect(Math.round(p.x), Math.round(p.y), p.s, p.s);
    } else if (kind === "stars") {
      ctx.globalAlpha = p.a * (0.6 + 0.4 * Math.sin(p.t));
      ctx.fillRect(p.x, p.y, p.s, p.s);
    } else if (kind === "coins") {
      ctx.globalAlpha = p.a;
      const sw = Math.max(2, Math.abs(Math.cos(p.t)) * p.s);
      ctx.fillRect(Math.round(p.x - sw / 2), Math.round(p.y - p.s / 2), Math.round(sw), Math.round(p.s * 1.3));
      ctx.globalAlpha = p.a * 0.6;
      ctx.fillStyle = "#000";
      ctx.fillRect(Math.round(p.x - 1), Math.round(p.y - p.s / 4), 2, Math.round(p.s * 0.8));
    } else if (kind === "sparkles") {
      p.life++;
      ctx.globalAlpha = Math.sin((p.life / p.max) * Math.PI) * 0.9;
      const s = p.s;
      ctx.fillRect(p.x - s, p.y - 0.75, s * 2, 1.5);
      ctx.fillRect(p.x - 0.75, p.y - s, 1.5, s * 2);
    } else if (kind === "bubbles") {
      ctx.globalAlpha = p.a;
      ctx.strokeStyle = p.c;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(p.x + Math.sin(p.t) * 6, p.y, p.s, 0, 6.283);
      ctx.stroke();
    } else if (kind === "snow") {
      ctx.globalAlpha = p.a;
      p.x += Math.sin(p.t) * 0.3;
      ctx.beginPath(); ctx.arc(p.x, p.y, p.s / 2, 0, 6.283); ctx.fill();
    } else if (kind === "rain") {
      ctx.globalAlpha = p.a;
      ctx.strokeStyle = p.c; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(p.x + p.vx * 2, p.y + p.s); ctx.stroke();
    } else if (kind === "petals") {
      ctx.globalAlpha = p.a;
      ctx.save(); ctx.translate(p.x + Math.sin(p.t) * 8, p.y); ctx.rotate(p.t);
      ctx.beginPath(); ctx.ellipse(0, 0, p.s, p.s / 2.2, 0, 0, 6.283); ctx.fill(); ctx.restore();
    }
    const falling = kind === "snow" || kind === "rain" || kind === "petals";
    const dead = falling ? (p.y > h + 30 || p.x < -30) : (p.y < -30 || p.x < -10 || (kind === "sparkles" && p.life > p.max));
    if (dead) parts[i] = spawn(false);
  }
  ctx.globalAlpha = 1;
  raf = requestAnimationFrame(draw);
}

export function setParticles(theme) {
  const cfg = theme.particles;
  kind = cfg.kind;
  colors = cfg.colors?.length ? cfg.colors : [theme.colors.accent, theme.colors.accent2, theme.colors.fg];
  const base = { pixels: 40, stars: 110, coins: 14, sparkles: 45, bubbles: 30, snow: 90, rain: 120, petals: 28 }[kind] || 0;
  const n = Math.round(base * cfg.density);
  parts = Array.from({ length: n }, () => spawn(true));
  if (!raf) raf = requestAnimationFrame(draw);
}

/** Lite mode: stop drawing particles (they redraw the whole screen every frame). */
export function pauseParticles(on) {
  paused = on;
  if (!on && !raf) raf = requestAnimationFrame(draw);
}

document.addEventListener("visibilitychange", () => { if (!document.hidden && !raf) raf = requestAnimationFrame(draw); });
