// Pop-up screens: theme picker, console editor, settings (incl. system/update).
import { LOW_END, ON_PI, app, applyTheme, badgeStyle, portBadge, portColor } from "./app.js";
import { MODERN, PICTURES, badgeEl } from "./badges.js";
import { textField } from "./keyboard.js";
import { APK, CAN_INSTALL, IN_APP, appUpdate, openInstall } from "./install.js";
import { openNotes } from "./notes.js";
import { scalerFields, scalerPage } from "./scaler.js";
import { wifiPage } from "./wifi.js";
import { themeSound } from "./sounds.js";
import { api, confirmDialog, debounce, field, h, sheet, stepper, toast, toggle } from "./ui.js";

const SWATCHES = ["#ff2a2a", "#ff6a00", "#ffc400", "#a6ff00", "#00e676", "#00e5ff", "#1e6bff",
  "#7b2fff", "#ff3df0", "#ff3d7f", "#ffffff", "#ffb36b"];

// A QR code (SVG made on the Pi) that fills the screen when tapped, so a phone can read it from further away.
function bigQr(svg, title) {
  const code = h("span", { class: "qr-code" });
  code.innerHTML = svg;
  const big = h("button", { class: "qr-big", "aria-label": "Close the QR code" }, code,
    h("span", { class: "qr-note" }, h("b", {}, title), "Tap anywhere to close"));
  const close = () => { big.remove(); removeEventListener("keydown", onKey, true); };
  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  big.addEventListener("click", close);
  addEventListener("keydown", onKey, true);
  document.body.append(big);
}

function qrCode(svg, url) {
  const small = h("button", { class: "qr", "aria-label": `QR code for ${url}. Tap to enlarge.` });
  small.innerHTML = svg;
  small.addEventListener("click", () => bigQr(svg, url.replace(/^https?:\/\/|#.*$/g, "").replace(/\/$/, "")));
  return h("div", { class: "qr-box" }, small, h("span", { class: "hint" }, "Tap to enlarge"));
}

// ---------------------------------------------------------------- games list app
// Its lists live in the browser of the phone it's used on, and the kiosk has no way back from another
// site: so phones open it, and the Pi's screen shows a code to scan.
export function openGames() {
  const url = app.state.games.link;     // on the console that's on now
  if (!ON_PI) { window.open(url, "_blank", "noopener"); return; }
  const box = h("div", { class: "phone-link" }, h("span", { class: "hint" }, "Loading…"));
  sheet({ title: "Pick a game", small: true }).body.append(box);
  api("/api/games").then((g) => {
    box.replaceChildren(g.qr ? qrCode(g.qr, g.url) : "", h("div", { class: "phone-text" },
      h("p", {}, "Scan with your phone's camera to open your games list."),
      h("p", { class: "hint" }, g.url.replace(/^https?:\/\/|#.*$/g, ""))));
  }).catch((e) => box.replaceChildren(h("span", { class: "hint" }, e.message)));
}

// ---------------------------------------------------------------- themes
export function openThemes() {
  const original = app.state.ui.theme;
  let chosen = original;
  const s = sheet({
    title: "Pick a theme",
    onClose: () => { if (chosen !== app.state.ui.theme) applyTheme(app.state.ui.theme); },
    footer: [
      h("span", { class: "hint", style: { marginRight: "auto" } }, "Tap to preview. Themes live in the themes/ folder."),
      h("button", { class: "btn", onclick: () => { chosen = original; applyTheme(original); s.close(); } }, "Cancel"),
      h("button", { class: "btn primary", onclick: save }, "Use theme ✓"),
    ],
  });
  async function save() {
    const t = app.engine.get(chosen);
    s.close();
    await api("/api/settings/ui", { method: "PUT", body: { theme: chosen } });
    if (t.lights.ambient) await api("/api/settings/lights", { method: "PUT", body: { ambient: t.lights.ambient } });
    themeSound(t, "boot");
  }
  const grid = h("div", { class: "theme-grid" });
  const draw = () => grid.replaceChildren(...app.engine.list().map((t) => h("button", {
    class: `theme-card${t.id === chosen ? " on" : ""}`, "data-theme": t.id,
    onclick: () => { chosen = t.id; applyTheme(t.id); themeSound(t, "select"); draw(); },
  },
  h("span", { class: "tc-art" }),
  h("span", { class: "tc-body" },
    h("h3", { class: "display" }, t.name),
    h("p", {}, t.tagline || ""),
    h("span", { class: "tc-tiles" }, ...["nes", "snes", "n64", "ps2"].map((c) =>
      h("span", {}, app.consoles.has(c) ? h("span", { class: "art" }, badgeEl(app.engine, app.consoles.get(c), { style: badgeStyle(t.id), themeId: t.id })) : null)))))));
  draw();
  s.body.append(grid);
}

// ---------------------------------------------------------------- editor
export function openEditor(index) {
  const port = structuredClone(app.state.ports[index - 1]);
  delete port.notes;      // saved on their own page
  const s = sheet({
    title: `Input ${index}`,
    footer: [
      h("button", { class: "btn", onclick: () => s.close() }, "Cancel"),
      h("button", { class: "btn primary", onclick: save }, "Save ✓"),
    ],
  });
  async function save() {
    try {
      await api(`/api/ports/${index}`, { method: "PUT", body: port });
      toast(`Saved ${port.name}`);
      s.close();
    } catch (e) { toast(e.message, true); }
  }

  const preview = h("span", { class: "art badge-preview" }, portBadge(port));
  const refresh = () => { preview.replaceChildren(portBadge(port)); drawConsoles(); drawCasings(); drawColors(); };

  // name
  s.body.append(field("Name", textField(port.name, { title: "Console name", max: 24 }, (v) => { port.name = v || `Input ${index}`; }), preview));

  // console badge picker
  const consoles = h("div", { class: "pick-grid" });
  const drawConsoles = () => consoles.replaceChildren(...[...app.consoles.values()].map((c) => h("button", {
    class: `pick${!port.image && port.console === c.id ? " on" : ""}`,
    onclick: () => {
      const oldName = app.consoles.get(port.console)?.name;
      if (!port.name || port.name === oldName || /^Input \d$/.test(port.name)) {
        port.name = c.name;
        s.body.querySelector(".input").textContent = c.name;
      }
      if (port.console !== c.id) port.casing = null;
      port.console = c.id; port.image = null; refresh();
    },
  }, h("span", { class: "art pick-art" }, badgeEl(app.engine, c, { style: badgeStyle() })), c.name, c.year ? h("small", {}, c.year) : null)));
  drawConsoles();

  // custom logo upload (works from a phone or PC browser on the LAN)
  const file = h("input", { type: "file", accept: "image/*", hidden: true });
  file.addEventListener("change", async () => {
    const f = file.files[0];
    if (!f) return;
    const data = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(f); });
    try {
      const out = await api("/api/upload", { method: "POST", body: { data } });
      port.image = out.file; refresh(); toast("Logo uploaded");
    } catch (e) { toast(e.message, true); }
  });
  s.body.append(
    h("div", { class: "field" }, h("label", {}, "Console badge"), h("div", {},
      consoles,
      h("div", { class: "row", style: { marginTop: "12px" } },
        h("button", { class: "btn", onclick: () => file.click() }, "⬆ Upload your own logo"),
        port.image ? h("button", { class: "btn", onclick: () => { port.image = null; refresh(); } }, "Use badge") : null,
        file),
      h("p", { class: "hint" }, "Uploading works best from a phone or computer: open this hub's address in a browser."))));

  // casing: recolored and see-through shells, for the badge styles that show the console itself
  const casings = h("div", { style: { width: "100%" } });
  const drawCasings = () => {
    const style = badgeStyle();
    if (port.image || !PICTURES.includes(style)) {
      casings.replaceChildren(h("p", { class: "hint" }, port.image ? "Not used with your own logo."
        : "To see casings, set Settings → Display → Badge style to Smooth consoles or Console photos."));
      return;
    }
    const c = app.consoles.get(port.console) || app.consoles.get("other");
    casings.replaceChildren(h("div", { class: "pick-grid" }, ...[{ id: null, name: "Original" }, ...app.casings].map((k) => h("button", {
      class: `pick${(port.casing || null) === k.id ? " on" : ""}`,
      onclick: () => { port.casing = k.id; preview.replaceChildren(portBadge(port)); drawCasings(); },
    }, h("span", { class: "art pick-art" }, badgeEl(app.engine, c, { style, casing: k.id })), k.name))));
  };
  drawCasings();
  s.body.append(field("Casing", casings));

  // color
  const colors = h("div", { class: "swatches" });
  const drawColors = () => colors.replaceChildren(
    h("button", { class: `swatch auto${!port.color ? " on" : ""}`, title: "Console default", onclick: () => { port.color = null; drawColors(); } }),
    ...SWATCHES.map((c) => h("button", { class: `swatch${port.color === c ? " on" : ""}`, style: { background: c }, onclick: () => { port.color = c; drawColors(); } })));
  drawColors();
  const devices = Object.entries(app.state.lights.devices);
  s.body.append(field(devices.length ? "Glow & light color" : "Glow color", colors));

  // lights assignment
  const lightBox = h("div", { style: { width: "100%" } });
  if (devices.length) {
    const owner = (target) => app.state.ports.findIndex((p, i) => i !== index - 1 && p.lights.includes(target));
    const toggleTarget = (t) => {
      port.lights = port.lights.includes(t) ? port.lights.filter((x) => x !== t) : [...port.lights, t];
      return port.lights.includes(t);
    };
    for (const [id, d] of devices) {
      const blink = (seg) => api(`/api/lights/identify/${encodeURIComponent(id)}${seg ? `?segment=${seg}` : ""}`, { method: "POST" });
      if (d.segments > 0) {
        // Segmented strip: pick which segments wrap this cube.
        const chips = h("div", { class: "seg-chips" });
        for (let n = 1; n <= d.segments; n++) {
          const t = `${id}#${n}`;
          const other = owner(t);
          const chip = h("button", {
            class: `seg-chip${port.lights.includes(t) ? " on" : ""}${other >= 0 ? " taken" : ""}`,
            title: other >= 0 ? `Used by input ${other + 1}` : `Segment ${n}`,
          }, String(n), other >= 0 ? h("small", {}, `P${other + 1}`) : null);
          chip.addEventListener("click", () => { chip.classList.toggle("on", toggleTarget(t)); blink(n); });
          chips.append(chip);
        }
        lightBox.append(h("div", { class: "device-row", style: { flexWrap: "wrap" } },
          h("div", { class: "grow" }, `${d.name} — segments`, h("small", {}, "Tap the segments around this cube. Each tap blinks that segment on the strip.")),
          chips));
        continue;
      }
      const other = owner(id);
      const btn = h("button", { class: `check${port.lights.includes(id) ? " on" : ""}` }, port.lights.includes(id) ? "✓" : "");
      btn.addEventListener("click", () => { const on = toggleTarget(id); btn.classList.toggle("on", on); btn.textContent = on ? "✓" : ""; });
      lightBox.append(h("div", { class: "device-row" }, btn,
        h("div", { class: "grow" }, d.name, h("small", {}, `${d.sku || ""} · ${d.ip}${other >= 0 ? ` · also on input ${other + 1}` : ""}`)),
        h("button", { class: "btn", onclick: () => blink() }, "💡 Blink")));
    }
  }
  if (devices.length) s.body.append(field("Cube lights", lightBox));
  s.body.append(...scalerFields(port), ...pictureFields(port));
  s.body.append(field("Notes", h("button", { class: "btn", onclick: () => openNotes(index) }, "📝 Open notes"),
    h("span", { class: "hint" }, "Controller pairing, button combos and so on. You can also hold the console's tile.")));
  s.body.append(field("Use this input", toggle(!port.hidden, (v) => { port.hidden = !v; }),
    h("span", { class: "hint" }, "Off: it disappears from the main screen and Alexa. Turn it back on in Settings → Switch.")));
}

// ---------------------------------------------------------------- settings
export function openSettings(start = "switch") {
  const tabs = { switch: "Switch", tv: "TV", scaler: "Upscaler", lights: "Lights", alexa: "Alexa", display: "Display", wifi: "Wi-Fi", system: "System" };
  let current = start;
  const tabBar = h("div", { class: "tabs" });
  const s = sheet({ title: "Settings", tabs: tabBar, onClose: () => document.removeEventListener("pp-state", onState) });
  const draw = () => {
    tabBar.replaceChildren(...Object.entries(tabs).map(([k, v]) =>
      h("button", { class: current === k ? "on" : "", onclick: () => { current = k; draw(); } }, v)));
    s.body.replaceChildren(...PAGES[current]());
  };
  // live-refresh status-type pages when state changes (not mid-typing pages)
  const onState = () => { if (["alexa", "tv", "scaler"].includes(current)) draw(); };
  document.addEventListener("pp-state", onState);
  draw();
}

const put = (section, body) => api(`/api/settings/${section}`, { method: "PUT", body }).catch((e) => toast(e.message, true));

function msgLine() { return h("div", { class: "msg" }); }
function say(el, text, bad = false) { el.textContent = text; el.classList.toggle("bad", bad); }

// The switch can't tell us whether auto detect is on, so show what it was last told.
function autoDetect() {
  const b = (on, text) => h("button", { class: "btn", onclick: async () => {
    try { await api("/api/settings/switch", { method: "PUT", body: { auto_detect: on } }); mark(on); toast(`Auto detect is ${on ? "on" : "off"}`); }
    catch (e) { toast(e.message, true); }
  } }, text);
  const on = b(true, "On"), off = b(false, "Off");
  const mark = (v) => { on.classList.toggle("on", v === true); off.classList.toggle("on", v === false); };
  mark(app.state.switch.auto_detect);
  return h("div", { class: "row pick-row" }, on, off);
}

// One button per input. An input that's off isn't on the main screen or in Alexa, and can't be picked.
function inputsInUse() {
  const row = h("div", { class: "row pick-row" });
  app.state.ports.forEach((p, i) => {
    let on = !p.hidden;
    const b = h("button", { class: "btn", onclick: async () => {
      b.disabled = true;
      try { await api(`/api/ports/${i + 1}`, { method: "PUT", body: { hidden: on } }); on = !on; } catch (e) { toast(e.message, true); }
      b.disabled = false;
      draw();
    } });
    const draw = () => {
      b.classList.toggle("primary", on);
      b.setAttribute("aria-pressed", String(on));
      b.textContent = `${i + 1} ${p.name}: ${on ? "on" : "off"}`;
    };
    draw();
    row.append(b);
  });
  return row;
}

// Reconnect to the switch. If only a power cycle will help, wait here and say when it's back.
async function resetSwitch(btn, msg) {
  const run = msg.run = {};            // a newer press takes over from an older wait
  btn.disabled = true;
  say(msg, "Resetting…");
  let r;
  try { r = await api("/api/switch/reset", { method: "POST" }); } catch (e) { r = { ok: false, message: e.message }; }
  btn.disabled = false;
  say(msg, r.message, !r.ok);
  while (!r.ok) {
    await new Promise((done) => setTimeout(done, 3000));
    if (!msg.isConnected || msg.run !== run) return;   // left the page, or pressed again
    if (!app.state.switch.online) continue;
    r = await api("/api/switch/test", { method: "POST" }).catch(() => ({ ok: false }));
    if (r.ok && msg.run === run) say(msg, r.message);
  }
}

const tvPage = { busy: false, text: "", bad: false, found: null, seen: null };   // the TV page redraws on every update; this survives

const PAGES = {
  switch() {
    const sw = app.state.switch;
    const msg = msgLine();
    const resetMsg = msgLine();
    return [
      field("Inputs in use", inputsInUse(), h("span", { class: "hint" }, "Tap one to turn it off or on. Its name, badge and lights are kept.")),
      field("Switch IP address", textField(sw.host, { title: "Switch IP", mode: "num", max: 15 }, (v) => put("switch", { host: v }))),
      field("TCP port", textField(String(sw.port), { title: "TCP port", mode: "num", max: 5 }, (v) => put("switch", { port: Number(v) || 5000 }))),
      field("Test connection", h("button", {
        class: "btn primary", onclick: async () => {
          say(msg, "Testing…");
          const r = await api("/api/switch/test", { method: "POST" });
          say(msg, r.message, !r.ok);
        },
      }, "🔌 Test"), msg),
      field("Reset connection", h("button", { class: "btn", onclick: (e) => resetSwitch(e.currentTarget, resetMsg) }, "Reset"), resetMsg),
      field("Beep when switching", toggle(sw.buzzer, (v) => put("switch", { buzzer: v }))),
      field("Auto detect", autoDetect(),
        h("span", { class: "hint" }, "On: the switch jumps to a console when it's turned on, and leaves one that's turned off. Off: it stays where you put it. The switch can't report this, so the choice shown is the last one made here.")),
      field("Scan and Close", h("span", { class: "hint" }, "These work only with the buttons on the switch: TESmart has no network command for them. Status light green: Scan is on, and it keeps changing inputs. Red: Scan is off. No picture at all? Press Close once, it turns the HDMI output off and on.")),
      field("Input numbers start at 0", toggle(sw.response_zero_based, (v) => put("switch", { response_zero_based: v })),
        h("span", { class: "hint" }, "Leave on unless the screen shows the wrong input. tools/tesmart_probe.py checks this.")),
      h("p", { class: "hint" }, "TESmart default: 192.168.1.10 port 5000. Switch cabled straight to the Pi? Run deploy/switch-lan.sh once on the Pi (see README → Network)."),
    ];
  },

  tv() {
    const t = app.state.tv;
    const redraw = () => document.dispatchEvent(new CustomEvent("pp-state"));
    const run = async (text, job) => {
      if (tvPage.busy) return;
      Object.assign(tvPage, { busy: true, text, bad: false }); redraw();
      try { await job(); } catch (e) { Object.assign(tvPage, { text: e.message, bad: true }); }
      tvPage.busy = false; redraw();
    };
    const answer = (r) => Object.assign(tvPage, { text: r.message, bad: !r.ok });
    const connect = (host, name = "") => run("Look at the TV: choose Yes (or Accept) with its remote.", async () => {
      const r = await api("/api/tv/pair", { method: "POST", body: { host, name } });
      if (r.ok) tvPage.found = null;
      answer(r);
    });
    const find = () => run("Searching the network…", async () => {
      tvPage.found = (await api("/api/tv/discover", { method: "POST" })).tvs;
      Object.assign(tvPage, tvPage.found.length ? { text: "Tap Connect next to your TV." }
        : { text: "No LG TV found. Turn the TV on and check that it's on the same network, or enter its address below.", bad: true });
    });
    const msg = msgLine();
    // While waiting, say what for; otherwise the newest news wins (a console pick may have failed since).
    if (t.status !== tvPage.seen) { tvPage.seen = t.status; if (!tvPage.busy) tvPage.text = ""; }
    say(msg, tvPage.text || t.status, tvPage.text ? tvPage.bad : t.bad);
    const btn = (label, cls, onclick) => h("button", { class: `btn ${cls}`, disabled: tvPage.busy, onclick }, label);
    return [
      ...(t.paired ? [
        field("Turn on the TV and change its input", toggle(t.enabled, (v) => put("tv", { enabled: v })),
          h("span", { class: "hint" }, "When you pick a console here, on a phone or with Alexa.")),
        field("TV", h("span", {}, `${t.name} · ${t.host}`),
          btn("Forget", "danger", async () => {
            if (await confirmDialog("Forget this TV?", `Pixel Portal will stop controlling ${t.name}.`, { yes: "Forget", danger: true }))
              run("", async () => { await api("/api/tv/forget", { method: "POST" }); });
          })),
        field("Pixel Portal is plugged into", choice(t.inputs.map((i) => [i.id, i.label]), t.input, (v) => put("tv", { input: v })),
          t.input ? "" : h("span", { class: "hint" }, "Choose the TV input your HDMI switch uses.")),
        field("Try it", btn("Test", "primary", () => run("Talking to the TV…", async () => answer(await api("/api/tv/test", { method: "POST" })))), msg),
      ] : []),
      field(t.paired ? "Use another TV" : "Find your TV", btn("🔍 Find TVs", t.paired ? "" : "primary", find), t.paired ? "" : msg),
      ...(tvPage.found || []).map((tv) => h("div", { class: "device-row" },
        h("div", { class: "grow" }, tv.name, h("small", {}, `LG webOS · ${tv.host}`)), btn("Connect", "", () => connect(tv.host, tv.name)))),
      field(t.paired ? "TV address" : "Or enter its address", textField(t.host, { title: "TV address", mode: "num", max: 15 }, (v) => { if (v) connect(v, v === t.host ? t.name : ""); }),
        h("span", { class: "hint" }, "Find it in the TV's network settings. Entering it connects again.")),
      h("p", { class: "hint" }, "For LG webOS TVs. So Pixel Portal can turn the TV on, find “Turn on via Wi-Fi” (or “Mobile TV On”) in the TV's own settings and switch it on. That setting's place depends on the model."),
    ];
  },

  scaler: () => scalerPage(put),
  wifi: () => wifiPage(),

  lights() {
    const L = app.state.lights;
    const msg = msgLine();
    const list = h("div");
    const options = h("div");      // only once there's a light to control
    const howTo = h("p", { class: "hint" },
      "Assign lights to cubes by tapping ✎ on a console tile. ",
      "One strip per cube: leave Segments at 0. One RGBIC strip around the whole stand: set Segments to the number of ",
      "segments the Govee app shows for it, then pick each cube's segments in its editor.");
    const drawList = () => {
      const devs = Object.entries(app.state.lights.devices);
      options.hidden = howTo.hidden = !devs.length;
      list.replaceChildren(...(devs.length ? devs.map(([id, d]) => h("div", { class: "device-row", style: { flexWrap: "wrap" } },
        h("div", { class: "grow" }, d.name, h("small", {}, `${d.sku || "Govee"} · ${d.ip} · ${d.segments ? `${d.segments} segments` : "whole strip"}`)),
        textField(d.name, { title: "Light name", max: 24 }, (v) => api(`/api/lights/devices/${encodeURIComponent(id)}`, { method: "PUT", body: { name: v } })),
        h("span", { class: "hint", style: { margin: 0 } }, "Segments"),
        stepper(d.segments || 0, { min: 0, max: 56, step: 1 }, debounce((v) =>
          api(`/api/lights/devices/${encodeURIComponent(id)}`, { method: "PUT", body: { segments: v } }), 500)),
        h("button", { class: "btn", onclick: () => api(`/api/lights/identify/${encodeURIComponent(id)}`, { method: "POST" }) }, "💡 Blink"),
        h("button", {
          class: "btn danger", onclick: async () => {
            if (await confirmDialog("Forget light?", `Remove ${d.name} from Pixel Portal?`, { yes: "Forget", danger: true })) {
              await api(`/api/lights/devices/${encodeURIComponent(id)}`, { method: "DELETE" });
              setTimeout(drawList, 300);
            }
          },
        }, "Forget"))) : [h("p", { class: "hint" }, "No lights yet. Turn on LAN Control for each strip in the Govee Home app, then tap Find lights.")]));
    };
    drawList();
    const ambient = h("div", { class: "swatches" });
    const drawAmbient = (cur) => ambient.replaceChildren(...["#3a2a80", "#102040", "#401030", "#202020", "#ffffff", ...SWATCHES.slice(0, 8)]
      .map((c) => h("button", { class: `swatch${cur === c ? " on" : ""}`, style: { background: c }, onclick: () => { put("lights", { ambient: c }); drawAmbient(c); } })));
    drawAmbient(L.ambient);
    options.append(
      field("Lights on", toggle(L.enabled, (v) => put("lights", { enabled: v }))),
      field("Selected cube brightness", stepper(L.brightness, { min: 5, max: 100, step: 5, suffix: "%" }, debounce((v) => put("lights", { brightness: v })))),
      field("Other cubes (spotlight)", stepper(L.dim_brightness, { min: 1, max: 100, step: 5, suffix: "%" }, debounce((v) => put("lights", { dim_brightness: v })))),
      field("Other cubes color", ambient),
      field("Attract mode after", stepper(L.attract_minutes, { min: 0, max: 120, step: 5, suffix: " min" }, debounce((v) => put("lights", { attract_minutes: v }))),
        h("span", { class: "hint" }, "0 = never. A rainbow chase runs across the cubes when nobody's playing.")));
    return [
      options,
      field("Govee lights", h("button", {
        class: "btn primary", onclick: async () => {
          say(msg, "Searching the network…");
          try {
            const r = await api("/api/lights/discover", { method: "POST" });
            say(msg, `Found ${r.found} light${r.found === 1 ? "" : "s"}.`, r.found === 0);
            setTimeout(drawList, 300);
          } catch (e) { say(msg, e.message, true); }
        },
      }, "🔍 Find lights"), msg),
      list,
      howTo,
    ];
  },

  alexa() {
    const a = app.state.alexa;
    return [
      field("Alexa control", toggle(a.enabled, (v) => put("alexa", { enabled: v }))),
      field("Status", h("span", {}, !a.enabled ? "Off" : a.running ? `Running on ${a.ip}` : `Not running — ${a.error || "starting…"}`)),
      field("Devices Alexa sees", h("div", {}, ...(a.names.length ? a.names.map((n) => h("div", { style: { padding: "4px 0", fontSize: "18px" } }, `“Alexa, turn on ${n}”`)) : [h("span", { class: "hint" }, "None yet")]))),
      h("p", { class: "hint" },
        "Setup: say “Alexa, discover devices” (or Alexa app → Devices → + → Add Device → Other → Discover). ",
        "Each input shows up as a smart plug named after the console. Rename an input here, then discover again. ",
        "Tip: make an Alexa Routine like “Alexa, let's play Mario” → turn on N64."),
    ];
  },

  display() {
    const ui = app.state.ui;
    return [
      field("Theme", h("button", { class: "btn", onclick: () => openThemes() }, `🎨 ${app.engine.current.name}`)),
      field("Sounds", toggle(ui.sounds, (v) => put("ui", { sounds: v }))),
      field("Sound effects volume", stepper(ui.volume, { min: 0, max: 100, step: 10, suffix: "%" }, debounce((v) => put("ui", { volume: v }))),
        h("span", { class: "hint" }, "Pixel Portal's own beeps. The Pi's overall volume is under System.")),
      field("Screensaver after", stepper(ui.screensaver_minutes, { min: 0, max: 60, step: 1, suffix: " min" }, debounce((v) => put("ui", { screensaver_minutes: v }))),
        h("span", { class: "hint" }, "0 = never. Only on the Pi's own screen, not on phones.")),
      ...nightFields(),
      field("Badge style", badgePicker(ui.badge_style || "theme")),
      field("Grid columns", stepper(ui.columns, { min: 2, max: 4, step: 1 }, debounce((v) => put("ui", { columns: v })))),
      field("Games app", textField(app.state.games.url, { title: "Web address", max: 300, caps: "none" }, (v) => put("games", { url: v })),
        h("span", { class: "hint" }, "Opened by the Games button. Empty = no button.")),
      field("Effects", choice([["auto", "Auto"], ["lite", "Lite"], ["full", "Full"]], ui.performance || "auto",
        (v) => put("ui", { performance: v })),
        h("span", { class: "hint" }, "Lite turns off blur, moving backgrounds and particles so a Raspberry Pi stays snappy. ",
          `Auto uses ${LOW_END ? "Lite on this device" : "Full on this device"}.`)),
    ];
  },

  system() {
    const info = h("div", { class: "hint" }, "Loading version…");
    const msg = msgLine();
    const changes = h("ul", { class: "changes" });
    const updateBtn = h("button", { class: "btn primary", disabled: true }, "⬇ Update now");
    api("/api/system/version").then((v) => {
      info.textContent = v.git ? `Version ${v.commit} · ${v.date} · branch ${v.branch}${v.dirty ? " · local changes" : ""}${v.mock ? " · MOCK MODE" : ""}`
        : "Not a git install — self-update is unavailable.";
    }).catch(() => { info.textContent = "Version unknown"; });

    const check = h("button", {
      class: "btn", onclick: async () => {
        say(msg, "Checking GitHub…"); changes.replaceChildren(); updateBtn.disabled = true;
        try {
          const r = await api("/api/system/check-update", { method: "POST" });
          say(msg, r.message, !r.ok);
          changes.replaceChildren(...(r.changes || []).map((c) => h("li", {}, c)));
          updateBtn.disabled = !r.available;
        } catch (e) { say(msg, e.message, true); }
      },
    }, "🔄 Check for updates");
    updateBtn.addEventListener("click", async () => {
      if (!await confirmDialog("Install update?", "Pixel Portal will download the update and restart. Takes about a minute.", { yes: "Update" })) return;
      say(msg, "Downloading and installing…"); updateBtn.disabled = true;
      try {
        const r = await api("/api/system/update", { method: "POST" });
        say(msg, r.message, !r.ok);
      } catch (e) { say(msg, e.message, true); }
    });

    const action = (label, cls, title, text, path, yes) => h("button", {
      class: `btn ${cls}`, onclick: async () => {
        if (!await confirmDialog(title, text, { yes, danger: cls === "danger" })) return;
        try { const r = await api(path, { method: "POST", body: path.includes("factory") ? { confirm: "RESET" } : undefined }); say(msg, r.message || "Done", r.ok === false); }
        catch (e) { say(msg, e.message, true); }
      },
    }, label);

    return [
      field("Health", h("button", { class: "btn", onclick: openHealth }, "Check health"),
        h("span", { class: "hint" }, "Power, temperature, Wi-Fi and more, for when something feels slow.")),
      field("Pi volume", piVolume()),
      field("Open from your phone", phoneLink()),
      ...appField(),
      field("Version", info),
      field("Updates", h("div", {}, h("div", { class: "row" }, check, updateBtn), msg, changes,
        h("p", { class: "hint" }, `Pulls the latest code from GitHub (${app.state.system.update_remote}/${app.state.system.update_branch}). Needs internet; everything else works offline.`))),
      field("Restart", h("div", { class: "row" },
        action("↻ Restart app", "", "Restart Pixel Portal?", "The app restarts in a few seconds. Settings are kept.", "/api/system/restart", "Restart"),
        h("button", { class: "btn", onclick: () => api("/api/system/reload-screens", { method: "POST" }) }, "⟳ Reload screen"))),
      ...(ON_PI ? [field("Desktop", action("Exit to desktop", "", "Exit to the desktop?",
        "Lights, Alexa and phones keep working. To come back, double-tap the Pixel Portal icon on the desktop, or restart the Pi.",
        "/api/system/desktop", "Exit"))] : []),
      field("Backup", backupRow(msg)),
      ...doneFields(),
      ...powerFields(),
      field("Raspberry Pi", h("div", { class: "row" },
        action("⏻ Reboot Pi", "", "Reboot the Pi?", "The screen goes dark for about a minute while it restarts.", "/api/system/reboot", "Reboot"),
        action("⏼ Shut down", "danger", "Shut down?", "Wait 30 seconds after the screen goes dark before unplugging. To turn it back on, press the power button (or unplug and replug power).", "/api/system/shutdown", "Shut down"))),
      field("Factory reset", action("⚠ Reset all settings", "danger", "Reset everything?",
        "Port names, badges, light assignments and preferences go back to defaults. This can't be undone.", "/api/system/factory-reset", "Reset")),
    ];
  },
};

// ---------------------------------------------------------------- health
function openHealth() {
  const s = sheet({ title: "Health", onClose: () => clearInterval(timer) });
  const box = h("div", {}, h("p", { class: "hint" }, "Checking…"));
  s.body.append(box);
  let busy = false;
  const look = async () => {
    if (busy) return;
    busy = true;
    try {
      const r = await api("/api/health");
      const scroll = s.body.scrollTop;
      box.replaceChildren(
        h("p", { class: `health-sum ${r.good ? "ok" : "warn"}` }, r.summary),
        ...r.items.map((i) => h("div", { class: `health ${i.state}` }, h("i", { "aria-hidden": "true" }),
          h("b", {}, i.label), h("span", {}, i.value, i.advice ? h("small", {}, i.advice) : null))),
        h("p", { class: "hint" }, `${r.up ? `The Pi has been on for ${r.up}, ` : ""}Pixel Portal for ${r.app_up}. This page keeps itself up to date.`));
      s.body.scrollTop = scroll;
    } catch (e) { box.replaceChildren(h("p", { class: "msg bad" }, `Pixel Portal isn't answering: ${e.message}`)); }
    busy = false;
  };
  const timer = setInterval(look, 5000);
  look();
}

// ---------------------------------------------------------------- Pi volume
function piVolume() {
  const box = h("div", { class: "row" }, h("span", { class: "hint" }, "Reading volume…"));
  const draw = (v) => {
    if (!v.ok) { box.replaceChildren(h("span", { class: "hint" }, v.message || "Volume control unavailable.")); return; }
    const send = (body) => api("/api/volume", { method: "PUT", body }).then((r) => { if (!r.ok) toast(r.message, true); })
      .catch((e) => toast(e.message, true));
    box.replaceChildren(
      stepper(v.volume, { min: 0, max: 100, step: 5, suffix: "%" }, debounce((n) => send({ volume: n }), 150)),
      h("button", { class: `btn${v.muted ? " on" : ""}`, onclick: (e) => {
        v.muted = !v.muted; e.currentTarget.classList.toggle("on", v.muted);
        e.currentTarget.textContent = v.muted ? "🔇 Muted" : "🔊 Mute";
        send({ muted: v.muted });
      } }, v.muted ? "🔇 Muted" : "🔊 Mute"),
      h("span", { class: "hint" }, v.backend === "mock" ? "Mock mode: not a real speaker." : "The TV or speaker the Pi plays through."));
  };
  api("/api/volume").then(draw).catch((e) => draw({ ok: false, message: e.message }));
  return box;
}

// ---------------------------------------------------------------- phone link + QR code
function backupRow(msg) {
  const about = "Names, casings, logos, lights and preferences. Not the TV pairing or the upscaler's password.";
  if (ON_PI) return h("span", { class: "hint" }, `Open Pixel Portal on your phone or computer to save or restore a backup, so it isn't only on this Pi. ${about}`);
  const file = h("input", { type: "file", accept: ".json,application/json", hidden: true });
  file.addEventListener("change", async () => {
    const f = file.files[0];
    file.value = "";
    if (!f) return;
    let data;
    try { data = JSON.parse(await f.text()); } catch { say(msg, "That isn't a Pixel Portal backup file.", true); return; }
    const when = data?.saved ? ` from ${String(data.saved).slice(0, 16).replace("T", " ")}` : "";
    if (!await confirmDialog("Restore this backup?", `Your settings are replaced by the backup${when}, and Pixel Portal restarts.`, { yes: "Restore" })) return;
    try { const r = await api("/api/restore", { method: "POST", body: data }); say(msg, r.message); toast(r.message); }
    catch (e) { say(msg, e.message, true); toast(e.message, true); }
  });
  return h("div", {}, h("div", { class: "row" },
    h("a", { class: "btn", href: "/api/backup", download: "" }, "⬇ Save backup"),
    h("button", { class: "btn", onclick: () => file.click() }, "Restore backup"), file),
  h("p", { class: "hint" }, about));
}

// The app: a button on a phone, a code to scan on the Pi, and "update" inside the app itself.
function appField() {
  if (IN_APP) {
    const row = h("div", { class: "row" }, h("span", {}, `Version ${IN_APP}`));
    appUpdate().then((v) => { if (v) row.append(h("a", { class: "btn primary", href: APK }, `Get version ${v}`)); }).catch(() => {});
    return [field("Android app", row)];
  }
  if (CAN_INSTALL) return [field("Keep it as an app", h("button", { class: "btn primary", onclick: openInstall }, "📲 Get the app"))];
  return [field("Phone app", h("button", { class: "btn primary", onclick: async () => {
    try {
      const n = await api("/api/network");
      if (n.app_qr) bigQr(n.app_qr, "Scan to get the app"); else toast(n.url ? `On the phone, open ${n.app_url}` : "Connect the Pi to your network first.", true);
    } catch (e) { toast(e.message, true); }
  } }, "📲 Install on a phone"),
  h("span", { class: "hint" }, "Shows a code to scan with an Android phone on the same Wi-Fi. On an iPhone it shows how to add it to the home screen."))];
}

function phoneLink() {
  const box = h("div", { class: "phone-link" }, h("span", { class: "hint" }, "Finding this hub's address…"));
  api("/api/network").then((n) => {
    if (!n.url) {
      box.replaceChildren(h("span", { class: "hint" }, "Not connected to a network yet. Connect the Pi to Wi-Fi or Ethernet."));
      return;
    }
    const others = [...n.urls.slice(1), n.local_name].filter((u) => u && u !== n.url);
    box.replaceChildren(
      n.qr ? qrCode(n.qr, n.url) : h("span", { class: "hint" }, "QR code needs the segno package: run deploy/install.sh again."),
      h("div", { class: "phone-text" },
        h("div", { class: "phone-url" }, n.url),
        h("p", { class: "hint" }, "Scan the code with your phone's camera, or type the address. Your phone must be on the same Wi-Fi."),
        others.length ? h("p", { class: "hint" }, `Also works: ${others.join("  ·  ")}`) : ""));
  }).catch((e) => box.replaceChildren(h("span", { class: "hint" }, `Couldn't read the address: ${e.message}`)));
  return box;
}

// ---------------------------------------------------------------- power button
function choice(options, current, onpick) {
  const el = h("div", { class: "seg" });
  const draw = (cur) => el.replaceChildren(...options.map(([v, label]) =>
    h("button", { class: cur === v ? "on" : "", onclick: () => { onpick(v); draw(v); } }, label)));
  draw(current);
  return el;
}

// "22:30" <-> steps of 15 minutes, shown the way this device writes the time
function clockStepper(value, onchange) {
  const [hh, mm] = value.split(":").map(Number);
  return stepper(hh * 60 + mm, { min: 0, max: 1425, step: 15, wrap: true,
    show: (v) => new Date(2000, 0, 1, 0, v).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) },
  debounce((v) => onchange(`${String(Math.floor(v / 60)).padStart(2, "0")}:${String(v % 60).padStart(2, "0")}`), 500));
}

function nightFields() {
  const n = app.state.night;
  const more = h("div");
  const times = h("div");
  const draw = (mode) => { more.hidden = mode === "off"; times.hidden = mode !== "auto"; };
  times.append(field("Night starts", clockStepper(n.start, (v) => put("night", { start: v }))),
    field("Night ends", clockStepper(n.end, (v) => put("night", { end: v })),
      h("span", { class: "hint" }, "Goes by the clock at the top of the main screen.")));
  more.append(times,
    field("Screen at night", stepper(n.screen, { min: 5, max: 100, step: 5, suffix: "%" }, debounce((v) => put("night", { screen: v }))),
      h("span", { class: "hint" }, "The Pi's own screen, not phones.")),
    field("Lights at night", stepper(n.lights, { min: 5, max: 100, step: 5, suffix: "%" }, debounce((v) => put("night", { lights: v }))),
      h("span", { class: "hint" }, "Of their usual brightness. The attract rainbow waits until morning.")),
    field("Quiet at night", toggle(n.quiet, (v) => put("night", { quiet: v })),
      h("span", { class: "hint" }, "No menu sounds and no beep from the HDMI switch.")));
  draw(n.mode);
  return [field("Night mode", choice([["off", "Off"], ["auto", "On a schedule"], ["on", "On now"]], n.mode,
    (v) => { draw(v); put("night", { mode: v }); })), more];
}

// The TV's picture mode for one console. `port` is the editor's copy; it's saved with the rest.
function pictureFields(port) {
  const t = app.state.tv;
  if (!t.paired || !t.enabled) return [];
  const label = "TV picture";
  if (!t.pictures) {
    const ask = h("button", { class: "btn", onclick: async () => {
      ask.disabled = true;
      hint.textContent = "Look at the TV: choose Yes (or Accept) with its remote.";
      try {
        const r = await api("/api/tv/pair", { method: "POST", body: { host: t.host, name: t.name } });
        if (r.ok) { row.replaceWith(...pictureFields(port)); return; }
        hint.textContent = r.message;
      } catch (e) { hint.textContent = e.message; }
      ask.disabled = false;
    } }, "Allow on the TV");
    const hint = h("span", { class: "hint" }, "Give each console its own picture mode. The TV has to allow it once: turn it on, then press this.");
    const row = field(label, ask, hint);
    return [row];
  }
  const box = h("div", { class: "row pick-row" });
  const draw = () => box.replaceChildren(...[[null, "No change"], ["game", "Game"], ["normal", "Standard"], ["vivid", "Vivid"], ["cinema", "Cinema"],
    ["filmMaker", "Filmmaker"], ["expert1", "Expert (bright)"], ["expert2", "Expert (dark)"]].map(([v, text]) =>
    h("button", { class: `btn${port.tv_picture === v ? " primary" : ""}`, onclick: () => { port.tv_picture = v; draw(); } }, text)));
  draw();
  return [field(label, box, h("button", { class: "btn", onclick: async () => {
    try { port.tv_picture = (await api("/api/tv/picture")).picture; draw(); } catch (e) { toast(e.message, true); }
  } }, "Use the one on now"),
  h("span", { class: "hint" }, "Game reacts fastest to the controller. “No change” keeps whatever the last console used."))];
}

function doneFields() {
  const d = app.state.done;
  const row = (key, label) => h("span", { class: "row" }, toggle(d[key], (v) => put("done", { [key]: v })), label);
  return [field("Done button turns off", row("tv", "TV"), row("lights", "Lights"), row("screen", "Pi's screen"),
    h("span", { class: "hint" }, "Also “Alexa, turn off Pixel Portal”. The TV stays on if it's showing something else, like Netflix."))];
}

function powerFields() {
  const p = app.state.power;
  const status = app.state.safe_mode ? "Off: Pixel Portal is in safe mode after failed starts."
    : p.button_problem ? `Ignored: ${p.button_problem}.`
    : p.button_found ? `Button found (${p.button_device}).`
    : app.state.mock ? "Mock mode: no button. Use the test buttons below."
      : "No button detected yet. Wire it to GPIO3 (pin 5) and ground, run deploy/install.sh, then reboot.";
  return [
    field("Power button", toggle(p.button, (v) => put("power", { button: v })),
      h("span", { class: "hint" }, status, p.backlight_error ? ` Screen off: ${p.backlight_error}.` : "")),
    field("Short press", choice([["screen", "Screen off / on"], ["done", "Done playing"], ["none", "Nothing"]], p.short_press,
      (v) => put("power", { short_press: v }))),
    field("Press and hold", choice([["shutdown", "Shut down"], ["reboot", "Restart"], ["none", "Nothing"]], p.hold_action,
      (v) => put("power", { hold_action: v })),
      stepper(p.hold_seconds, { min: 2, max: 10, step: 1, suffix: " s" }, debounce((v) => put("power", { hold_seconds: v }))),
      h("span", { class: "hint" }, "After a shutdown, press the button again to turn the Pi back on.")),
    field("Try it", h("div", { class: "row" },
      h("button", { class: "btn", onclick: () => api("/api/screen", { method: "POST", body: { on: false } }) }, "🌙 Screen off"),
      h("span", { class: "hint", style: { margin: 0 } }, "Tap the screen to wake it."))),
  ];
}

// ---------------------------------------------------------------- badge style picker
const BADGE_CHOICES = [
  ["theme", "Theme default"],
  ["modern-card", "Modern card"],
  ["modern-glass", "Modern glass"],
  ["modern-minimal", "Modern minimal"],
  ["classic", "Pixel classic"],
  ["smooth", "Smooth consoles"],
  ["photo", "Console photos"],
];

function badgePicker(current) {
  const wrap = h("div", { class: "badge-choices" });
  const sample = ["n64", "ps2", "xbox360"].map((id) => app.consoles.get(id)).filter(Boolean);
  const draw = () => wrap.replaceChildren(...BADGE_CHOICES.map(([value, label]) => {
    const style = value === "theme" ? app.engine.current.badges : value;
    return h("button", {
      class: `badge-choice${current === value ? " on" : ""}`,
      onclick: async () => {
        current = value; draw();
        await api("/api/settings/ui", { method: "PUT", body: { badge_style: value } }).catch((e) => toast(e.message, true));
      },
    },
    h("span", { class: "bc-row" }, ...sample.map((c) => h("span", { class: "art" }, badgeEl(app.engine, c, { style })))),
    h("span", {}, value === "theme" ? `${label} (${MODERN.includes(style) ? style.replace("modern-", "modern ") : style})` : label));
  }));
  draw();
  return wrap;
}
