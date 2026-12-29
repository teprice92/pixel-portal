// Pixel Portal main screen: console grid, dock, live state over WebSocket.
import { ThemeEngine } from "./theme-engine.js";
import { pauseParticles, setParticles } from "./particles.js";
import { configure as configureSound, themeSound } from "./sounds.js";
import { $, $$, CLIENT_ID, api, confirmDialog, h, toast } from "./ui.js";
import { openEditor, openGames, openSettings, openThemes } from "./sheets.js";
import { openScalerRemote } from "./scaler.js";
import { CAN_INSTALL, openInstall } from "./install.js";
import { openNotes } from "./notes.js";
import { badgeEl, resolveStyle } from "./badges.js";
import { enableDragScroll } from "./drag-scroll.js";

export const app = {
  state: null,
  consoles: new Map(),
  casings: [],
  engine: new ThemeEngine(),
  logo: "",
};

enableDragScroll();

// ---------- rendering ----------
export function consoleOf(port) {
  return app.consoles.get(port.console) || app.consoles.get("other") || { id: "other", name: "Other", icon: "controller" };
}
export function badgeStyle(themeId) {
  return resolveStyle(app.engine, app.state?.ui.badge_style, themeId);
}
/** Badge element for a port: the user's uploaded logo, else the console badge in the active style. */
export function portBadge(port) {
  if (port.image) return h("img", { src: `/uploads/${port.image}`, alt: "", draggable: "false" });
  return badgeEl(app.engine, consoleOf(port), { style: badgeStyle(), color: port.color || undefined, casing: port.casing });
}
export function portColor(port) {
  return port.color || app.consoles.get(port.console)?.color || "var(--accent)";
}

let gridKey = "";
function renderGrid() {
  const s = app.state;
  // State arrives on every change (often twice per tap). Rebuilding the tiles repaints the whole grid,
  // so only do it when something they show has changed; usually it's just which one is active.
  const key = JSON.stringify([s.ports, s.ui.columns, app.engine.current?.id, badgeStyle(), app.consoles.size]);
  if (key === gridKey) {
    $$("#grid .tile").forEach((t) => t.classList.toggle("active", Number(t.dataset.port) === s.active));
    return;
  }
  gridKey = key;
  const grid = $("#grid");
  const visible = s.ports.map((p, i) => ({ ...p, index: i + 1 })).filter((p) => !p.hidden);
  grid.style.setProperty("--cols", visible.length <= 6 ? Math.min(3, visible.length) || 1 : s.ui.columns || 4);
  grid.replaceChildren(...visible.map((p) => {
    const tile = h("button", {
      class: `tile${s.active === p.index ? " active" : ""}`, "data-port": p.index,
      style: { "--c": portColor(p) }, "aria-label": `${p.name}, input ${p.index}`,
    },
    h("span", { class: "num" }, `P${p.index}`),
    h("span", { class: "art" }, portBadge(p)),
    h("span", { class: "name display" }, p.name),
    h("span", { class: "badge-now" }, app.engine.current?.copy.selectedText || "Now playing"),
    p.notes.length ? h("span", { class: "notes-btn", role: "button", "aria-label": `Notes for ${p.name}` }, h("i", {}, "📝")) : null,
    h("span", { class: "edit", role: "button", "aria-label": `Edit ${p.name}` }, "✎"));
    return tile;
  }));
}

function renderChrome() {
  const s = app.state;
  const active = s.active ? s.ports[s.active - 1] : null;
  $("#nowName").textContent = active ? active.name : "—";
  $("#nowName").style.color = active ? portColor(active) : "";
  $$("#lightModes button").forEach((b) => b.classList.toggle("on", s.lights.enabled && b.dataset.mode === s.lights.mode));
  $("#brightVal").textContent = `${s.lights.brightness}%`;
  $("#attractBtn").classList.toggle("on", s.attract);
  // no lights found yet, or "Lights on" is off in Settings: nothing here for them to do.
  // Lights that are only unplugged keep their controls.
  const devCount = Object.keys(s.lights.devices).length;
  const noLights = !devCount || !s.lights.enabled;
  for (const el of ["#lightModes", "#dock-bright", "#attractBtn", "#pillLights"]) $(el).hidden = noLights;
  $("#gamesBtn").hidden = !s.games.url;
  // the backlight does the dimming if it can; otherwise a dark layer over the Pi's own screen
  $("#night").style.opacity = ON_PI && s.night.active && !s.night.screen_dimmed ? Math.min(.85, 1 - s.night.screen / 100) : 0;
  $("#surpriseBtn").hidden = s.ports.filter((p) => !p.hidden).length < 2;
  $("#scalerBtn").hidden = s.scaler.kind === "none";
  const pill = (id, cls, title) => { const el = $(id); el.className = `pill ${cls}`; el.title = title; };
  pill("#pillSwitch", s.switch.online ? "ok" : "", s.switch.online ? `Switch online (${s.switch.host})` : `Switch offline: ${s.switch.error || "not connected"}`);
  pill("#pillLights", "ok", `${devCount} light strip${devCount === 1 ? "" : "s"}`);
  pill("#pillAlexa", !s.alexa.enabled ? "off" : s.alexa.running ? "ok" : "", s.alexa.running ? `Alexa devices: ${s.alexa.names.join(", ")}` : s.alexa.error || "Alexa off");
}

function render() {
  if (!app.state) return;
  renderGrid();
  renderChrome();
}

// ---------- performance ----------
// A Raspberry Pi (3 especially) can't keep up with blur, moving backgrounds and particles:
// every frame gets repainted and taps feel laggy. "auto" picks lite mode there.
const ua = `${navigator.userAgent} ${navigator.platform}`;
export const LOW_END = (navigator.deviceMemory && navigator.deviceMemory <= 2)
  || (/aarch64|armv7|armv8|arm64/i.test(ua) && !/Android|iPhone|iPad/i.test(ua));
function setPerformance(mode) {
  const lite = mode === "lite" || (mode !== "full" && LOW_END);
  if (document.documentElement.dataset.lite === String(lite)) return;
  document.documentElement.dataset.lite = String(lite);
  pauseParticles(lite);
}

// ---------- theme ----------
export function applyTheme(id) {
  const t = app.engine.apply(id);
  if (!t) return;
  $("#tagline").textContent = t.tagline || "Choose your world.";
  $("#nowLabel").textContent = t.copy.selectedText;
  setParticles(t);
  $('meta[name="theme-color"]').content = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim() || "#0d0820";
  render();
  return t;
}

// ---------- actions ----------
async function select(index) {
  stopRide();
  const tile = $(`.tile[data-port="${index}"]`);
  tile?.classList.add("warping");
  setTimeout(() => tile?.classList.remove("warping"), 650);
  themeSound(app.engine.current, "select");
  const port = app.state.ports[index - 1];
  toast(`${app.engine.current.copy.switchVerb} ${port.name}…`);
  try {
    await api(`/api/select/${index}`, { method: "POST" });
  } catch (e) {
    toast(`Couldn't switch: ${e.message}`, true);
  }
}

// Finished playing: say what will happen first, since a stray tap would turn the TV off mid-game.
async function donePlaying() {
  const d = app.state.done;
  const off = [
    d.tv && app.state.tv.enabled && app.state.tv.paired && "the TV",
    d.lights && app.state.lights.enabled && Object.keys(app.state.lights.devices).length && "the lights",
    d.screen && (ON_PI ? "this screen" : "Pixel Portal's screen"),
  ].filter(Boolean);
  const text = off.length ? `Turns off ${off.join(", ").replace(/, ([^,]*)$/, " and $1")}. Turn off the console yourself.`
    : "Nothing is set to turn off. Choose what in Settings → System.";
  if (!await confirmDialog("Done playing?", text, { yes: "Turn off" })) return;
  try { await api("/api/done", { method: "POST" }); } catch (e) { toast(e.message, true); }
}

async function setLights(values) {
  try { await api("/api/settings/lights", { method: "PUT", body: values }); }
  catch (e) { toast(e.message, true); }
}

function wireDock() {
  $("#grid").addEventListener("click", (e) => {
    const tile = e.target.closest(".tile");
    if (!tile) return;
    const index = Number(tile.dataset.port);
    if (e.target.closest(".notes-btn")) { themeSound(app.engine.current, "tap"); openNotes(index, openEditor); }
    else if (e.target.closest(".edit")) { themeSound(app.engine.current, "tap"); openEditor(index); }
    else select(index);
  });
  // hold a tile for its notes
  let pressTimer = 0;
  $("#grid").addEventListener("pointerdown", (e) => {
    pressTimer = 0;       // the last hold may have ended on the notes sheet, without a click here
    const tile = e.target.closest(".tile");
    if (!tile || e.target.closest(".edit, .notes-btn")) return;
    pressTimer = setTimeout(() => {
      pressTimer = -1;
      openNotes(Number(tile.dataset.port), openEditor);
    }, 800);
  });
  const cancel = () => { if (pressTimer > 0) clearTimeout(pressTimer); };
  ["pointerup", "pointerleave", "pointercancel"].forEach((ev) => $("#grid").addEventListener(ev, cancel));
  $("#grid").addEventListener("click", (e) => { if (pressTimer === -1) { e.stopImmediatePropagation(); pressTimer = 0; } }, true);

  $("#lightModes").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    themeSound(app.engine.current, "tap");
    setLights({ mode: b.dataset.mode, enabled: true });
  });
  const bump = (d) => {
    themeSound(app.engine.current, "tap");
    setLights({ brightness: Math.max(5, Math.min(100, app.state.lights.brightness + d)) });
  };
  $("#dimBtn").addEventListener("click", () => bump(-15));
  $("#brightBtn").addEventListener("click", () => bump(15));
  $("#attractBtn").addEventListener("click", () => api("/api/lights/attract", { method: "POST", body: { on: !app.state.attract } }));
  $("#scalerBtn").addEventListener("click", () => { themeSound(app.engine.current, "tap"); openScalerRemote(); });
  $("#surpriseBtn").addEventListener("click", () => api("/api/surprise", { method: "POST" }).catch((e) => toast(e.message, true)));
  $("#installBtn").hidden = !CAN_INSTALL;
  $("#installBtn").addEventListener("click", openInstall);
  if (location.hash === "#get-app") {      // from the code on the Pi's screen
    history.replaceState(null, "", "/");
    if (!ON_PI) openInstall();
  }
  $("#doneBtn").addEventListener("click", () => { themeSound(app.engine.current, "tap"); donePlaying(); });
  $("#gamesBtn").addEventListener("click", () => { themeSound(app.engine.current, "tap"); openGames(); });
  $("#themeBtn").addEventListener("click", () => { themeSound(app.engine.current, "tap"); openThemes(); });
  $("#settingsBtn").addEventListener("click", () => { themeSound(app.engine.current, "tap"); openSettings(); });
}

// ---------- surprise me ----------
// The server sends the whole ride (which tile, for how long); it switches consoles when the ride is over.
let ride = null;
function stopRide() {
  if (!ride) return;
  clearTimeout(ride.timer);
  ride = null;
  $("#grid").classList.remove("spinning");
  $$("#grid .tile.hop").forEach((t) => t.classList.remove("hop"));
}
function startRide(ports, waits) {
  stopRide();
  wakeScreen();
  const me = ride = { timer: 0 };
  $("#grid").classList.add("spinning");
  const hop = (k) => {
    if (ride !== me) return;
    $$("#grid .tile.hop").forEach((t) => t.classList.remove("hop"));
    $(`.tile[data-port="${ports[k]}"]`)?.classList.add("hop");
    themeSound(app.engine.current, "tap");
    // the last one stays lit until the server says it's switched
    me.timer = setTimeout(() => (k + 1 < ports.length ? hop(k + 1) : stopRide()), k + 1 < ports.length ? waits[k] : 4000);
  };
  hop(0);
}

// The Android app's back button: close what's on top. False = nothing was open.
window.ppBack = () => {
  const qr = $(".qr-big");
  if (qr) { qr.click(); return true; }
  if ($(".kbd")) { dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" })); return true; }
  const close = $$(".sheet > header > .icon-btn").at(-1);
  close?.click();
  return Boolean(close);
};

// ---------- live connection ----------
let ws = null;
let openedAt = 0;           // when this connection opened; 0 = not open
let hiddenAt = 0;
let polling = 0;
let wasRestarting = false;
let safeWarned = false;

function gotState(msg) {
  const themeChanged = !app.state || app.state.ui.theme !== msg.ui.theme;
  app.state = msg;
  setPerformance(msg.ui.performance || "auto");
  configureSound({ ...msg.ui, sounds: msg.ui.sounds && !(msg.night.active && msg.night.quiet) });
  if (themeChanged) applyTheme(msg.ui.theme); else render();
  showScreenOff(!msg.power.screen_on);
  if (msg.safe_mode && !safeWarned) {
    safeWarned = true;
    toast("Safe mode: Pixel Portal failed to start a few times, so the power button and Alexa are off until the next restart.", true);
  }
  document.dispatchEvent(new CustomEvent("pp-state", { detail: msg }));
  if (wasRestarting) { wasRestarting = false; location.reload(); }
}

// Some iPads keep dropping the live connection of a home screen app (WebKit bug, iPadOS 26). While
// there's no steady connection, ask every few seconds instead, so the page never goes stale.
function poll(on) {
  clearInterval(polling);
  polling = 0;
  if (!on) return;
  let busy = false, last = "";
  polling = setInterval(async () => {
    if (busy || document.hidden || wasRestarting) return;
    busy = true;
    try {
      const state = await api("/api/state");
      const text = JSON.stringify(state);
      if (polling && text !== last) { last = text; gotState(state); }
    } catch { /* the hub is away; connect() keeps trying */ }
    busy = false;
  }, 2500);
}

// A phone that was asleep often comes back with a dead connection that still looks open.
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { hiddenAt = Date.now(); return; }
  if (ON_PI || !ws || Date.now() - hiddenAt < 5000) return;
  const old = ws;
  old.onclose = old.onmessage = old.onopen = null;
  old.close();
  connect();
});

let retry = 0;
function connect() {
  clearTimeout(retry);
  openedAt = 0;
  const me = ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  me.onopen = () => {
    openedAt = Date.now();
    setTimeout(() => { if (ws === me && openedAt && me.readyState === 1) poll(false); }, 5000);     // it's steady
  };
  me.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "state") {
      gotState(msg);
    } else if (msg.type === "selected" && msg.client !== CLIENT_ID) {
      // switched from somewhere else (a phone, another screen, Alexa): announce it here too
      const port = app.state.ports[msg.port - 1];
      stopRide();
      const tile = $(`.tile[data-port="${msg.port}"]`);
      tile?.classList.add("warping");
      setTimeout(() => tile?.classList.remove("warping"), 650);
      themeSound(app.engine.current, "select");
      toast(`${{ alexa: "Alexa: ", surprise: "🎰 " }[msg.source] || ""}${app.engine.current.copy.switchVerb} ${port.name}`);
      wakeScreen();
    } else if (msg.type === "surprise") {
      if (msg.error) { stopRide(); toast(`Couldn't switch: ${msg.error}`, true); } else startRide(msg.ride, msg.waits);
    } else if (msg.type === "done") {
      stopRide();
      toast(msg.source === "alexa" ? "Alexa: done playing" : "Done playing. See you next time!");
    } else if (msg.type === "tv") {
      toast(msg.bad ? "The TV didn't follow. See Settings → TV." : msg.message, msg.bad);
    } else if (msg.type === "scaler") {
      toast("The upscaler didn't follow. See Settings → Upscaler.", true);
    } else if (msg.type === "button") {
      showHold(msg);
    } else if (msg.type === "reload") {
      location.reload();
    } else if (msg.type === "restarting") {
      wasRestarting = true;
      showRestarting(msg.reason);
    }
  };
  me.onclose = () => {
    openedAt = 0;
    if (!polling && app.state) poll(true);
    retry = setTimeout(connect, wasRestarting ? 1500 : 2500);
  };
}

function showRestarting(reason) {
  const text = { update: "Installing update…", reboot: "Rebooting the Pi…", shutdown: "Shutting down — safe to unplug in 30 s", restart: "Restarting…" }[reason] || "Restarting…";
  document.body.append(h("div", { class: "restarting" },
    h("div", {}, h("b", { class: "display" }, text), h("span", {}, "This screen will come back on its own."))));
}

// ---------- power button ----------
// Screen off: the server turns the backlight off; this black layer hides the UI anyway (and is
// all you get where there's no backlight control) and eats the first tap, which turns it back on.
let screenOff = null;
// The screensaver and the black "screen off" layer are for the Pi's own screen, not for phones.
export const ON_PI = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
/** Run `wake` once the whole tap is over, so none of it reaches the tiles under the layer. */
function onTap(layer, wake) {
  let done = false;
  const finish = (e) => { e?.stopPropagation(); if (!done) { done = true; wake(); } };
  layer.addEventListener("click", finish);
  for (const ev of ["pointerup", "pointercancel"]) layer.addEventListener(ev, () => setTimeout(finish, 350));   // a swipe gives no click
}
function showScreenOff(off) {
  off &&= ON_PI;
  if (off && !screenOff) {
    screenOff = h("div", { id: "screen-off" });
    const layer = screenOff;
    const listen = () => onTap(layer, () => { api("/api/screen", { method: "POST", body: { on: true } }).catch(listen); });
    listen();
    document.body.append(screenOff);
  } else if (!off && screenOff) {
    screenOff.remove(); screenOff = null;
    wakeScreen();
  }
}

let holdEl = null;
function showHold(msg) {
  holdEl?.remove(); holdEl = null;
  if (msg.error) { toast(msg.error, true); return; }
  if (!msg.holding) return;
  const what = msg.action === "reboot" ? "restart" : "shut down";
  const bar = h("i");
  holdEl = h("div", { class: "restarting" },
    h("div", {}, h("b", { class: "display" }, `Keep holding to ${what}`),
      h("span", {}, "Let go to cancel"), h("div", { class: "hold-meter" }, bar)));
  document.body.append(holdEl);
  bar.style.transition = `width ${msg.seconds}s linear`;
  requestAnimationFrame(() => requestAnimationFrame(() => { bar.style.width = "100%"; }));
}

// ---------- screensaver ----------
let lastTouch = Date.now();
let saver = null;
function wakeScreen() {
  lastTouch = Date.now();
  if (saver) { saver.remove(); saver = null; }
}
function startSaver() {
  if (saver) return;
  const name = app.state.active ? app.state.ports[app.state.active - 1].name : "";
  const logo = h("div", { class: "ss-logo", html: app.logo },
    h("b", { class: "display" }, name || "Pixel Portal"),
    h("small", { class: "display" }, app.engine.current.copy.bootText));
  saver = h("div", { id: "screensaver" }, logo);
  onTap(saver, wakeScreen);
  document.body.append(saver);
  let x = 100, y = 100, dx = 1.3, dy = 1.1;
  const step = () => {
    if (!saver) return;
    const r = logo.getBoundingClientRect();
    x += dx; y += dy;
    if (x < 0 || x + r.width > innerWidth) dx = -dx;
    if (y < 0 || y + r.height > innerHeight) dy = -dy;
    logo.style.transform = `translate(${x}px, ${y}px)`;
    requestAnimationFrame(step);
  };
  step();
}
addEventListener("pointerdown", () => {
  if (Date.now() - lastTouch > 30000) api("/api/activity", { method: "POST" }).catch(() => {});
  lastTouch = Date.now();
}, true);
setInterval(() => {
  const mins = app.state?.ui.screensaver_minutes;
  if (ON_PI && mins && !saver && !document.querySelector(".scrim") && Date.now() - lastTouch > mins * 60000) startSaver();
}, 5000);

// ---------- clock ----------
function tick() {
  $("#clock").textContent = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

// ---------- boot ----------
async function boot() {
  tick();
  setInterval(tick, 10000);
  app.logo = await (await fetch("img/logo.svg")).text();
  $(".logo-slot").outerHTML = app.logo;
  const consoles = await api("/api/consoles");
  consoles.forEach((c) => app.consoles.set(c.id, c));
  app.casings = await api("/api/casings").catch(() => []);
  await app.engine.load();
  wireDock();
  connect();
}

boot().catch((e) => {
  console.error(e);
  toast(`Startup problem: ${e.message}`, true);
  setTimeout(() => location.reload(), 5000);
});
