// Swipe-to-scroll when the touch screen acts as a mouse.
// Raspberry Pi OS can run a touch screen in "mouse emulation" mode: the browser then gets mouse
// events, and dragging a mouse doesn't scroll. Real touch events (phones, multitouch mode) are left
// to the browser, which scrolls by itself.

const THRESHOLD = 10;      // px of movement before a press counts as a swipe
const FRICTION = 0.95;     // glide speed kept per 16 ms

let drag = null;
let glide = 0;

/** Nearest ancestor that can scroll along the given axis ("x" or "y"). */
function scroller(el, axis) {
  for (; el && el !== document.documentElement; el = el.parentElement) {
    const room = axis === "y" ? el.scrollHeight - el.clientHeight : el.scrollWidth - el.clientWidth;
    if (room > 1 && /auto|scroll/.test(getComputedStyle(el)[axis === "y" ? "overflowY" : "overflowX"])) return el;
  }
  return null;
}

const scrollBy = (el, axis, d) => { el[axis === "y" ? "scrollTop" : "scrollLeft"] += d; };

function startGlide({ el, axis, speed }) {
  let last = performance.now();
  const step = (now) => {
    const dt = Math.min(now - last, 50);
    last = now;
    scrollBy(el, axis, speed * dt);
    speed *= FRICTION ** (dt / 16);
    glide = Math.abs(speed) > 0.05 && el.isConnected ? requestAnimationFrame(step) : 0;
  };
  glide = requestAnimationFrame(step);
}

// The click that ends a swipe must not press the button under the finger.
function swallowClick() {
  const stop = (e) => { e.stopImmediatePropagation(); e.preventDefault(); };
  addEventListener("click", stop, { capture: true, once: true });
  setTimeout(() => removeEventListener("click", stop, { capture: true }), 50);
}

export function enableDragScroll() {
  addEventListener("pointerdown", (e) => {
    cancelAnimationFrame(glide);
    drag = null;
    if (e.pointerType !== "mouse" || e.button !== 0 || e.defaultPrevented) return;
    if (e.target.closest("input, select, textarea")) return;
    drag = { target: e.target, x: e.clientX, y: e.clientY, el: null, axis: "", speed: 0, at: 0 };
  });
  addEventListener("pointermove", (e) => {
    if (!drag || e.pointerType !== "mouse") return;
    if (!(e.buttons & 1)) { drag = null; return; }
    if (!drag.el) {
      const dx = Math.abs(e.clientX - drag.x), dy = Math.abs(e.clientY - drag.y);
      if (Math.max(dx, dy) < THRESHOLD) return;
      drag.axis = dy >= dx ? "y" : "x";
      drag.el = scroller(drag.target, drag.axis);
      if (!drag.el) { drag = null; return; }
      drag.at = e.timeStamp;
    }
    const pos = drag.axis === "y" ? "clientY" : "clientX";
    const key = drag.axis;
    const d = drag[key] - e[pos];
    drag[key] = e[pos];
    scrollBy(drag.el, drag.axis, d);
    const dt = e.timeStamp - drag.at;
    if (dt > 0) { drag.speed = drag.speed * 0.4 + (d / dt) * 0.6; drag.at = e.timeStamp; }
  });
  addEventListener("pointerup", (e) => {
    const d = drag;
    drag = null;
    if (!d?.el) return;
    swallowClick();
    if (e.timeStamp - d.at < 80) startGlide(d);   // finger was still moving when it lifted
  }, true);
  addEventListener("pointercancel", () => { drag = null; }, true);
  addEventListener("dragstart", (e) => e.preventDefault());   // no "ghost" copy of images and links
}
