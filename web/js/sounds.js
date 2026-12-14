// Tiny Web Audio synth: each theme ships note lists instead of audio files,
// so sounds work offline and a new theme only needs a few numbers.
// A note is [frequencyHz, seconds, delayMs].

let ctx = null;
let master = null;
let enabled = true;
let volume = 0.6;

function ensure() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
    master = ctx.createGain();
    master.connect(ctx.destination);
  }
  if (ctx.state === "suspended") ctx.resume();
  master.gain.value = volume * 0.25;
  return ctx;
}

export function configure({ sounds, volume: v }) {
  enabled = sounds !== false;
  if (typeof v === "number") volume = Math.max(0, Math.min(100, v)) / 100;
}

export function play(notes, wave = "square", gain = 1) {
  if (!enabled || !notes?.length || !ensure()) return;
  const now = ctx.currentTime;
  for (const [freq, dur, delay] of notes) {
    const t0 = now + delay / 1000;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = wave;
    osc.frequency.setValueAtTime(freq, t0);
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(0.9 * gain, t0 + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    osc.connect(g).connect(master);
    osc.start(t0);
    osc.stop(t0 + dur + 0.05);
  }
}

export function themeSound(theme, which) {
  const s = theme?.sounds;
  if (s) play(s[which], s.wave, s.volume ?? 1);
}

// Unlock audio on first touch (browsers block sound until a gesture).
window.addEventListener("pointerdown", () => ensure(), { once: true });
