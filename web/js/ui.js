// Small DOM + API helpers shared by every screen.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") {
      for (const [sk, sv] of Object.entries(v)) {
        if (sk.startsWith("--")) el.style.setProperty(sk, sv); else el.style[sk] = sv;
      }
    }
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(kid));
  return el;
}

// Identifies this screen to the server, so a switch made here isn't announced back to it
// (the Pi's screen still announces a switch made from a phone, and vice versa).
// Not crypto.randomUUID: that needs https, and phones open the hub over plain http.
export const CLIENT_ID = Math.random().toString(36).slice(2) + Date.now().toString(36);

export async function api(path, { method = "GET", body } = {}) {
  const headers = { "X-Client-Id": CLIENT_ID };
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(path, {
    method, headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch { /* empty */ }
  if (!res.ok) throw new Error(data.message || data.detail || `HTTP ${res.status}`);
  return data;
}

let toastTimer = 0;
export function toast(text, bad = false) {
  const el = $("#toast");
  el.textContent = text;
  el.classList.toggle("bad", bad);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

/** Open a modal sheet. Returns {el, body, close}. */
export function sheet({ title, small = false, tabs = null, footer = null, onClose = null }) {
  const body = h("div", { class: "body" });
  const head = h("header", {}, h("h2", { class: "display" }, title));
  if (tabs) head.append(tabs);
  const close = () => { scrim.remove(); onClose?.(); };
  head.append(h("button", { class: "btn icon-btn", "aria-label": "Close", onclick: close }, "✕"));
  const el = h("div", { class: `sheet${small ? " small" : ""}`, role: "dialog" }, head, body);
  if (footer) el.append(h("footer", {}, footer));
  const scrim = h("div", { class: "scrim", onpointerdown: (e) => { if (e.target === scrim) close(); } }, el);
  document.body.append(scrim);
  return { el, body, close };
}

export function confirmDialog(title, text, { yes = "Yes", danger = false } = {}) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (v) => { if (!done) { done = true; s.close(); resolve(v); } };
    const s = sheet({
      title, small: true, onClose: () => finish(false),
      footer: [
        h("button", { class: "btn", onclick: () => finish(false) }, "Cancel"),
        h("button", { class: `btn ${danger ? "danger" : "primary"}`, onclick: () => finish(true) }, yes),
      ],
    });
    s.body.append(h("p", { style: { fontSize: "18px", lineHeight: 1.5 } }, text));
  });
}

export function toggle(on, onchange) {
  const el = h("button", { class: `toggle${on ? " on" : ""}`, role: "switch", "aria-checked": String(!!on) });
  el.addEventListener("click", () => {
    const v = !el.classList.contains("on");
    el.classList.toggle("on", v);
    el.setAttribute("aria-checked", String(v));
    onchange(v);
  });
  return el;
}

/** show: turns the number into text. wrap: going past one end continues at the other. */
export function stepper(value, { min = 0, max = 100, step = 5, suffix = "", show = (v) => `${v}${suffix}`, wrap = false }, onchange) {
  const out = h("output", {}, show(value));
  const set = (d) => {
    const next = value + d;
    value = wrap && next > max ? min : wrap && next < min ? max : Math.max(min, Math.min(max, next));
    out.textContent = show(value);
    onchange(value);
  };
  return h("div", { class: "stepper" },
    h("button", { onclick: () => set(-step), "aria-label": "Less" }, "−"), out,
    h("button", { onclick: () => set(step), "aria-label": "More" }, "+"));
}

export function field(label, ...control) {
  return h("div", { class: "field" }, h("label", {}, label), h("div", { class: "row" }, ...control));
}

export const debounce = (fn, ms = 300) => {
  let t = 0;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
};
