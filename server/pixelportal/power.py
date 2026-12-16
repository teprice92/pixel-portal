"""Physical power button and screen on/off.

Wiring: a momentary push button between GPIO3 (header pin 5) and any ground pin (e.g. pin 9).

* GPIO3 is the Pi's wake pin: pulling it low starts a Pi that has been shut down, so the
  same button turns it back on (no code involved, it's the firmware).
* While running, ``deploy/install.sh`` adds ``dtoverlay=gpio-key,...,keycode=148`` to
  config.txt. The kernel then reports the button as a key (KEY_PROG1) on /dev/input;
  this module reads those events, so no GPIO library is needed. KEY_PROG1 is ignored by
  the desktop and by systemd-logind, so the button only does what Pixel Portal says.

Short press -> ``on_short`` (default: screen off/on). Held for ``hold_seconds`` ->
``on_hold`` (default: shut down). Let go part-way through a hold to cancel.

Screen off = Touch Display backlight off via /sys/class/backlight (install.sh makes it
writable), plus a black overlay in the UI that swallows the first tap and turns it back on.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import struct
import sys
import time
from pathlib import Path
from typing import Awaitable, Callable

log = logging.getLogger("pixelportal.power")

KEY_PROG1 = 148
EV_KEY = 1
EVENT = struct.Struct("llHHi")   # struct input_event (native long = kernel ABI seen by this process)
INPUT_SYS = Path("/sys/class/input")
BACKLIGHT_SYS = Path("/sys/class/backlight")


# ---------------------------------------------------------------- backlight
class Backlight:
    def __init__(self, root: Path = BACKLIGHT_SYS, enabled: bool = True):
        self.root = root
        self.enabled = enabled   # False in mock mode: track the state, touch nothing
        self.on = True
        self.error: str | None = None

    def devices(self) -> list[Path]:
        try:
            return sorted(p for p in self.root.iterdir() if (p / "bl_power").exists())
        except OSError:
            return []

    def set(self, on: bool) -> bool:
        """Turn the backlight on/off. Returns False if no backlight could be switched
        (the UI's black overlay still hides the screen)."""
        self.on = on
        if not self.enabled:
            return False
        devs = self.devices()
        if not devs:
            self.error = "no backlight found" if sys.platform.startswith("linux") else None
            return False
        ok = False
        for d in devs:
            try:
                (d / "bl_power").write_text("0" if on else "4")   # FB_BLANK_UNBLANK / FB_BLANK_POWERDOWN
                ok = True
            except OSError as exc:
                self.error = f"can't switch {d.name}: {exc.strerror} (rerun deploy/install.sh)"
        if ok:
            self.error = None
        return ok


# ---------------------------------------------------------------- button
def find_button(keycode: int = KEY_PROG1, sys_root: Path = INPUT_SYS) -> Path | None:
    """The /dev/input/eventN that can send `keycode` (the gpio-key overlay's device)."""
    bits = struct.calcsize("l") * 8
    try:
        nodes = sorted(sys_root.glob("event*"), key=lambda p: int(p.name[5:] or 0))
    except OSError:
        return None
    for node in nodes:
        try:
            words = (node / "device" / "capabilities" / "key").read_text().split()
        except OSError:
            continue
        mask = 0
        for w in words:   # most significant word first
            mask = (mask << bits) | int(w, 16)
        if mask >> keycode & 1:
            return Path("/dev/input") / node.name
    return None


class Button:
    """Turns key down/up events into short presses and holds."""

    def __init__(self, on_short: Callable[[], Awaitable[None]], on_hold: Callable[[], Awaitable[None]],
                 on_holding: Callable[[bool, float], Awaitable[None]], hold_seconds: Callable[[], float]):
        self.on_short, self.on_hold, self.on_holding, self.hold_seconds = on_short, on_hold, on_holding, hold_seconds
        self.device: Path | None = None
        self.down_at: float | None = None
        self._hold_task: asyncio.Task | None = None
        self._reader: asyncio.Task | None = None
        self.short_max = 1.0   # longer than this but shorter than the hold = changed your mind

    # -- event logic (also driven by tests and /api/button)
    async def press(self) -> None:
        if self.down_at is not None:
            return
        self.down_at = time.monotonic()
        self._hold_task = asyncio.create_task(self._hold())

    async def release(self) -> None:
        if self.down_at is None:
            return
        held = time.monotonic() - self.down_at
        self.down_at = None
        if self._hold_task and not self._hold_task.done():
            self._hold_task.cancel()
            if held < 0.03:
                return   # contact bounce
            if held <= self.short_max:
                await self.on_short()
            else:
                await self.on_holding(False, 0)

    async def _hold(self) -> None:
        await asyncio.sleep(self.short_max)
        total = max(self.short_max + 0.5, float(self.hold_seconds()))
        await self.on_holding(True, total - self.short_max)
        await asyncio.sleep(total - self.short_max)
        self.down_at = None
        await self.on_hold()

    # -- reading the real button
    def start(self) -> None:
        if not sys.platform.startswith("linux"):
            return
        self.device = find_button()
        if not self.device:
            log.info("no power button found (gpio-key overlay not loaded?)")
            return
        log.info("power button on %s", self.device)
        self._reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        loop = asyncio.get_running_loop()
        try:
            fd = os.open(self.device, os.O_RDONLY | os.O_NONBLOCK)
        except OSError as exc:
            log.warning("can't open %s: %s (is the user in the 'input' group? rerun deploy/install.sh)",
                        self.device, exc.strerror)
            self.device = None
            return
        queue: asyncio.Queue[bytes] = asyncio.Queue()

        def readable() -> None:
            with contextlib.suppress(BlockingIOError):
                while True:
                    data = os.read(fd, EVENT.size * 16)
                    if not data:
                        break
                    queue.put_nowait(data)

        loop.add_reader(fd, readable)
        try:
            while True:
                data = await queue.get()
                for off in range(0, len(data) - EVENT.size + 1, EVENT.size):
                    _s, _us, etype, code, value = EVENT.unpack_from(data, off)
                    if etype == EV_KEY and code == KEY_PROG1:
                        if value == 1:
                            await self.press()
                        elif value == 0:
                            await self.release()
        finally:
            loop.remove_reader(fd)
            os.close(fd)

    async def stop(self) -> None:
        for t in (self._reader, self._hold_task):
            if t:
                t.cancel()
