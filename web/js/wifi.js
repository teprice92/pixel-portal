// Settings → Wi-Fi: see the networks nearby and join one. Works on the Pi's own screen only.
import { editText } from "./keyboard.js";
import { api, confirmDialog, field, h, sheet } from "./ui.js";

const strength = (n) => n >= 65 ? "Strong signal" : n >= 40 ? "Good signal" : "Weak signal";

export function wifiPage() {
  const msg = h("div", { class: "msg", role: "status" });
  const list = h("div", { style: { width: "100%" } });
  const now = h("b", {}, "…");
  const again = h("button", { class: "btn", onclick: () => look() }, "🔄 Search again");
  const other = h("button", { class: "btn", onclick: () => joinOther() }, "Other network");
  let busy = false;
  const say = (text, bad = false) => { msg.textContent = text; msg.classList.toggle("bad", bad); };
  const lock = (v) => { busy = v; [again, other, ...list.querySelectorAll("button")].forEach((b) => { b.disabled = v; }); };

  async function work(text, job) {
    if (busy) return null;
    say(text); lock(true);
    try { return await job(); } catch (e) { say(e.message, true); return null; } finally { lock(false); }
  }

  async function look(done = "") {
    const r = await work(done || "Looking for networks…", () => api("/api/wifi"));
    if (!r) { if (!list.children.length) now.textContent = "Unknown"; return; }
    if (!r.on) {
      now.textContent = "Wi-Fi is off";
      list.replaceChildren(h("button", { class: "btn primary", onclick: async () => {
        if (await work("Turning Wi-Fi on…", () => api("/api/wifi/on", { method: "POST" }))) look();
      } }, "Turn on Wi-Fi"));
      say(""); return;
    }
    now.textContent = r.current || "Not connected";
    list.replaceChildren(...r.networks.map((n) => h("button", {
      class: "device-row preset-row", disabled: n.kind === "unsupported" && !n.saved, onclick: () => tap(n),
    }, h("div", { class: "grow" }, h("b", {}, n.ssid), h("small", {}, [
      n.active ? "Connected" : n.saved ? "Saved" : n.kind === "open" ? "No password" : n.kind === "unsupported" ? "Needs a work or school login" : "Needs a password",
      strength(n.signal)].join(" · "))))));
    if (!r.networks.length) list.append(h("p", { class: "hint" }, "No networks found."));
    say(done);
  }

  async function join(body) {
    const r = await work(`Connecting to ${body.ssid}… This can take up to a minute.`, () => api("/api/wifi/join", { method: "POST", body }));
    if (!r) return;
    if (r.ok) return look(r.message);
    say(r.message, true);
    if (r.password && msg.isConnected) askPassword(body, `${r.message} Try again`);
  }

  async function askPassword({ ssid, hidden }, title = `Password for ${ssid}`) {
    const password = await editText({ title, max: 64, caps: "none" });
    if (password) join({ ssid, hidden, password });
  }

  async function joinOther() {
    const ssid = await editText({ title: "Network name", max: 32, caps: "none" });
    if (!ssid) return;
    const password = await editText({ title: `Password for ${ssid} (empty if none)`, max: 64, caps: "none" });
    if (password != null) join({ ssid, hidden: true, password: password || null });
  }

  async function tap(n) {
    if (!n.saved) {
      if (n.kind === "password") return askPassword(n);
      if (await confirmDialog(`Join ${n.ssid}?`, "This network has no password, so others nearby may see what's sent over it.", { yes: "Join" })) join({ ssid: n.ssid });
      return;
    }
    const s = sheet({ title: n.ssid, small: true });
    const go = (label, cls, fn) => h("button", { class: `btn ${cls}`, onclick: () => { s.close(); fn(); } }, label);
    s.body.append(h("div", { class: "row pick-row" },
      n.active ? null : go("Connect", "primary", () => join({ ssid: n.ssid })),
      n.kind === "password" ? go("New password", "", () => askPassword(n)) : null,
      go("Forget", "danger", async () => {
        const text = n.active ? "The Pi goes offline until you join a network again." : "You'll need the password to join it again.";
        if (!await confirmDialog(`Forget ${n.ssid}?`, text, { yes: "Forget", danger: true })) return;
        const r = await work("Forgetting…", () => api("/api/wifi/forget", { method: "POST", body: { ssid: n.ssid } }));
        if (r) look(r.message);
      })));
  }

  look();
  return [
    field("Connected to", now, again, other), msg, list,
    h("p", { class: "hint" }, "Your lights, TV and phone need to be on the same network as the Pi. If a network doesn't work, the Pi goes back to the one it was on."),
  ];
}
