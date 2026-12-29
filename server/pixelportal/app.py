"""Pixel Portal web server: REST + WebSocket API and static touch UI."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import mimetypes
import os
import random
import re
import time
import uuid
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import backup, health, netinfo, safety, switchcheck, system
from .audio import Volume
from .alexa import AlexaHub, VirtualDevice
from .config import CONSOLES_DIR, NUM_PORTS, THEMES_DIR, UPLOADS_DIR, WEB_DIR, Config, clean_notes
from .govee import GoveeLan
from .govee import MAX_SEGMENTS
from .lights import MODES, LightEngine, parse_target
from .mocks import FakeLgTv, FakeMorph, FakeNmcli, FakeTesmartServer, FakeTink, MockGovee
from .night import MODES as NIGHT_MODES, is_night, minutes as clock_minutes
from .power import Backlight, Button, uptime
from .scaler import BUTTONS, CLEAN, KINDS, RetroTink, ScalerControl, ScalerError, clean_host
from .tesmart import TesmartSwitch
from .tv import PICTURES, TvControl, TvError
from .wifi import Wifi, WifiError

log = logging.getLogger("pixelportal")
MOCK = os.environ.get("PIXELPORTAL_MOCK") == "1"
SAFE = os.environ.get("PIXELPORTAL_SAFE") == "1"   # set by safety.begin() after repeated failed starts
# console ids that Pour Decisions spells differently
POUR_IDS = {"atari2600": "atari", "gameboy": "gb", "gamecube": "gc", "xbox360": "x360"}
ALLOWED_UPLOADS = {"png", "jpg", "jpeg", "webp", "gif", "svg"}
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
SHORT_PRESS = ("screen", "done", "none")
HOLD_ACTIONS = ("shutdown", "reboot", "none")
PERFORMANCE = ("auto", "lite", "full")


def load_casings() -> list[dict]:
    try:
        return json.loads((CONSOLES_DIR / "casings.json").read_text(encoding="utf-8"))["casings"]
    except (OSError, ValueError, KeyError):
        return []


def load_tips() -> list[dict]:
    try:
        return json.loads((CONSOLES_DIR / "tips.json").read_text(encoding="utf-8"))["tips"]
    except (OSError, ValueError, KeyError):
        return []


def load_consoles() -> list[dict]:
    try:
        return json.loads((CONSOLES_DIR / "consoles.json").read_text(encoding="utf-8"))["consoles"]
    except (OSError, ValueError, KeyError):
        return []


def load_themes() -> list[dict]:
    themes = []
    for path in sorted(THEMES_DIR.glob("*/theme.json")):
        try:
            t = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            log.warning("bad theme %s: %s", path, exc)
            continue
        t["id"] = path.parent.name
        t["hasCss"] = (path.parent / "theme.css").exists()
        # Hand-made per-theme badges: themes/<id>/badges/<console id>.(svg|png|webp)
        bdir = path.parent / "badges"
        t["badgeFiles"] = {p.stem: p.name for p in bdir.iterdir()
                           if p.suffix.lower() in (".svg", ".png", ".webp")} if bdir.is_dir() else {}
        themes.append(t)
    return themes


class Hub:
    def __init__(self) -> None:
        self.cfg = Config()
        self.consoles = {c["id"]: c for c in load_consoles()}
        self.casings = {c["id"]: c for c in load_casings()}
        sw = self.cfg.data["switch"]
        self.switch = TesmartSwitch(sw["host"], sw["port"], sw["response_zero_based"])
        self.govee = MockGovee() if MOCK else GoveeLan()
        self.lights = LightEngine(self.govee, lambda: self.cfg.data, self.port_color)
        self.alexa = AlexaHub()
        self.tv = TvControl(lambda: self.cfg.data["tv"], lambda v: self.cfg.update_section("tv", v), self.tv_said)
        self.fake_switch: FakeTesmartServer | None = None
        self.scaler = ScalerControl(lambda: self.cfg.data["scaler"], self.scaler_said)
        self.switch_input: int | None = None    # what the switch last said; self.active can be a console that isn't on it
        self.wifi = Wifi()
        self.fake_nmcli = FakeNmcli() if MOCK else None
        if self.fake_nmcli:
            self.wifi._exec = self.fake_nmcli.exec
        self.fake_tv: FakeLgTv | None = None
        self.fake_morph: FakeMorph | None = None
        self.fake_tink: FakeTink | None = None
        self.active: int | None = None
        self.clients: set[WebSocket] = set()
        self.started = time.monotonic()
        self.last_activity = time.monotonic()
        self.tasks: list[asyncio.Task] = []
        self.backlight = Backlight(enabled=not MOCK)
        self.volume = Volume(fake=MOCK)
        self.screen_on = True
        self.night = False
        self.screen_dimmed = False              # by the backlight; if it can't, the page dims itself
        self.spin: asyncio.Task | None = None   # "Surprise me" choosing a console
        self.surprised = False                  # did it pick the console that's on?
        self.beep_sent: bool | None = None      # what night mode last told the switch
        self.button = Button(self.button_short, self.button_hold, self.button_holding,
                             lambda: self.cfg.data["power"]["hold_seconds"])

    # ---- helpers -------------------------------------------------------
    def port_color(self, index: int | None) -> str:
        if not index:
            return self.cfg.data["lights"]["ambient"]
        port = self.cfg.data["ports"][index - 1]
        if port.get("color"):
            return port["color"]
        return self.consoles.get(port.get("console") or "", {}).get("color", "#ffffff")

    def games_link(self) -> str:
        """The games app's address. Pour Decisions can open on the console that's on ("#games=ps2")."""
        url = self.cfg.data["games"]["url"]
        if "//pour-decisions" not in url and "/pour-decisions/" not in url or "#" in url:
            return url
        console = self.cfg.data["ports"][self.active - 1].get("console") if self.active else None
        if not console or console == "other":
            return url + "#games"
        # it shows every console if it has no list for this one
        return f"{url}#games={POUR_IDS.get(console, console)}"

    def touch(self) -> None:
        self.last_activity = time.monotonic()
        if self.lights.attract_running:
            asyncio.create_task(self.lights.apply(self.active))

    def state(self) -> dict:
        d = self.cfg.data
        return {
            "type": "state",
            "active": self.active,
            "ports": d["ports"],
            "switch": {"online": self.switch.connected, "host": d["switch"]["host"], "port": d["switch"]["port"],
                       "error": self.switch.last_error, "buzzer": d["switch"]["buzzer"],
                       "auto_detect": d["switch"]["auto_detect"],
                       "response_zero_based": d["switch"]["response_zero_based"]},
            "lights": {k: v for k, v in d["lights"].items()},
            "attract": self.lights.attract_running,
            "alexa": {"enabled": d["alexa"]["enabled"], "running": self.alexa.running, "ip": self.alexa.ip,
                      "error": self.alexa.last_error, "names": [v.name for v in self.alexa.devices.values()]},
            "tv": self.tv.state(),
            "scaler": self.scaler.state(),
            "ui": d["ui"],
            "games": {**d["games"], "link": self.games_link()},
            "done": d["done"],
            "asleep": self.lights.asleep,
            "night": {**d["night"], "active": self.night, "screen_dimmed": self.screen_dimmed},
            "system": d["system"],
            "power": {**d["power"], "screen_on": self.screen_on, "button_found": bool(self.button.device),
                      "button_problem": self.button.problem,
                      "button_device": str(self.button.device) if self.button.device else None,
                      "backlight_error": self.backlight.error},
            "mock": MOCK,
            "safe_mode": SAFE,
        }

    async def broadcast(self, msg: dict | None = None) -> None:
        payload = json.dumps(msg or self.state())
        for ws in list(self.clients):
            try:
                await ws.send_text(payload)
            except Exception:  # noqa: BLE001
                self.clients.discard(ws)

    # ---- actions -------------------------------------------------------
    async def set_screen(self, on: bool) -> None:
        if on == self.screen_on:
            return
        self.screen_on = on
        await asyncio.to_thread(self.backlight.set, on)
        if on:
            self.touch()
        await self.broadcast()

    async def done(self, source: str = "touch", client: str | None = None) -> None:
        """Finished playing: TV, lights and the Pi's screen off. Picking a console turns it all back on.
        The consoles and the switch are left alone."""
        if self.spinning:
            self.spin.cancel()
        want = self.cfg.data["done"]
        if want["lights"]:
            self.lights.asleep = True
            await self.lights.apply(self.active)
        if want["tv"]:
            self.tv.turn_off()
        await self.broadcast({"type": "done", "source": source, "client": client})
        if want["screen"]:
            await self.set_screen(False)
        await self.broadcast()

    async def wake(self) -> None:
        """The opposite of done(), without changing console."""
        self.lights.asleep = False
        await self.set_screen(True)
        self.touch()
        await self.lights.apply(self.active)
        self.tv.console_picked(self.cfg.data["ports"][self.active - 1]["tv_picture"] if self.active else None)
        await self.broadcast()

    # ---- night mode ------------------------------------------------------
    async def apply_night(self) -> None:
        """Make the screen, lights and switch match the settings and the clock. Safe to call any time."""
        cfg = self.cfg.data["night"]
        was = (self.night, self.screen_dimmed)
        self.night = is_night(cfg)
        dimmed = await asyncio.to_thread(self.backlight.dim, self._setting("night", "screen", 30, 5) if self.night else None)
        self.screen_dimmed = self.night and dimmed
        level = min(100, self._setting("night", "lights", 40, 1)) if self.night else 100
        if level != self.lights.level:
            self.lights.level = level
            if self.lights.used:
                await self.lights.apply(self.active)
        if (self.night, self.screen_dimmed) != was:
            await self.broadcast()
        await self.night_beep()

    async def night_beep(self) -> None:
        """No beeps from the switch at night. Only speaks up when that changes something, and tries
        again next time if the switch isn't answering."""
        cfg = self.cfg.data["night"]
        want = bool(self.cfg.data["switch"]["buzzer"]) and not (self.night and cfg["quiet"])
        if self.beep_sent is None and cfg["mode"] == "off":
            return
        if want != self.beep_sent and self.switch.connected:
            try:
                await self.switch.set_buzzer(want)
                self.beep_sent = want
            except Exception as exc:  # noqa: BLE001
                log.debug("beep setting not sent: %r", exc)

    async def night_loop(self) -> None:
        while True:
            try:
                await self.apply_night()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("night mode failed")
            await asyncio.sleep(15)

    # ---- power button ----------------------------------------------------
    async def button_short(self) -> None:
        p = self.cfg.data["power"]
        if not p["button"]:
            return
        if p["short_press"] == "screen":
            await self.set_screen(not self.screen_on)
        elif p["short_press"] == "done":
            await (self.done("button") if self.screen_on else self.set_screen(True))

    async def button_holding(self, holding: bool, seconds_left: float) -> None:
        p = self.cfg.data["power"]
        if not p["button"] or p["hold_action"] == "none":
            return
        if holding and not self.screen_on:
            await self.set_screen(True)   # so you can see the countdown
        await self.broadcast({"type": "button", "holding": holding, "seconds": seconds_left, "action": p["hold_action"]})

    async def button_hold(self) -> None:
        p = self.cfg.data["power"]
        if not p["button"] or p["hold_action"] == "none":
            return
        result = await (system.reboot() if p["hold_action"] == "reboot" else system.shutdown())
        log.warning("power button: %s -> %s", p["hold_action"], result.get("message"))
        if result["ok"]:
            await self.broadcast({"type": "restarting", "reason": p["hold_action"] if p["hold_action"] == "reboot" else "shutdown"})
        else:
            await self.broadcast({"type": "button", "holding": False, "seconds": 0, "error": result["message"]})

    async def select(self, index: int, source: str = "touch", client: str | None = None) -> None:
        """`client` = the screen that asked (X-Client-Id); every other screen shows the toast."""
        if not 1 <= index <= NUM_PORTS:
            raise ValueError("bad port")
        if self.cfg.data["ports"][index - 1]["hidden"]:
            raise ValueError("That input is turned off. Turn it on in Settings → Switch.")
        if source != "surprise" and self.spinning:
            self.spin.cancel()          # someone chose for themselves
        self.surprised = source == "surprise"
        self.touch()
        if not self.screen_on:
            await self.set_screen(True)
        port = self.cfg.data["ports"][index - 1]
        if not port["direct"]:
            try:
                await self.switch.switch(index)
            except Exception as exc:  # noqa: BLE001
                log.warning("switch failed: %s", exc)
                await self.broadcast()
                raise
            self.switch_input = index
        self.active = index
        self.lights.asleep = False
        await self.broadcast()
        await self.broadcast({"type": "selected", "port": index, "source": source, "client": client})
        asyncio.create_task(self.lights.apply(index))
        self.tv.console_picked(port["tv_picture"])
        self.scaler.console_picked(port)

    # ---- surprise me -----------------------------------------------------
    @property
    def spinning(self) -> bool:
        return self.spin is not None and not self.spin.done()

    async def surprise(self) -> int:
        """Hop from console to console, slower and slower, and switch to the one it ends on. The screens
        get the whole ride at once and play it themselves; the lights follow along from here."""
        ports = [i for i, p in enumerate(self.cfg.data["ports"], start=1) if not p["hidden"]]
        choices = [i for i in ports if i != self.active]
        if len(ports) < 2:
            raise ValueError("Surprise me needs at least two consoles. Turn on more inputs in Settings → Switch.")
        if self.spinning:
            return 0
        goal = random.choice(choices)
        hops = 2 * len(ports) + random.randrange(len(ports)) if len(ports) > 3 else 12
        end = ports.index(goal)
        ride = [ports[(end - k) % len(ports)] for k in reversed(range(hops))]
        waits = [.07 + .4 * (k / (hops - 1)) ** 3 for k in range(hops)]     # seconds each one stays lit
        self.spin = asyncio.create_task(self._spin(ride, waits))
        return goal

    async def _spin(self, ride: list[int], waits: list[float]) -> None:
        self.touch()
        self.lights.asleep = False
        await self.set_screen(True)
        await self.broadcast({"type": "surprise", "ride": ride, "waits": [round(w * 1000) for w in waits]})
        since = 1.0
        for port, wait in zip(ride, waits):
            if since >= .3 and self.lights.used:        # as often as the strips keep up with
                since = 0
                await self.lights.apply(port)
            await asyncio.sleep(wait)
            since += wait
        try:
            await self.select(ride[-1], source="surprise")
        except Exception as exc:  # noqa: BLE001
            await self.lights.apply(self.active)
            await self.broadcast({"type": "surprise", "error": str(exc) or "the switch isn't answering"})

    # ---- health ------------------------------------------------------------
    async def health(self) -> dict:
        async def ask(*cmd: str) -> str | None:
            if MOCK:
                return {"vcgencmd": "throttled=0x0", "timedatectl": "yes"}[cmd[0]]
            code, out = await system.run(*cmd, timeout=4)
            return out if code == 0 else None

        async def strength() -> tuple[bool, int | None] | None:
            try:
                return await asyncio.wait_for(self.wifi.strength(), 6)
            except (WifiError, asyncio.TimeoutError, OSError):
                return None

        throttled, synced, air = await asyncio.gather(
            ask("vcgencmd", "get_throttled"), ask("timedatectl", "show", "-p", "NTPSynchronized", "--value"), strength())
        root, item = Path("/"), health.item
        d = self.cfg.data
        on_network = bool(netinfo.addresses(d["switch"]["host"]))
        items = [
            health.checked("power", "Power supply", lambda: health.power(throttled)),
            health.checked("temp", "Temperature", lambda: health.temperature(root)),
            health.checked("cpu", "Processor", lambda: health.processor(root)),
            health.checked("memory", "Memory", lambda: health.memory(root)),
            health.checked("disk", "SD card", lambda: health.storage(UPLOADS_DIR.parent)),
            health.wifi(air[1], air[0], on_network) if air else item("wifi", "Wi-Fi", "Can't tell on this machine", "unknown"),
            item("switch", "HDMI switch", "Connected") if self.switch.connected else
            item("switch", "HDMI switch", "Not answering", "bad", "Check its power and network cable, then use Test in Settings → Switch."),
        ]
        if d["alexa"]["enabled"]:
            items.append(item("alexa", "Alexa", "Ready") if self.alexa.running else
                         item("alexa", "Alexa", "Not running", "warn", self.alexa.last_error or "It starts by itself once the network is up."))
        if d["tv"]["enabled"] and self.tv.paired:
            items.append(item("tv", "TV", self.tv.status or "Not used since the app started", "warn" if self.tv.bad else "ok", "See Settings → TV."))
        items.append(health.checked("clock", "Clock", lambda: health.clock((synced or "").strip() or None)))
        if SAFE:
            items.append(item("safe", "Safe mode", "On", "warn", "Pixel Portal failed to start a few times. Restart the app to leave safe mode."))
        up = uptime()
        return {"summary": health.summary(items), "good": all(i["state"] in ("ok", "unknown") for i in items), "items": items,
                "up": health.ago(up) if up is not None else None, "app_up": health.ago(time.monotonic() - self.started)}

    async def scaler_said(self, text: str, bad: bool) -> None:
        await self.broadcast()
        if bad:
            await self.broadcast({"type": "scaler", "message": text})

    async def tv_said(self, text: str, bad: bool) -> None:
        await self.broadcast()
        await self.broadcast({"type": "tv", "message": text, "bad": bad})

    async def sync_alexa(self) -> None:
        a = self.cfg.data["alexa"]
        if not a["enabled"]:
            await self.alexa.stop()
            return
        await self.alexa.start()
        if not self.alexa.running:
            return
        base = int(a["base_port"])
        devs: list[VirtualDevice] = []
        for i, port in enumerate(self.cfg.data["ports"], start=1):
            name = (port.get("name") or "").strip()
            if not name or port.get("hidden"):
                continue

            async def on_change(on: bool, i=i) -> None:
                if on:
                    await self.select(i, source="alexa")

            devs.append(VirtualDevice(f"port{i}", name, base + i, on_change, lambda i=i: self.active == i))
        if a.get("extra_devices"):
            async def portal_change(on: bool) -> None:
                await (self.wake() if on else self.done("alexa"))

            async def lights_change(on: bool) -> None:
                if on:
                    self.lights.asleep = False
                self.cfg.update_section("lights", {"enabled": on})
                await self.lights.apply(self.active)
                await self.broadcast()

            async def attract_change(on: bool) -> None:
                if on:
                    self.lights.start_attract()
                else:
                    await self.lights.apply(self.active)
                await self.broadcast()

            devs.append(VirtualDevice("lights", "Game Lights", base + 20, lights_change,
                                      lambda: bool(self.cfg.data["lights"]["enabled"])))
            devs.append(VirtualDevice("attract", "Attract Mode", base + 21, attract_change,
                                      lambda: self.lights.attract_running))

            async def surprise_change(on: bool) -> None:
                if on:
                    await self.surprise()

            # stays "on" until another console is picked, or Alexa says it didn't work
            devs.append(VirtualDevice("surprise", "Surprise Me", base + 23, surprise_change, lambda: self.spinning or self.surprised))
            devs.append(VirtualDevice("portal", "Pixel Portal", base + 22, portal_change,
                                      lambda: self.screen_on and not self.lights.asleep))
        await self.alexa.sync(devs)

    # ---- background loops ----------------------------------------------
    def _setting(self, section: str, key: str, default: float, low: float = 0) -> float:
        """A number from the config, or `default` if it's missing or garbage."""
        try:
            return max(low, float(self.cfg.data[section][key] or 0))
        except (KeyError, TypeError, ValueError):
            return default

    async def poll_loop(self) -> None:
        """Ask the switch which input is live. A missing/unplugged/confused switch just shows
        as disconnected and is retried; nothing in here may end the loop."""
        while True:
            try:
                was = (self.active, self.switch.connected)
                try:
                    current = await self.switch.query()
                    if current and current != self.switch_input:
                        self.switch_input = current
                        if current != self.active:
                            self.active = current
                            asyncio.create_task(self.lights.apply(current))
                except Exception:  # noqa: BLE001 - switch offline etc.: already in switch.last_error
                    pass
                if (self.active, self.switch.connected) != was:
                    await self.broadcast()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("switch poll failed")
            # back off while the switch is unreachable so a dead link doesn't spin
            wait = self._setting("switch", "poll_seconds", 2.0, 1)
            await asyncio.sleep(wait if self.switch.connected else max(wait, 5))

    async def alexa_loop(self) -> None:
        """Keep Alexa going: start it once the network is up, and restart it if the Pi's
        address changes (Alexa is told the address, so a stale one breaks discovery)."""
        from .alexa import local_ip
        while True:
            await asyncio.sleep(15)
            try:
                if SAFE or not self.cfg.data["alexa"]["enabled"]:
                    continue
                if self.alexa.running and self.alexa.ip != local_ip():
                    log.info("network address changed: restarting Alexa")
                    await self.alexa.stop()
                if not self.alexa.running:
                    was = self.alexa.last_error
                    await self.sync_alexa()
                    if self.alexa.running or self.alexa.last_error != was:
                        await self.broadcast()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("Alexa check failed")

    async def idle_loop(self) -> None:
        while True:
            await asyncio.sleep(15)
            try:
                minutes = self._setting("lights", "attract_minutes", 0)
                if minutes and not self.night and not self.lights.asleep and not self.lights.attract_running and time.monotonic() - self.last_activity > minutes * 60:
                    self.lights.start_attract()
                    await self.broadcast()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("idle check failed")

    async def start(self) -> None:
        """Start everything. Each optional part is started on its own, so one failing part
        (no network yet, no button, Alexa port taken...) can't stop the app from starting."""
        if SAFE:
            log.warning("SAFE MODE: skipping the power button and Alexa")
        if os.environ.get("PIXELPORTAL_COUNTED") == "1":
            self.tasks.append(asyncio.create_task(safety.mark_healthy()))
        if MOCK:
            self.fake_switch = await FakeTesmartServer().start()
            self.switch.configure("127.0.0.1", self.fake_switch.port, True)
            self.fake_tv = await FakeLgTv().start()
            self.fake_tv.attach(self.tv)
            self.fake_morph, self.fake_tink = await FakeMorph().start(), FakeTink()
            self.scaler.kinds = {"morph": self.fake_morph.client(KINDS["morph"]), "retrotink": self.fake_tink.client(KINDS["retrotink"])}
            if not self.cfg.data["lights"]["devices"]:
                # Demo setup: one segmented RGBIC strip wrapping every cube,
                # 3 segments per cube (the budget option), plus spare strips.
                devs = {d["id"]: dict(d) for d in self.govee.devices}
                strip = self.govee.devices[0]["id"]
                devs[strip].update(name="Stand strip (RGBIC)", sku="H61A2", segments=24)
                self.cfg.data["lights"]["devices"] = devs
                for i, port in enumerate(self.cfg.data["ports"]):
                    port["lights"] = [f"{strip}#{3 * i + k}" for k in (1, 2, 3)]
        self.tasks += [asyncio.create_task(self.poll_loop()), asyncio.create_task(self.idle_loop()),
                       asyncio.create_task(self.night_loop()),
                       asyncio.create_task(self.alexa_loop())]
        if not MOCK and not SAFE:
            try:
                self.button.start()
            except Exception:  # noqa: BLE001
                log.exception("power button failed to start")
        if not SAFE:
            try:
                await self.sync_alexa()
            except Exception:  # noqa: BLE001
                log.exception("Alexa failed to start")

    async def stop(self) -> None:
        for t in [*self.tasks, *([self.spin] if self.spin else [])]:
            t.cancel()
        if not self.screen_on:
            with contextlib.suppress(Exception):
                self.backlight.set(True)   # never leave the screen dark across a restart
        with contextlib.suppress(Exception):
            self.backlight.dim(None)
        steps = [self.button.stop(), self.lights.stop_attract(), self.alexa.stop(), self.switch.close(), self.govee.close(),
                 self.tv.stop(), self.scaler.stop()]
        if self.fake_switch:
            steps.append(self.fake_switch.stop())
        if self.fake_tv:
            steps.append(self.fake_tv.stop())
        if self.fake_morph:
            steps.append(self.fake_morph.stop())
        for step in steps:   # keep shutting down the rest even if one part complains
            try:
                await step
            except Exception:  # noqa: BLE001
                log.exception("error while stopping")
        if os.environ.get("PIXELPORTAL_COUNTED") == "1":
            safety.clean_exit()   # a normal stop/restart/reboot isn't a crash


hub = Hub()


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    await hub.start()
    yield
    await hub.stop()


app = FastAPI(title="Pixel Portal", lifespan=lifespan)


@app.middleware("http")
async def no_scripts_in_uploads(request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/uploads/"):
        resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    elif request.url.path.endswith((".html", "/", ".js", ".css", ".json")):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def _err(exc: Exception, status: int = 502) -> HTTPException:
    return HTTPException(status, detail=str(exc) or type(exc).__name__)


# ---- state & switching ---------------------------------------------------
@app.get("/api/state")
async def get_state():
    return hub.state()


@app.post("/api/select/{index}")
async def select(index: int, request: Request):
    try:
        await hub.select(index, client=request.headers.get("x-client-id"))
    except ValueError as exc:
        raise _err(exc, 400)
    except Exception as exc:  # noqa: BLE001
        raise _err(exc)
    return {"ok": True, "active": hub.active}


@app.post("/api/surprise")
async def surprise():
    """Pick a console at random, with a few seconds of show first."""
    try:
        await hub.surprise()
    except ValueError as exc:
        raise _err(exc, 400)
    return {"ok": True}


@app.get("/api/health")
async def health_page():
    return await hub.health()


@app.post("/api/activity")
async def activity():
    hub.touch()
    return {"ok": True}


@app.post("/api/screen")
async def screen(body: dict = Body(default={})):
    """{"on": true|false}, or {} to toggle."""
    on = body.get("on")
    await hub.set_screen(not hub.screen_on if on is None else bool(on))
    return {"screen_on": hub.screen_on, "backlight_error": hub.backlight.error}


@app.post("/api/done")
async def done(request: Request):
    """Finished playing: turn off what Settings → System → Done button lists."""
    await hub.done(client=request.headers.get("x-client-id"))
    return {"ok": True}


@app.post("/api/button")
async def button(body: dict = Body(...)):
    """Simulate the power button: {"press": "short"} or {"press": "hold"} (runs the hold action!)."""
    press = body.get("press")
    if press == "short":
        await hub.button_short()
    elif press == "hold":
        await hub.button_hold()
    else:
        raise HTTPException(400, 'Send {"press": "short"} or {"press": "hold"}')
    return {"ok": True, "screen_on": hub.screen_on}


@app.put("/api/ports/{index}")
async def update_port(index: int, body: dict = Body(...)):
    if not 1 <= index <= NUM_PORTS:
        raise HTTPException(404)
    clean: dict = {}
    if "name" in body:
        clean["name"] = str(body["name"])[:24].strip() or f"Input {index}"
    if "console" in body:
        clean["console"] = body["console"] if body["console"] in hub.consoles or body["console"] is None else None
    if "notes" in body:
        clean["notes"] = clean_notes(body["notes"])
    if "casing" in body:
        clean["casing"] = body["casing"] if body["casing"] in hub.casings else None
    if "image" in body:
        img = body["image"]
        clean["image"] = img if img is None or (UPLOADS_DIR / str(img)).exists() else None
    if "color" in body:
        clean["color"] = body["color"] if body["color"] is None or HEX_RE.match(str(body["color"])) else None
    if "lights" in body and isinstance(body["lights"], list):
        known = hub.cfg.data["lights"]["devices"]

        def ok(target: str) -> bool:
            dev, seg = parse_target(str(target))
            if dev not in known:
                return False
            return seg is None or 1 <= seg <= int(known[dev].get("segments") or 0)

        clean["lights"] = list(dict.fromkeys(str(t) for t in body["lights"] if ok(t)))
    if "hidden" in body:
        clean["hidden"] = bool(body["hidden"])
        if clean["hidden"] and all(p["hidden"] for i, p in enumerate(hub.cfg.data["ports"], start=1) if i != index):
            raise HTTPException(400, "Keep at least one input on.")
    if "tv_picture" in body:
        clean["tv_picture"] = body["tv_picture"] if body["tv_picture"] in list(PICTURES) else None
    if "direct" in body:
        clean["direct"] = bool(body["direct"])
    if isinstance(body.get("scaler"), dict):
        try:
            clean["scaler"] = {**hub.cfg.data["ports"][index - 1]["scaler"],
                               **{k: CLEAN[k](v) for k, v in body["scaler"].items() if k in CLEAN}}
        except ScalerError as exc:
            raise _err(exc, 400)
    hub.cfg.update_port(index - 1, clean)
    await hub.broadcast()
    if set(clean) - {"notes", "tv_picture"}:
        asyncio.create_task(hub.lights.apply(hub.active))
    if "name" in clean or "hidden" in clean:
        asyncio.create_task(hub.sync_alexa())
    return hub.cfg.data["ports"][index - 1]


@app.post("/api/upload")
async def upload(body: dict = Body(...)):
    m = re.match(r"^data:image/([a-z+]+);base64,(.+)$", str(body.get("data", "")), re.S)
    if not m:
        raise HTTPException(400, "Expected an image data URL")
    ext = {"svg+xml": "svg", "jpeg": "jpg"}.get(m.group(1), m.group(1))
    if ext not in ALLOWED_UPLOADS:
        raise HTTPException(400, "Use PNG, JPG, WEBP, GIF or SVG")
    raw = base64.b64decode(m.group(2))
    if len(raw) > 4 * 1024 * 1024:
        raise HTTPException(400, "Image must be under 4 MB")
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex[:12]}.{ext}"
    (UPLOADS_DIR / name).write_bytes(raw)
    return {"file": name, "url": f"/uploads/{name}"}


# ---- settings ------------------------------------------------------------
@app.put("/api/settings/{section}")
async def update_settings(section: str, body: dict = Body(...)):
    if section not in ("switch", "lights", "alexa", "ui", "games", "system", "power", "tv", "scaler", "done", "night"):
        raise HTTPException(404)
    if section == "scaler":
        body.pop("serial", None)    # set by finding it
        if body.get("kind", "none") not in ("none", *KINDS):
            raise HTTPException(400, "Unknown upscaler")
        if "host" in body:
            try:
                body["host"] = clean_host(body["host"])
            except ScalerError as exc:
                raise _err(exc, 400)
        for k in ("user", "password"):
            if k in body:
                body[k] = str(body[k])[:64]
        for k in ("enabled", "older"):
            if k in body:
                body[k] = bool(body[k])
    if section == "switch" and "auto_detect" in body:
        body["auto_detect"] = bool(body["auto_detect"])
        try:                # the switch can't be asked, so only remember what really went out
            await hub.switch.set_auto_detect(body["auto_detect"])
        except Exception:  # noqa: BLE001
            raise HTTPException(502, "The switch isn't answering, so nothing changed.") from None
    if section == "tv":     # the rest is set by pairing
        body = {k: v for k, v in body.items() if k in ("enabled", "input")}
        if "input" in body and body["input"] not in [i["id"] for i in hub.cfg.data["tv"]["inputs"]]:
            raise HTTPException(400, "That TV has no such input")
    if section == "done":
        body = {k: bool(v) for k, v in body.items()}
    if section == "night":
        if body.get("mode", "off") not in NIGHT_MODES or any(k in body and clock_minutes(body[k]) is None for k in ("start", "end")):
            raise HTTPException(400, "bad night mode setting")
        for k in ("screen", "lights"):
            if k in body:
                try:
                    body[k] = max(5, min(100, int(body[k])))
                except (TypeError, ValueError):
                    raise HTTPException(400, "bad brightness") from None
        if "quiet" in body:
            body["quiet"] = bool(body["quiet"])
    if section == "games" and "url" in body:
        url = str(body["url"] or "").strip()
        if url and "://" not in url:
            url = "https://" + url
        if url and not re.fullmatch(r"https?://[\w.-]+(:\d{1,5})?([/?#][^\s\"'<>]*)?", url[:300]):
            raise HTTPException(400, "That isn't a web address.")
        body["url"] = url[:300]
    if section == "power":
        if body.get("short_press", "screen") not in SHORT_PRESS or body.get("hold_action", "none") not in HOLD_ACTIONS:
            raise HTTPException(400, "bad power setting")
        if "hold_seconds" in body:
            try:
                body["hold_seconds"] = max(2, min(10, int(body["hold_seconds"])))
            except (TypeError, ValueError):
                raise HTTPException(400, "bad hold_seconds") from None
    if section == "ui" and "performance" in body and body["performance"] not in PERFORMANCE:
        raise HTTPException(400, "bad performance setting")
    if section == "lights" and "mode" in body and body["mode"] not in MODES:
        raise HTTPException(400, "bad mode")
    if section == "lights" and "devices" in body:
        body.pop("devices")
    hub.cfg.update_section(section, body)
    hub.touch()
    if section == "switch":
        sw = hub.cfg.data["switch"]
        if not MOCK:
            hub.switch.configure(sw["host"], int(sw["port"]), bool(sw["response_zero_based"]))
        if "buzzer" in body:
            with contextlib.suppress(Exception):
                on = bool(body["buzzer"]) and not (hub.night and hub.cfg.data["night"]["quiet"])
                await hub.switch.set_buzzer(on)
                hub.beep_sent = on
    if section == "night":
        await hub.apply_night()
    if section == "lights" and {"mode", "enabled", "brightness"} & set(body):
        hub.lights.asleep = False       # someone wants light again after Done
    if section == "lights":
        asyncio.create_task(hub.lights.apply(hub.active))
    if section == "alexa":
        asyncio.create_task(hub.sync_alexa())
    await hub.broadcast()
    if section in ("tv", "scaler"):     # these hold a key or password
        return {"tv": hub.tv, "scaler": hub.scaler}[section].state()
    return hub.cfg.data[section]


@app.post("/api/switch/test")
async def switch_test():
    try:
        current = await hub.switch.query()
    except Exception as exc:  # noqa: BLE001
        log.info("switch test failed: %s", exc or type(exc).__name__)
        return {"ok": False, "message": await switchcheck.diagnose(hub.switch.host, hub.switch.port)}
    await hub.broadcast()
    return {"ok": True, "message": f"Connected — the switch is on input {current}." if current
            else "Connected, but the switch's answer wasn't understood: " + hub.switch.odd_reply.hex(" ")}


@app.post("/api/switch/reset")
async def switch_reset():
    """Hang up on the switch and connect again. A switch stuck on an old connection (the Pi lost power)
    only lets go when it's powered off, so say so if this didn't help."""
    try:
        current = await hub.switch.reset()
    except Exception as exc:  # noqa: BLE001
        log.info("switch reset didn't help: %s", exc or type(exc).__name__)
        current = None
    await hub.broadcast()
    if current:
        return {"ok": True, "message": f"Reset and connected: the switch is on input {current}. If it still acts up, "
                "turn the TESmart off, wait 10 seconds, and turn it back on."}
    return {"ok": False, "message": "Reset, but the switch still isn't answering. Turn the TESmart off, wait 10 seconds, "
            "and turn it back on. This message changes when it's connected."}


@app.post("/api/tv/discover")
async def tv_discover():
    try:
        return {"tvs": await hub.tv.discover()}
    except OSError as exc:
        raise _err(exc)


@app.post("/api/tv/pair")
async def tv_pair(body: dict = Body(...)):
    """{"host", "name"?, "brand"?}. Answers once someone has answered the question on the TV (up to 2 minutes)."""
    try:
        await hub.tv.pair(body.get("host"), str(body.get("name") or "")[:40])
    except TvError as exc:
        return {"ok": False, "message": str(exc)}
    await hub.broadcast()
    return {"ok": True, "message": f"Connected to {hub.cfg.data['tv']['name']}."}


@app.post("/api/tv/test")
async def tv_test():
    """Do now what picking a console does."""
    if not hub.tv.paired:
        return {"ok": False, "message": "Connect a TV first."}
    ok = await asyncio.shield(hub.tv.start())
    return {"ok": ok, "message": hub.tv.status}


@app.get("/api/tv/picture")
async def tv_picture():
    """The picture mode the TV is using now, for "Use the one on now"."""
    try:
        return {"picture": await hub.tv.picture_now()}
    except TvError as exc:
        raise _err(exc, 400)


@app.post("/api/tv/forget")
async def tv_forget():
    await hub.tv.forget()
    await hub.broadcast()
    return {"ok": True}


@app.post("/api/scaler/test")
async def scaler_test():
    try:
        return {"ok": True, "message": await hub.scaler.do(lambda d: d.check())}
    except ScalerError as exc:
        return {"ok": False, "message": str(exc)}


@app.post("/api/scaler/find")
async def scaler_find():
    """Find the RetroTINK among the Pi's USB devices."""
    try:
        r = await hub.scaler.kinds.get("retrotink", RetroTink).find()
    except ScalerError as exc:
        return {"ok": False, "message": str(exc)}
    hub.cfg.update_section("scaler", {k: r[k] for k in ("serial", "older") if k in r})
    await hub.broadcast()
    return {"ok": r["ok"], "message": r["message"]}


@app.post("/api/scaler/button")
async def scaler_button(body: dict = Body(...)):
    """{"button": menu|ok|back|up|down|left|right, "held"?: true while it's held down}"""
    button = body.get("button")
    if button not in BUTTONS:
        raise HTTPException(400, "Unknown button")
    hub.touch()
    try:
        await hub.scaler.do(lambda d: d.press(button, bool(body.get("held"))))
    except ScalerError as exc:
        raise _err(exc)
    return {"ok": True}


@app.get("/api/scaler/presets")
async def scaler_presets(folder: str = "/sdcard/presets"):
    """Morph: what's on its SD card, and the preset it's using now."""
    if hub.cfg.data["scaler"]["kind"] != "morph":
        raise HTTPException(400, "Only the Morph has a list of presets")

    async def look(d):
        return {**await d.presets(folder), "loaded": await d.loaded()}
    try:
        return await hub.scaler.do(look)
    except ScalerError as exc:
        raise _err(exc)


@app.post("/api/lights/discover")
async def lights_discover():
    try:
        found = await hub.govee.discover()
    except OSError as exc:
        raise _err(exc)
    devices = hub.cfg.data["lights"]["devices"]
    for d in found:
        prev = devices.get(d["id"], {})
        devices[d["id"]] = {**d, "name": prev.get("name", d["name"])}
    hub.cfg.save()
    await hub.broadcast()
    return {"found": len(found), "devices": devices}


@app.put("/api/lights/devices/{dev_id}")
async def rename_device(dev_id: str, body: dict = Body(...)):
    devices = hub.cfg.data["lights"]["devices"]
    if dev_id not in devices:
        raise HTTPException(404)
    if "name" in body:
        devices[dev_id]["name"] = str(body["name"])[:24]
    if "segments" in body:
        n = max(0, min(MAX_SEGMENTS, int(body["segments"] or 0)))
        devices[dev_id]["segments"] = n
        for port in hub.cfg.data["ports"]:  # drop segment targets past the new count
            def keep(t: str) -> bool:
                dev, seg = parse_target(t)
                return dev != dev_id or seg is None or seg <= n

            port["lights"] = [t for t in port["lights"] if keep(t)]
    hub.cfg.save()
    asyncio.create_task(hub.lights.apply(hub.active, force=True))
    await hub.broadcast()
    return devices[dev_id]


@app.delete("/api/lights/devices/{dev_id}")
async def forget_device(dev_id: str):
    hub.cfg.data["lights"]["devices"].pop(dev_id, None)
    for port in hub.cfg.data["ports"]:
        port["lights"] = [t for t in port["lights"] if parse_target(t)[0] != dev_id]
    hub.cfg.save()
    await hub.broadcast()
    return {"ok": True}


@app.post("/api/lights/identify/{dev_id}")
async def identify(dev_id: str, segment: int | None = None):
    asyncio.create_task(hub.lights.identify(dev_id, segment))
    return {"ok": True}


@app.post("/api/lights/attract")
async def attract(body: dict = Body(...)):
    if body.get("on"):
        hub.lights.start_attract()
    else:
        hub.touch()
        await hub.lights.apply(hub.active)
    await hub.broadcast()
    return {"attract": hub.lights.attract_running}


@app.get("/api/lights/debug")
async def lights_debug():
    if isinstance(hub.govee, MockGovee):
        return {"state": hub.govee.state, "log": hub.govee.log[-40:]}
    return {"mock": False}


# ---- catalog ---------------------------------------------------------------
@app.get("/api/themes")
async def themes():
    return load_themes()


@app.get("/api/casings")
async def casings():
    return list(hub.casings.values())


@app.get("/api/consoles")
async def consoles():
    return list(hub.consoles.values())


@app.get("/api/tips")
async def tips():
    return load_tips()


@app.get("/api/badge-styles")
async def badge_styles():
    root = CONSOLES_DIR / "badges"
    return sorted(p.name for p in root.iterdir() if p.is_dir())


# ---- system ----------------------------------------------------------------
@app.get("/api/system/version")
async def sys_version():
    return {**await system.version(), "platform": system.sys.platform, "mock": MOCK}


@app.post("/api/system/check-update")
async def sys_check():
    s = hub.cfg.data["system"]
    return await system.check(s["update_remote"], s["update_branch"])


@app.post("/api/system/update")
async def sys_update():
    s = hub.cfg.data["system"]
    result = await system.apply_update(s["update_remote"], s["update_branch"])
    if result.get("updated"):
        await hub.broadcast({"type": "restarting", "reason": "update"})
        system.schedule_restart(1.5)
    return result


@app.post("/api/system/restart")
async def sys_restart():
    await hub.broadcast({"type": "restarting", "reason": "restart"})
    system.schedule_restart(0.8)
    return {"ok": True, "message": "Restarting…"}


@app.post("/api/system/reload-screens")
async def sys_reload():
    await hub.broadcast({"type": "reload"})
    return {"ok": True}


@app.get("/api/volume")
async def get_volume():
    """The Pi's own output volume (not Pixel Portal's sound effects)."""
    return await hub.volume.get()


@app.put("/api/volume")
async def put_volume(body: dict = Body(...)):
    volume, muted = body.get("volume"), body.get("muted")
    try:
        volume = None if volume is None else int(volume)
    except (TypeError, ValueError):
        raise HTTPException(400, "volume must be 0-100") from None
    return await hub.volume.set(volume, None if muted is None else bool(muted))


@app.get("/api/network")
async def network():
    """Addresses + QR code for opening the hub from a phone."""
    return await asyncio.to_thread(netinfo.info, int(os.environ.get("PIXELPORTAL_PORT", "8080")),
                                   str(hub.cfg.data["switch"]["host"] or ""))


@app.get("/api/games")
async def games_link():
    url = hub.games_link()
    return {"url": url, "qr": netinfo.qr_svg(url) if url else None}


LOCAL = {"127.0.0.1", "::1"}


async def _wifi(request: Request, job) -> dict:
    """Only for the Pi's own screen: a phone would cut itself off halfway, and nobody else on the network
    should be able to move the Pi to another one."""
    if not request.client or request.client.host not in LOCAL:
        raise HTTPException(403, "Change the Wi-Fi on the Pi's own screen.")
    hub.touch()
    try:
        r = await job()
    except WifiError as exc:
        return {"ok": False, "message": str(exc), "password": exc.password}
    return r if isinstance(r, dict) else {"ok": True, "message": r}


@app.get("/api/wifi")
async def wifi_look(request: Request):
    r = await _wifi(request, lambda: hub.wifi.look())
    if "networks" not in r:
        raise HTTPException(502, r["message"])
    return r


@app.post("/api/wifi/on")
async def wifi_on(request: Request):
    return await _wifi(request, lambda: hub.wifi.turn_on())


@app.post("/api/wifi/join")
async def wifi_join(request: Request, body: dict = Body(...)):
    """{"ssid", "password"?, "hidden"?}"""
    return await _wifi(request, lambda: hub.wifi.join(body.get("ssid"), body.get("password"), bool(body.get("hidden"))))


@app.post("/api/wifi/forget")
async def wifi_forget(request: Request, body: dict = Body(...)):
    return await _wifi(request, lambda: hub.wifi.forget(body.get("ssid")))


@app.post("/api/system/desktop")
async def sys_desktop(request: Request):
    if not request.client or request.client.host not in LOCAL:
        raise HTTPException(403, "Do this on the Pi's own screen.")
    if MOCK:
        return {"ok": False, "message": "Mock mode: there is no kiosk to close."}
    return await system.exit_kiosk()


@app.post("/api/system/reboot")
async def sys_reboot():
    result = await system.reboot()
    if result["ok"]:
        await hub.broadcast({"type": "restarting", "reason": "reboot"})
    return result


@app.post("/api/system/shutdown")
async def sys_shutdown():
    result = await system.shutdown()
    if result["ok"]:
        await hub.broadcast({"type": "restarting", "reason": "shutdown"})
    return result


@app.get("/api/backup")
async def get_backup():
    data = await asyncio.to_thread(backup.make, hub.cfg.data, UPLOADS_DIR)
    name = f"pixel-portal-backup-{data['saved'][:10]}.json"
    return Response(json.dumps(data, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@app.post("/api/restore")
async def restore(body: dict = Body(...)):
    try:
        data, images = backup.read(body, hub.cfg.data)
    except backup.BackupError as exc:
        raise _err(exc, 400)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    for name, blob in images.items():
        (UPLOADS_DIR / name).write_bytes(blob)
    hub.cfg.replace(data)
    # everything (switch, lights, Alexa, TV) starts again with the restored settings
    await hub.broadcast({"type": "restarting", "reason": "restart"})
    system.schedule_restart(1.0)
    return {"ok": True, "message": "Restored. Restarting…"}


@app.post("/api/system/factory-reset")
async def sys_reset(body: dict = Body(...)):
    if body.get("confirm") != "RESET":
        raise HTTPException(400, "Send {\"confirm\": \"RESET\"}")
    hub.cfg.reset()
    hub.lights.asleep = False
    await hub.apply_night()
    await hub.lights.apply(hub.active, force=True)
    asyncio.create_task(hub.sync_alexa())
    await hub.broadcast()
    return {"ok": True, "message": "Settings reset to defaults."}


# ---- websocket ---------------------------------------------------------------
@app.websocket("/ws")
async def ws(socket: WebSocket):
    await socket.accept()
    hub.clients.add(socket)
    try:
        await socket.send_text(json.dumps(hub.state()))
        while True:
            msg = await socket.receive_text()
            if msg == "ping":
                await socket.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        pass
    finally:
        hub.clients.discard(socket)


@app.exception_handler(HTTPException)
async def http_error(_req, exc: HTTPException):
    return JSONResponse({"ok": False, "message": exc.detail}, status_code=exc.status_code)


mimetypes.add_type("application/vnd.android.package-archive", ".apk")
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/themes", StaticFiles(directory=THEMES_DIR), name="themes")
app.mount("/consoles", StaticFiles(directory=CONSOLES_DIR), name="consoles")
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")
app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
