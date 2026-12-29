// Keeping Pixel Portal on a phone: the Android app (web/app, built from android/), or an iPhone's home screen.
import { api, h, sheet } from "./ui.js";

const UA = navigator.userAgent;
export const APK = "/app/pixel-portal.apk";
export const IN_APP = /PixelPortalApp\/([\d.]+)/.exec(UA)?.[1] || null;      // the Android app's version
const ANDROID = /Android/.test(UA) && !IN_APP;
const APPLE = /iPhone|iPad|iPod/.test(UA) || (/Mac/.test(UA) && navigator.maxTouchPoints > 1);
const ON_HOME_SCREEN = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
/** This is a phone's browser that could keep Pixel Portal as an app. */
export const CAN_INSTALL = (ANDROID || APPLE) && !ON_HOME_SCREEN;

const newer = (a, b) => {
  const [x, y] = [a, b].map((v) => v.split(".").map(Number));
  return x[0] !== y[0] ? x[0] > y[0] : (x[1] || 0) > (y[1] || 0);
};
/** The version to update to, if this is the Android app and it's old. */
export const appUpdate = async () => {
  if (!IN_APP) return null;
  const { version } = await api("/app/version.json");
  return newer(version, IN_APP) ? version : null;
};

export function openInstall() {
  const s = sheet({ title: APPLE ? "Add to home screen" : "Get the app", small: true });
  const steps = (...list) => h("ol", { class: "steps" }, ...list.map((t) => h("li", {}, t)));
  if (APPLE) {
    const tip = h("p", { class: "hint" });
    s.body.append(steps("Open this page in Safari.", "Tap Share (it may be behind the ••• button).", "Tap Add to Home Screen, then Add."), tip);
    if (/^[\d.]+$/.test(location.hostname)) {
      api("/api/network").then(({ local_name: name }) => {
        if (name) tip.append("Do it from ", h("a", { href: name }, name.replace(/^http:\/\/|\/$/g, "")), " if that opens: the icon then keeps working when the Pi's number address changes.");
      }).catch(() => {});
    }
    return;
  }
  s.body.append(
    h("a", { class: "btn primary install-btn", href: APK, download: "pixel-portal.apk" }, "⬇ Install for Android"),
    steps("Tap the button. If the browser warns about the file, choose to keep or download it anyway.", "Open the download.",
      "Android asks once to allow installs from your browser: allow it, go back, and tap Install."),
    h("p", { class: "hint" }, "It comes straight from the Pi, not the Play Store, which is why Android asks. The app finds the Pi on your Wi-Fi by itself."));
}
