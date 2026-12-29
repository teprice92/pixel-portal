"""Light engine: decides what every cube's light shows.

A cube (console port) is lit by "targets" listed in ``port.lights``:
  "<device id>"        the whole strip (one strip per cube)
  "<device id>#<n>"    segment n of an RGBIC strip (one strip wrapping many cubes)
Both styles can be mixed. A segmented device needs ``devices[id].segments`` > 0.

Modes (``config.lights.mode``):
  spotlight  selected cube bright in its color, other cubes dim ambient
  solo       selected cube lit, everything else off
  match      every cube shows the selected console's color
  off        all lights off
Attract mode (idle) cycles a rainbow chase across the cubes.
``LightEngine.asleep`` (Done button) keeps everything off until a console is picked;
``LightEngine.level`` (night mode) dims everything.
"""
from __future__ import annotations

import asyncio
import colorsys
import logging
from collections import defaultdict
from typing import Callable

from .govee import hex_to_rgb, pt_real, segment_color_packet

log = logging.getLogger("pixelportal.lights")

MODES = ("spotlight", "solo", "match", "off")
OFF = {"on": False}


def hsv_hex(h: float, s: float = 1.0, v: float = 1.0) -> str:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return "#{:02x}{:02x}{:02x}".format(int(r * 255), int(g * 255), int(b * 255))


def scale(color: str, pct: float) -> str:
    """Dim a color for segments (segments share one strip brightness)."""
    c = hex_to_rgb(color)
    f = max(0.0, min(1.0, pct / 100))
    return "#{:02x}{:02x}{:02x}".format(*(round(c[k] * f) for k in "rgb"))


def parse_target(target: str) -> tuple[str, int | None]:
    dev, sep, seg = target.rpartition("#")
    if sep and seg.isdigit():
        return dev, int(seg)
    return target, None


def plan(cfg: dict, active: int | None, port_color: Callable[[int], str]) -> dict[str, dict]:
    """Return {target: {"on", "color", "brightness"}} for the current state."""
    lights = cfg["lights"]
    mode = lights.get("mode", "spotlight") if lights.get("enabled", True) else "off"
    out: dict[str, dict] = {}
    active_color = port_color(active) if active else lights["ambient"]
    for idx, port in enumerate(cfg["ports"], start=1):
        for target in port.get("lights", []):
            selected = idx == active
            if mode == "off":
                want = dict(OFF)
            elif mode == "match":
                want = {"on": True, "color": active_color, "brightness": lights["brightness"]}
            elif selected:
                want = {"on": True, "color": port_color(idx), "brightness": lights["brightness"]}
            elif mode == "solo":
                want = dict(OFF)
            else:  # spotlight
                want = {"on": True, "color": lights["ambient"], "brightness": lights["dim_brightness"]}
            # A target shared by two cubes: the selected cube wins.
            if target not in out or selected:
                out[target] = want
    return out


def device_commands(wanted: dict[str, dict], full_brightness: int) -> dict[str, dict]:
    """Group target wants by physical device.

    Returns {device_id: {"whole": want | None, "segments": {n: color_or_None}, "brightness": int}}.
    Segments are dimmed by color scaling relative to the strip brightness.
    """
    out: dict[str, dict] = defaultdict(lambda: {"whole": None, "segments": {}, "brightness": full_brightness})
    for target, want in wanted.items():
        dev, seg = parse_target(target)
        if seg is None:
            out[dev]["whole"] = want
        else:
            if want.get("on"):
                rel = 100 * want["brightness"] / max(1, full_brightness)
                out[dev]["segments"][seg] = scale(want["color"], rel)
            else:
                out[dev]["segments"][seg] = "#000000"
    return dict(out)


class LightEngine:
    def __init__(self, govee, get_cfg: Callable[[], dict], port_color: Callable[[int], str]):
        self.govee = govee
        self.get_cfg = get_cfg
        self.port_color = port_color
        self._sent: dict[str, dict] = {}         # device -> last whole-strip want
        self._segs: dict[str, dict[int, str]] = {}  # device -> {segment: color}
        self._attract_task: asyncio.Task | None = None
        self._apply_lock = asyncio.Lock()
        self.asleep = False
        self.level = 100

    @property
    def attract_running(self) -> bool:
        return self._attract_task is not None and not self._attract_task.done()

    def _cfg(self) -> dict:
        """The settings as they count right now: dimmed at night, off when asleep."""
        cfg = self.get_cfg()
        if self.level >= 100 and not self.asleep:
            return cfg
        lights = dict(cfg["lights"])
        for key in ("brightness", "dim_brightness"):
            lights[key] = max(1, round(lights[key] * self.level / 100))
        if self.asleep:
            lights["enabled"] = False
        return {**cfg, "lights": lights}

    @property
    def used(self) -> bool:
        """Has anything been sent yet? (Night mode dims lights that are on, it doesn't turn them on.)"""
        return bool(self._sent) or self.attract_running

    def _ip(self, dev_id: str) -> str | None:
        dev = self.get_cfg()["lights"]["devices"].get(dev_id)
        return dev.get("ip") if dev else None

    async def _push_whole(self, dev_id: str, want: dict, force: bool = False) -> None:
        ip = self._ip(dev_id)
        if not ip:
            return
        last = self._sent.get(dev_id, {})
        if not force and last == want:
            return
        if not want.get("on"):
            await self.govee.send(ip, "turn", {"value": 0})
        else:
            if force or not last.get("on"):
                await self.govee.send(ip, "turn", {"value": 1})
            if force or last.get("color") != want["color"]:
                await self.govee.send(ip, "colorwc", {"color": hex_to_rgb(want["color"]), "colorTemInKelvin": 0})
            if force or last.get("brightness") != want["brightness"]:
                await self.govee.send(ip, "brightness", {"value": max(1, min(100, int(want["brightness"])))})
        self._sent[dev_id] = dict(want)

    async def _push_segments(self, dev_id: str, segs: dict[int, str], brightness: int, force: bool = False) -> None:
        ip = self._ip(dev_id)
        if not ip:
            return
        strip = {"on": True, "brightness": brightness, "segmented": True}
        last = self._sent.get(dev_id, {})
        if force or last != strip:
            await self.govee.send(ip, "turn", {"value": 1})
            await self.govee.send(ip, "brightness", {"value": max(1, min(100, int(brightness)))})
            self._sent[dev_id] = strip
            force = True
        prev = self._segs.setdefault(dev_id, {})
        changed = {s: c for s, c in segs.items() if force or prev.get(s) != c}
        if not changed:
            return
        by_color: dict[str, list[int]] = defaultdict(list)
        for s, c in changed.items():
            by_color[c].append(s)
        packets = [segment_color_packet(c, sorted(ss)) for c, ss in by_color.items()]
        await self.govee.send(ip, "ptReal", pt_real(packets))
        prev.update(changed)

    async def _apply_wanted(self, wanted: dict[str, dict], force: bool = False) -> None:
        cfg = self._cfg()["lights"]
        jobs = []
        for dev, cmd in device_commands(wanted, cfg["brightness"]).items():
            if cmd["segments"]:
                all_off = not any(c != "#000000" for c in cmd["segments"].values())
                if all_off and len(cmd["segments"]) >= cfg["devices"].get(dev, {}).get("segments", 0):
                    jobs.append(self._push_whole(dev, OFF, force))
                    self._segs.pop(dev, None)
                else:
                    jobs.append(self._push_segments(dev, cmd["segments"], cmd["brightness"], force))
            elif cmd["whole"] is not None:
                jobs.append(self._push_whole(dev, cmd["whole"], force))
        for res in await asyncio.gather(*jobs, return_exceptions=True):
            if isinstance(res, Exception):
                log.warning("light update failed: %r", res)

    async def apply(self, active: int | None, force: bool = False) -> None:
        """Update every light. Never raises: lights are a nice-to-have, a bad color in the
        config or an unreachable strip must not break switching consoles."""
        await self.stop_attract()
        try:
            async with self._apply_lock:
                await self._apply_wanted(plan(self._cfg(), active, self.port_color), force)
        except Exception:  # noqa: BLE001
            log.exception("updating the lights failed")

    async def identify(self, dev_id: str, segment: int | None = None) -> None:
        """Blink a strip (or one segment) white so you can see which cube it is."""
        ip = self._ip(dev_id)
        if not ip:
            return
        if segment:
            await self.govee.send(ip, "turn", {"value": 1})
            await self.govee.send(ip, "brightness", {"value": 100})
            for _ in range(3):
                await self.govee.send(ip, "ptReal", pt_real([segment_color_packet("#ffffff", [segment])]))
                await asyncio.sleep(0.35)
                await self.govee.send(ip, "ptReal", pt_real([segment_color_packet("#000000", [segment])]))
                await asyncio.sleep(0.25)
            self._segs.pop(dev_id, None)
            self._sent.pop(dev_id, None)
            return
        for _ in range(3):
            await self.govee.send(ip, "turn", {"value": 1})
            await self.govee.send(ip, "colorwc", {"color": {"r": 255, "g": 255, "b": 255}, "colorTemInKelvin": 0})
            await self.govee.send(ip, "brightness", {"value": 100})
            await asyncio.sleep(0.4)
            await self.govee.send(ip, "turn", {"value": 0})
            await asyncio.sleep(0.3)
        self._sent.pop(dev_id, None)
        self._segs.pop(dev_id, None)

    def start_attract(self) -> None:
        self.asleep = False
        if not self.attract_running:
            self._attract_task = asyncio.create_task(self._attract())

    async def stop_attract(self) -> None:
        task = self._attract_task
        self._attract_task = None
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _attract(self) -> None:
        step = 0
        try:
            while True:
                cfg = self._cfg()
                if not cfg["lights"].get("enabled", True):
                    return
                wanted = {}
                for idx, port in enumerate(cfg["ports"]):
                    color = hsv_hex(step / 24 + idx / 8)
                    for target in port.get("lights", []):
                        wanted[target] = {"on": True, "color": color, "brightness": cfg["lights"]["brightness"]}
                await self._apply_wanted(wanted)
                step += 1
                await asyncio.sleep(1.5)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("attract mode stopped")
