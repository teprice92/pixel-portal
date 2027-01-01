// Typing. Every text field is a button that opens this. The Pi has no keyboard, so it gets one on
// the screen, laid out like Gboard (English). Phones use their own keyboard.
import { ON_PI } from "./app.js";
import { h } from "./ui.js";

// One row per string, keys separated by spaces; names in capitals are the keys in SPECIAL.
// Every row adds up to 20 half-keys, so the letters sit where they do on Gboard.
const PAGES = {
  abc: ["q w e r t y u i o p", "GAP a s d f g h j k l GAP", "SHIFT z x c v b n m DEL", "SYM , SPACE . DONE"],
  sym: ["1 2 3 4 5 6 7 8 9 0", "@ # $ _ & - + ( ) /", "MORE * \" ' : ; ! ? DEL", "ABC , SPACE . DONE"],
  more: ["~ ` | • √ π ÷ × ¶ ∆", "£ ¢ € ¥ ^ ° = { } \\", "SYM % © ® ™ ✓ [ ] DEL", "ABC < SPACE > DONE"],
};
const PAD = ["1", "2", "3", "DEL", "4", "5", "6", "7", "8", "9", ":", "0", ".", "DONE"];
const HOLD = Object.fromEntries([..."qwertyuiop"].map((c, i) => [c, "1234567890"[i]]));   // as on Gboard: hold for the number
const SPECIAL = {
  SHIFT: ["⇧", 3, "Shift"], DEL: ["⌫", 3, "Delete"], SYM: ["?123", 3, "Numbers and symbols"],
  MORE: ["=\\<", 3, "More symbols"], ABC: ["ABC", 3, "Letters"], SPACE: ["", 10, "Space"], DONE: ["Done", 3, "Done"],
};
const onPhone = () => !ON_PI && (/Android|iPhone|iPad|iPod/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1));

/** Opens the keyboard; resolves with the text, or null if cancelled.
 *  caps: which letters start as capitals by themselves: "words" (names), "sentences" or "none". */
export function editText(opts = {}) {
  const o = { value: "", title: "Type", max: 24, mode: "abc", caps: "words", ...opts };
  return onPhone() ? phoneKeyboard(o) : screenKeyboard(o);
}

function phoneKeyboard({ value, title, max, mode, caps }) {
  return new Promise((resolve) => {
    const long = max > 100;
    const box = h(long ? "textarea" : "input", { class: "input focus", maxlength: max, enterkeyhint: "done", autocomplete: "off",
      autocapitalize: caps, autocorrect: caps === "none" ? "off" : "on", spellcheck: String(caps !== "none"), "aria-label": title,
      ...(long ? { rows: 4 } : { type: "text", inputmode: mode === "num" ? "decimal" : "text" }) });
    box.value = String(value ?? "");
    const finish = (v) => { box.blur(); pane.remove(); scrim.remove(); removeEventListener("keydown", onKey); resolve(v); };
    const done = () => finish(box.value.replace(/\s*\n\s*/g, " ").trim());
    const onKey = (e) => {
      if (e.isComposing) return;
      if (e.key === "Enter") done(); else if (e.key === "Escape") finish(null); else return;
      e.preventDefault();
    };
    // at the top, where the phone's keyboard can't cover it
    const pane = h("div", { class: "kbd phone" }, h("b", { class: "display" }, title), box,
      h("div", { class: "row" }, h("button", { class: "btn", onclick: () => finish(null) }, "Cancel"), h("button", { class: "btn primary", onclick: done }, "Done ✓")));
    const scrim = h("div", { class: "scrim", style: { zIndex: 79, background: "rgba(0,0,0,.35)" } });
    document.body.append(scrim, pane);
    addEventListener("keydown", onKey);
    box.focus();
    box.setSelectionRange(box.value.length, box.value.length);
  });
}

function screenKeyboard({ value, title, max, mode, caps }) {
  return new Promise((resolve) => {
    let text = String(value ?? "");
    let page = "abc", shift = "", tapped = 0, timer = 0;      // shift: "" off, "one" next letter only, "lock"
    const shown = h("div", { class: "input focus" });
    const keys = h("div", { class: mode === "num" ? "keys pad" : "keys" });

    const autoShift = () => {
      if (shift === "lock") return;
      const start = caps === "words" ? /(^|\s)$/ : caps === "sentences" ? /(^|[.!?]\s+)$/ : null;
      shift = start?.test(text) ? "one" : "";
    };
    const key = (name) => {
      if (name === "GAP") return h("i", { style: { gridColumn: "span 1" } });
      const [label, span, say] = SPECIAL[name] ?? [shift && page === "abc" ? name.toUpperCase() : name, 2];
      const on = name === "DONE" || (name === "SHIFT" && shift);
      const b = h("button", { class: `${SPECIAL[name] && name !== "SPACE" ? "fn" : ""}${on ? " go" : ""}`, "data-key": name,
        style: mode === "num" ? {} : { gridColumn: `span ${span}` } },
      h("span", {}, name === "SHIFT" && shift === "lock" ? "⇪" : label, page === "abc" && HOLD[name] && mode !== "num" ? h("small", {}, HOLD[name]) : null));
      if (say) b.setAttribute("aria-label", say);
      // on the whole tap, or its end would land on whatever is under the keyboard
      if (name === "DONE") b.addEventListener("click", () => finish(text.trim()));
      return b;
    };
    const draw = () => keys.replaceChildren(...(mode === "num" ? PAD : PAGES[page].flatMap((r) => r.split(" "))).map(key));
    const render = () => { shown.textContent = text; shown.append(h("span", { class: "caret" })); shown.scrollTop = shown.scrollHeight; };
    const set = (t) => { const was = shift; text = t; render(); autoShift(); if (shift !== was) draw(); };
    const type = (ch) => { if (text.length < max) { set(text + ch); return true; } };
    const release = () => clearTimeout(timer);

    keys.addEventListener("pointerdown", (e) => {
      const name = e.target.closest("button")?.dataset.key;
      e.preventDefault();
      release();
      if (!name || name === "DONE") return;
      if (name !== "SHIFT") tapped = 0;       // caps lock takes two taps in a row
      if (name === "DEL") {
        const erase = (wait) => { set(text.slice(0, -1)); timer = setTimeout(erase, wait, 60); };
        erase(450);
      } else if (name === "SHIFT") {
        const now = Date.now();
        shift = shift === "lock" ? "" : now - tapped < 350 ? "lock" : shift ? "" : "one";
        tapped = shift === "lock" ? 0 : now;
        draw();
      } else if (name === "SPACE") type(" ");
      else if (name === "SYM" || name === "MORE" || name === "ABC") { page = name.toLowerCase(); draw(); }
      else if (type(shift && page === "abc" ? name.toUpperCase() : name) && page === "abc" && HOLD[name] && mode !== "num") {
        timer = setTimeout(() => set(text.slice(0, -1) + HOLD[name]), 450);
      }
    });
    addEventListener("pointerup", release);
    addEventListener("pointercancel", release);

    const finish = (v) => {
      release();
      removeEventListener("pointerup", release);
      removeEventListener("pointercancel", release);
      removeEventListener("keydown", onKey);
      kbd.remove(); scrim.remove();
      resolve(v);
    };
    const onKey = (e) => {  // a USB or computer keyboard works too
      if (e.key === "Enter") finish(text.trim());
      else if (e.key === "Escape") finish(null);
      else if (e.key === "Backspace") set(text.slice(0, -1));
      else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) type(e.key);
      else return;
      e.preventDefault();
    };
    const kbd = h("div", { class: "kbd" },
      h("div", { class: "preview" }, h("b", { class: "display" }, title), shown, h("button", { class: "btn", onclick: () => finish(null) }, "Cancel")),
      keys);
    const scrim = h("div", { class: "scrim", style: { zIndex: 79, background: "rgba(0,0,0,.35)" } });
    document.body.append(scrim, kbd);
    addEventListener("keydown", onKey);
    autoShift();
    draw();
    render();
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
