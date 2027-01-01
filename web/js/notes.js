// Notes on a console: how to pair a controller, button combos for a modded console's menus, quirks...
// Hold a tile (or tap its note button) to read them. Each change is saved right away.
import { app } from "./app.js";
import { textField } from "./keyboard.js";
import { api, confirmDialog, field, h, sheet, toast } from "./ui.js";

const TITLE = 60, TEXT = 240, MOST = 20;    // same as config.py

export function openNotes(index, onEditConsole) {
  const s = sheet({
    title: `${app.state.ports[index - 1].name} notes`,
    footer: [
      onEditConsole ? h("button", { class: "btn", onclick: () => { s.close(); onEditConsole(index); } }, "✎ Edit console") : null,
      h("button", { class: "btn primary", onclick: () => add() }, "+ Add note"),
    ].filter(Boolean),
  });
  const notes = () => app.state.ports[index - 1].notes;
  const list = h("div", { class: "notes" });
  const tap = h("p", { class: "hint", style: { marginTop: "14px" } }, "Tap a note to change or remove it.");
  const draw = () => { tap.hidden = !notes().length; list.replaceChildren(...(notes().length ? notes().map((n, i) =>
    h("button", { class: "note", onclick: () => edit(n, i), "aria-label": `Change the note ${n.title || n.text}` },
      n.title ? h("b", {}, n.title) : null, n.text ? h("span", {}, n.text) : null))
    : [h("p", { class: "hint" }, "Nothing here yet. Keep things like how to pair a controller, the buttons that open a mod's menu, or which controller port sticks.")])); };
  draw();
  s.body.append(list, tap);

  async function save(next) {
    try {
      const port = await api(`/api/ports/${index}`, { method: "PUT", body: { notes: next } });
      app.state.ports[index - 1].notes = port.notes;      // the server's update may not be here yet
      draw();
      return true;
    } catch (e) { toast(e.message, true); return false; }
  }

  // i = null: a new note
  function edit(note, i) {
    const n = { ...note };
    const e = sheet({
      title: i == null ? "New note" : "Change note",
      footer: [
        i == null ? null : h("button", { class: "btn danger", style: { marginRight: "auto" }, onclick: remove }, "Remove"),
        h("button", { class: "btn", onclick: () => e.close() }, "Cancel"),
        h("button", { class: "btn primary", onclick: done }, "Save ✓"),
      ].filter(Boolean),
    });
    e.body.append(
      field("Title", textField(n.title, { title: "Title", max: TITLE, caps: "sentences" }, (v) => { n.title = v; })),
      field("Note", textField(n.text, { title: "Note", max: TEXT, caps: "sentences" }, (v) => { n.text = v; })));
    e.body.classList.add("note-form");
    async function done() {
      if (!n.title && !n.text) { toast("Write something first.", true); return; }
      const next = notes().slice();
      if (i == null) next.push(n); else next[i] = n;
      if (await save(next)) e.close();
    }
    async function remove() {
      if (!await confirmDialog("Remove this note?", n.title || n.text, { yes: "Remove", danger: true })) return;
      if (await save(notes().filter((_, k) => k !== i))) e.close();
    }
  }

  async function add() {
    if (notes().length >= MOST) { toast(`That's the most notes one console can have (${MOST}).`, true); return; }
    const console_ = app.state.ports[index - 1].console;
    const tips = (await api("/api/tips").catch(() => []))
      .filter((t) => !t.consoles || t.consoles.includes(console_))
      .filter((t) => !notes().some((n) => n.title === t.title))
      .sort((a, b) => Boolean(b.consoles) - Boolean(a.consoles));    // this console's own ones first
    const p = sheet({ title: "Add a note" });
    p.body.append(
      h("button", { class: "btn primary", onclick: () => { p.close(); edit({ title: "", text: "" }, null); } }, "✎ Write your own"),
      h("p", { class: "hint", style: { margin: "14px 0 8px" } }, "Or tap one to add it. Combos can differ between mods, so try it once and change the note if yours is different."),
      h("div", { class: "notes" }, ...tips.map((t) => h("button", { class: "note", onclick: async () => {
        if (await save([...notes(), { title: t.title, text: t.text }])) { p.close(); toast("Added"); }
      } }, h("b", {}, t.title), h("span", {}, t.text)))));
  }
}
