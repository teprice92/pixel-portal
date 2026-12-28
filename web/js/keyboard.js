// On-screen keyboard. The Pi kiosk has no physical keyboard, so every text
// field is a button that opens this. Phones on the LAN get the same keyboard
// (simple and consistent), with a "use device keyboard" escape hatch.
import { h } from "./ui.js";

const LAYOUTS = {
  sym: ["1234567890", "@#$%&*-+=_", "!?\"':;,./\\", "()[]{}<>^~|`"],
  abc: ["1234567890", "QWERTYUIOP", "ASDFGHJKL'", "ZXCVBNM-.!"],
  num: ["123", "456", "789", ".0:"],
};

/** Opens the keyboard; resolves with the text, or null if cancelled.
 *  lower: start in small letters. */
export function editText({ value = "", title = "Type", max = 24, mode = "abc", lower: startLower = false } = {}) {
  return new Promise((resolve) => {
    let text = String(value ?? "");
    let shift = false;
    let lower = startLower;
    let symbols = false;
    const preview = h("div", { class: "input focus" });
    const render = () => {
      preview.textContent = text;
      preview.append(h("span", { class: "caret" }));
    };
    const finish = (v) => { kbd.remove(); scrim.remove(); resolve(v); };
    const type = (ch) => {
      if (text.length >= max) return;
      text += lower && !shift ? ch.toLowerCase() : ch;
      if (shift) { shift = false; draw(); }
      render();
    };

    const rows = h("div", { style: { display: "grid", gap: "8px" } });
    const draw = () => {
      rows.replaceChildren(...LAYOUTS[symbols ? "sym" : mode].map((r) => h("div", { class: "krow" },
        [...r].map((ch) => h("button", { onpointerdown: (e) => { e.preventDefault(); type(ch); } },
          lower && !shift ? ch.toLowerCase() : ch)))));
      const bottom = h("div", { class: "krow" });
      if (mode === "abc") {
        bottom.append(h("button", { class: "wide", onpointerdown: (e) => { e.preventDefault(); symbols = !symbols; draw(); } }, symbols ? "ABC" : "#+="));
        if (!symbols) bottom.append(
          h("button", { class: `wide${lower ? "" : " go"}`, onpointerdown: (e) => { e.preventDefault(); lower = !lower; draw(); } }, lower ? "abc" : "ABC"),
          h("button", { class: "wide", onpointerdown: (e) => { e.preventDefault(); shift = !shift; draw(); } }, shift ? "⇧ on" : "⇧"),
        );
        bottom.append(h("button", { class: "xwide", onpointerdown: (e) => { e.preventDefault(); type(" "); } }, "space"));
      }
      bottom.append(
        h("button", { class: "wide", onpointerdown: (e) => { e.preventDefault(); text = text.slice(0, -1); render(); } }, "⌫"),
        h("button", { class: "wide", onpointerdown: (e) => { e.preventDefault(); text = ""; render(); } }, "Clear"),
      );
      rows.append(bottom);
    };

    const deviceInput = () => {
      const v = prompt(title, text);
      if (v != null) { text = v.slice(0, max); render(); }
    };
    const kbd = h("div", { class: "kbd" },
      h("div", { class: "preview" },
        h("b", { class: "display", style: { fontSize: "14px", color: "var(--muted)" } }, title),
        preview,
        matchMedia("(pointer: fine), (max-width: 760px)").matches
          ? h("button", { class: "btn", onclick: deviceInput }, "⌨") : null,
        h("button", { class: "btn", onclick: () => finish(null) }, "Cancel"),
        h("button", { class: "btn primary", onclick: () => finish(text.trim()) }, "Done ✓")),
      rows);
    const scrim = h("div", { class: "scrim", style: { zIndex: 79, background: "rgba(0,0,0,.35)" } });
    document.body.append(scrim, kbd);
    draw();
    render();
    const onKey = (e) => {  // physical keyboards still work (e.g. phone or USB)
      if (!document.body.contains(kbd)) return removeEventListener("keydown", onKey);
      if (e.key === "Enter") finish(text.trim());
      else if (e.key === "Escape") finish(null);
      else if (e.key === "Backspace") { text = text.slice(0, -1); render(); }
      else if (e.key.length === 1 && text.length < max) { text += e.key; render(); }
      else return;
      e.preventDefault();
    };
    addEventListener("keydown", onKey);
  });
}

/** A text "input" that opens the keyboard on tap. */
export function textField(value, opts, onchange) {
  const el = h("button", { class: "input" }, value || "");
  el.addEventListener("click", async () => {
    el.classList.add("focus");
    const v = await editText({ ...opts, value: el.textContent });
    el.classList.remove("focus");
    if (v != null && v !== el.textContent) { el.textContent = v; onchange(v); }
  });
  return el;
}
