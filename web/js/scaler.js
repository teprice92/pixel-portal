// The external upscaler: its on-screen remote, settings page, and the preset picker in the console editor.
import { app } from "./app.js";
import { textField } from "./keyboard.js";
import { api, field, h, sheet, toast, toggle } from "./ui.js";

const presetName = (p) => p === "-" ? "Automatic" : p ? p.split("/").pop().replace(/\.ini$/i, "") : "No change";

// ---------------------------------------------------------------- remote control
export function openScalerRemote() {
  const morph = app.state.scaler.kind === "morph";
  let queue = Promise.resolve(), waiting = 0;
  const press = (button, held = false) => {
    if (waiting > (held ? 0 : 3)) return;        // don't pile up presses if it's slow to answer
    waiting++;
    queue = queue.then(() => api("/api/scaler/button", { method: "POST", body: { button, held } }))
      .catch((e) => toast(e.message, true)).finally(() => { waiting--; });
  };
  const key = (button, label, cls = "") => {
    let timer = 0;
    const stop = () => { clearTimeout(timer); clearInterval(timer); };
    return h("button", {
      class: `btn rk-${button} ${cls}`,
      onpointerdown: (e) => {
        if (e.button) return;
        press(button);
        if (/up|down|left|right/.test(button)) timer = setTimeout(() => { timer = setInterval(() => press(button, true), 150); }, 450);
      },
      onpointerup: stop, onpointerleave: stop, onpointercancel: stop,
      onclick: (e) => { if (!e.detail) press(button); },   // a keyboard's Enter: no pointer press came first
    }, label);
  };
  const s = sheet({ title: morph ? "Morph remote" : "RetroTINK remote", small: true });
  s.body.append(
    h("div", { class: "remote" },
      key("up", "Up"), key("left", "Left"), key("ok", morph ? "Menu / OK" : "OK", "primary"), key("right", "Right"), key("down", "Down"),
      morph ? null : key("menu", "Menu"), key("back", "Back")),
    h("p", { class: "hint", style: { textAlign: "center" } }, "The menu shows on the TV."));
}

// ---------------------------------------------------------------- console editor
/** Fields for one console. `port` is the editor's copy; it's saved with the rest. */
export function scalerFields(port) {
  const { kind } = app.state.scaler;
  if (kind === "none") return [];
  const out = [field("Plugged into", pick([[false, "HDMI switch"], [true, "Upscaler"]], port.direct, (v) => { port.direct = v; }),
    h("span", { class: "hint" }, "Choose Upscaler for a console with its own cable to it. Its preset must select that input."))];
  const set = (v) => { port.scaler = { ...port.scaler, [kind]: v }; };
  if (kind === "retrotink") {
    out.push(field("RetroTINK profile", pick([[null, "No change"], ...Array.from({ length: 12 }, (_, i) => [i + 1, String(i + 1)])],
      port.scaler.retrotink, set), h("span", { class: "hint" }, "The numbered profile buttons on its remote.")));
    return out;
  }
  const name = h("b", {}, presetName(port.scaler.morph));
  const choose = (v) => { set(v); name.textContent = presetName(v); };
  out.push(field("Morph preset", name,
    h("button", { class: "btn", onclick: () => browse(choose) }, "Choose"),
    h("button", {
      class: "btn", onclick: async () => {
        try {
          const { loaded } = await api("/api/scaler/presets");
          if (loaded) choose(loaded); else toast("The Morph has no preset loaded.", true);
        } catch (e) { toast(e.message, true); }
      },
    }, "Use the one on now")));
  return out;
}

function pick(options, current, onpick) {
  const el = h("div", { class: "row pick-row" });
  const draw = (cur) => el.replaceChildren(...options.map(([v, label]) =>
    h("button", { class: `btn${cur === v ? " primary" : ""}`, onclick: () => { onpick(v); draw(v); } }, label)));
  draw(current);
  return el;
}

function browse(choose) {
  const s = sheet({ title: "Morph presets" });
  const take = (v) => { choose(v); s.close(); };
  const open = async (folder) => {
    s.body.replaceChildren(h("p", { class: "hint" }, "Reading the Morph's SD card…"));
    let r;
    try { r = await api(`/api/scaler/presets?folder=${encodeURIComponent(folder)}`); }
    catch (e) { s.body.replaceChildren(h("p", { class: "msg bad" }, e.message), h("button", { class: "btn", onclick: () => open(folder) }, "Try again")); return; }
    const up = folder === "/sdcard/presets" ? null : folder.slice(0, folder.lastIndexOf("/"));
    const row = (label, small, fn) => h("button", { class: "device-row preset-row", onclick: fn }, h("div", { class: "grow" }, label, h("small", {}, small)));
    s.body.replaceChildren(...[
      up ? row("Back", "Up one folder", () => open(up)) : null,
      up ? null : row("No change", "Leave the picture as it is", () => take(null)),
      up ? null : row("Automatic", "The Morph picks one itself (needs Preset auto-load on the Morph)", () => take("-")),
      ...r.folders.map((n) => row(n, "Folder", () => open(`${folder}/${n}`))),
      ...r.files.map((n) => row(presetName(n), `${folder}/${n}` === r.loaded ? "Loaded now" : "Preset", () => take(`${folder}/${n}`))),
      r.files.length || r.folders.length ? null : h("p", { class: "hint" }, "No presets here."),
    ].filter(Boolean));
    s.body.scrollTop = 0;
  };
  open("/sdcard/presets");
}

// ---------------------------------------------------------------- settings
const page = { busy: false, text: "", bad: false, seen: null };   // the page redraws on every update; this survives

export function scalerPage(put) {
  const c = app.state.scaler;
  const redraw = () => document.dispatchEvent(new CustomEvent("pp-state"));
  const run = async (text, path) => {
    if (page.busy) return;
    Object.assign(page, { busy: true, text, bad: false }); redraw();
    try {
      const r = await api(path, { method: "POST" });
      Object.assign(page, { text: r.message, bad: !r.ok });
    } catch (e) { Object.assign(page, { text: e.message, bad: true }); }
    page.busy = false; redraw();
  };
  if (c.status !== page.seen) { page.seen = c.status; if (!page.busy) page.text = ""; }
  const msg = h("div", { class: `msg${(page.text ? page.bad : c.bad) ? " bad" : ""}` }, page.text || c.status);
  const btn = (label, cls, fn) => h("button", { class: `btn ${cls}`, disabled: page.busy, onclick: fn }, label);
  const test = field("Try it", btn("Test", "primary", () => run("Asking the upscaler…", "/api/scaler/test")), btn("Remote", "", openScalerRemote), msg);
  const out = [field("Upscaler", pick([["none", "None"], ["morph", "Morph 4K"], ["retrotink", "RetroTINK 4K"]], c.kind,
    (v) => { page.text = ""; put("scaler", { kind: v }); }))];
  if (c.kind === "morph") {
    out.push(
      field("Morph address", textField(c.host, { title: "Morph address", max: 40, caps: "none" }, (v) => put("scaler", { host: v || "morph4k.local" })),
        h("span", { class: "hint" }, "Usually morph4k.local. If that fails, use the address on its System → WiFi page.")),
      field("User name", textField(c.user, { title: "Morph user name", max: 64, caps: "none" }, (v) => put("scaler", { user: v }))),
      field("Password", textField("", { title: "Morph password", max: 64, caps: "none" }, (v) => put("scaler", { password: v })),
        h("span", { class: "hint" }, `${c.has_password ? "Saved. " : ""}The login of the Morph's own web page.`)), test);
  } else if (c.kind === "retrotink") {
    out.push(
      field("USB cable", btn("🔍 Find", c.serial ? "" : "primary", () => run("Looking at the Pi's USB ports…", "/api/scaler/find")),
        h("span", { class: "hint" }, c.serial ? `Using ${c.serial.split("/").pop()}` : "Connect the RetroTINK's USB-C port to the Pi, then press Find.")),
      field("Firmware older than 1.75", toggle(c.older, (v) => put("scaler", { older: v }))), test,
      h("p", { class: "hint" }, "The RetroTINK also gets its power through that port, and the Pi can't supply enough. Use a cable or powered hub that takes power from the RetroTINK's own supply and data from the Pi."));
  }
  if (c.kind !== "none") {
    out.push(field("Load each console's preset", toggle(c.enabled, (v) => put("scaler", { enabled: v })),
      h("span", { class: "hint" }, "Tap ✎ on a console to choose its preset.")));
  }
  return out;
}
