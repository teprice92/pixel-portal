"""External upscalers: load a picture preset when a console is picked, and act as their remote control.

* PixelFX Morph 4K: HTTP over the home network (docs.pixelfx.co/API-V0.html, which PixelFX calls an early
  version). Digest login. Presets are .ini files on its SD card.
* RetroTINK 4K (Pro/CE): text lines over USB serial. ``remote <button>`` acts like its remote, ``pwr on``
  wakes it. Firmware 1.75+ talks at 2,000,000 baud and answers; older firmware uses 115,200 and doesn't.

To support another one, write a class with ``check``, ``press``, ``load`` and add it to ``KINDS``.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Awaitable, Callable

from .tv import TvError, check_host

log = logging.getLogger("pixelportal.scaler")

BUTTONS = ("menu", "ok", "back", "up", "down", "left", "right")
AUTO = "-"      # Morph: go back to the preset it picks by itself


class ScalerError(Exception):
    """Something to tell the user, in plain words."""


def clean_host(host: Any) -> str:
    """An address at home, or a name like morph4k.local."""
    host = str(host or "").strip().lower()
    if re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.local", host):
        return host
    try:
        return check_host(host)
    except TvError as exc:
        raise ScalerError(str(exc)) from None


def clean_preset(path: Any) -> str | None:
    """A Morph preset: None (leave the picture alone), AUTO, or a path like /sdcard/presets/N64.ini."""
    if path in (None, "", AUTO):
        return path or None
    path = str(path)
    if not re.fullmatch(r"/sdcard/[^\x00-\x1f?#]{1,240}\.ini", path, re.I) or ".." in path.split("/"):
        raise ScalerError("That isn't a preset on the Morph's SD card.")
    return path


def clean_profile(n: Any) -> int | None:
    """A RetroTINK profile button, 1-12."""
    if n is None:
        return None
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 12:
        raise ScalerError("RetroTINK profiles go from 1 to 12.")
    return n


class Morph:
    name = "Morph"
    port, ws_port = 80, 80
    KEYS = {"menu": "o", "ok": "o", "back": "c", "up": "u", "down": "d", "left": "l", "right": "r"}

    def __init__(self, settings: dict):
        self.host, self.user, self.password = settings["host"], settings["user"], settings["password"]
        self.settle = 3.0

    def _request(self, method: str, path: str) -> str:
        base = f"http://{self.host}:{self.port}"
        logins = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        logins.add_password(None, base, self.user, self.password)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPDigestAuthHandler(logins))
        req = urllib.request.Request(base + urllib.parse.quote(path), method=method, data=b"" if method == "POST" else None)
        try:
            with opener.open(req, timeout=5) as r:
                return r.read(200_000).decode("utf-8", "replace").strip()
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                raise ScalerError("The Morph refused the login. Enter the user name and password you use for its web page.") from None
            if exc.code == 404:
                raise LookupError(path) from None
            raise ScalerError(f"The Morph answered with an error ({exc.code}).") from None
        except ValueError:      # urllib gives up on a login it keeps getting refused
            raise ScalerError("The Morph refused the login. Enter the user name and password you use for its web page.") from None
        except OSError:
            raise ScalerError(f"No Morph answers at {self.host}. Check that it's on and connected to your Wi-Fi.") from None

    async def _ask(self, method: str, path: str) -> str:
        try:
            return await asyncio.to_thread(self._request, method, path)
        except LookupError:
            raise ScalerError("The Morph doesn't know that command. Its firmware may need an update.") from None

    async def check(self) -> str:
        try:
            info = json.loads(await self._ask("GET", "/firmware-info"))
            version = str(info["firmware"]["version"]).removeprefix("fx-framework ")
        except (ValueError, KeyError, TypeError):
            raise ScalerError(f"Something answers at {self.host}, but it isn't a Morph.") from None
        if info.get("standby_mode"):
            return f"Connected. The Morph is in standby (firmware {version})."
        return f"Connected to the Morph (firmware {version})."

    async def press(self, button: str, held: bool = False) -> None:
        await self._ask("POST", f"/btn/{self.KEYS[button]}/{int(held)}")

    async def loaded(self) -> str:
        return await self._ask("GET", "/loaded_preset")

    async def load(self, preset: str) -> str:
        await self._apply(preset)
        if preset != AUTO:
            # The new console's picture can make it start over with its own settings: check once
            await asyncio.sleep(self.settle)
            if await self.loaded() != preset:
                await self._apply(preset)
        return "The Morph chose its own preset." if preset == AUTO else f"Morph preset: {preset.rsplit('/', 1)[-1][:-4]}."

    async def _apply(self, preset: str) -> None:
        reply = await self._ask("POST", "/preset-apply/-" if preset == AUTO else f"/preset-apply{preset}")
        if reply.startswith("OK"):
            return
        if preset == AUTO:
            raise ScalerError("Turn on Preset auto-load on the Morph (System → Morph Settings) to use Automatic.")
        if "FILE_ERROR" in reply:
            raise ScalerError(f"The Morph can't find {preset.rsplit('/', 1)[-1]} on its SD card. Choose this console's preset again.")
        raise ScalerError(f"The Morph couldn't load the preset ({reply[:80]}).")

    async def presets(self, folder: str = "/sdcard/presets") -> dict:
        """What's in a folder on the SD card: {"folder", "folders": [name], "files": [name]}"""
        if not re.fullmatch(r"/sdcard/presets(/[^\x00-\x1f]*)?", folder) or ".." in folder.split("/"):
            raise ScalerError("That isn't the presets folder.")
        from websockets import connect
        try:
            ticket = await asyncio.to_thread(self._request, "GET", "/ws/ticket")
        except LookupError:
            ticket = ""                 # firmware 4.1.12 and older: no ticket needed
        url = f"ws://{self.host}:{self.ws_port}/ws/api" + (f"?t={urllib.parse.quote(ticket)}" if ticket else "")
        try:
            async with asyncio.timeout(10):
                async with connect(url, subprotocols=["morph4k"], compression=None, ping_interval=None,
                                   open_timeout=5, close_timeout=1) as ws:
                    await ws.send("start_sdcard")
                    await ws.send("sdcard=" + json.dumps({"a": "list", "v": [folder]}, separators=(",", ":")))
                    try:
                        while True:
                            msg = await ws.recv()
                            if msg == "0":
                                raise ScalerError("The Morph has no SD card in it.")
                            try:
                                d = json.loads(msg)
                            except ValueError:
                                continue
                            if isinstance(d, dict) and "e" in d and d.get("r", folder) == folder:
                                break
                    finally:
                        await ws.send("stop_sdcard")
        except ScalerError:
            raise
        except Exception as exc:  # noqa: BLE001 - refused, closed or too slow
            log.info("morph preset list: %r", exc)
            raise ScalerError("The Morph didn't list its presets. Try again.") from None
        names = [(str(e.get("n", "")).strip("/"), bool(e.get("d"))) for e in d["e"] if isinstance(e, dict)]
        return {"folder": folder,
                "folders": sorted((n for n, is_dir in names if is_dir and n), key=str.lower),
                "files": sorted((n for n, is_dir in names if not is_dir and n.lower().endswith(".ini")), key=str.lower)}


class RetroTink:
    name = "RetroTINK"
    NEW, OLD = 2_000_000, 115_200
    boot_seconds = 20

    def __init__(self, settings: dict):
        self.path, self.baud = settings["serial"], self.OLD if settings["older"] else self.NEW

    @staticmethod
    def ports() -> list[str]:
        """USB serial devices, by a name that survives replugging where there is one."""
        from pathlib import Path

        from serial.tools import list_ports
        stable = {}
        by_id = Path("/dev/serial/by-id")
        if by_id.is_dir():
            stable = {str(p.resolve()): str(p) for p in by_id.iterdir()}
        return [stable.get(p.device, p.device) for p in list_ports.comports() if p.vid is not None]

    @staticmethod
    def _open(path: str, baud: int):
        import serial
        return serial.Serial(path, baud, timeout=0.05, write_timeout=2)

    def _talk(self, line: str, wait: float = 1.0) -> str:
        """Send one line; return what comes back ("" if nothing does)."""
        if not self.path:
            raise ScalerError("Connect the RetroTINK in Settings → Upscaler first.")
        try:
            with self._open(self.path, self.baud) as s:
                s.reset_input_buffer()
                s.write(f"{line}\n".encode("ascii"))
                s.flush()
                got, end = b"", time.monotonic() + wait
                while wait and time.monotonic() < end:
                    got += s.read(256)
                    if b"[COM]" in got and got.endswith(b"\n"):
                        break
                return got.decode("ascii", "replace")
        except ImportError:
            raise ScalerError("A package is missing. Update Pixel Portal again, or run deploy/install.sh.") from None
        except OSError as exc:          # pyserial's errors are OSErrors
            log.warning("retrotink: %s", exc)
            if "ermission" in str(exc):
                raise ScalerError("Pixel Portal isn't allowed to use the USB port. Run deploy/install.sh again and reboot.") from None
            raise ScalerError("The RetroTINK isn't plugged into the Pi, or its cable only carries power.") from None

    async def _say(self, line: str, wait: float = 1.0) -> str:
        return await asyncio.to_thread(self._talk, line, wait)

    async def check(self) -> str:
        if self.baud == self.OLD:
            await self._say("remote stat", 0)
            return "Sent. Older firmware doesn't answer, so look for the status screen on the TV."
        m = re.search(r"FW Version:\s*([\w.]+)", await self._say("ver"))
        if m:
            return f"Connected to the RetroTINK (firmware {m.group(1)})."
        raise ScalerError("The RetroTINK isn't answering. Turn it on and try again. "
                          "If its firmware is older than 1.75, switch that on below.")

    async def _awake(self) -> None:
        """Turn it on and wait until it listens."""
        reply = await self._say("pwr on")
        if "[COM]" not in reply:
            raise ScalerError("The RetroTINK isn't answering. Check its power and USB cable.")
        end = time.monotonic() + self.boot_seconds
        while "[COM]" not in await self._say("ver", .5):
            if time.monotonic() > end:
                raise ScalerError("The RetroTINK didn't start.")

    async def _remote(self, button: str) -> bool:
        """True if it had to be turned on first."""
        if self.baud == self.OLD:
            await self._say(f"remote {button}", 0)
            return False
        reply = await self._say(f"remote {button}", .6)
        if "[COM]" not in reply:        # asleep: it ignores everything but "pwr on"
            await self._awake()
            if button in BUTTONS:
                return True             # it was pressed to wake it
            reply = await self._say(f"remote {button}")
        if "Bad Command" in reply:
            raise ScalerError(f"The RetroTINK doesn't know \"{button}\". Its firmware may need an update.")
        return False

    async def press(self, button: str, held: bool = False) -> None:
        await self._remote(button)

    async def load(self, profile: int) -> str:
        await self._remote(f"prof{profile}")
        return f"RetroTINK profile {profile}."

    @classmethod
    async def find(cls) -> dict:
        """Look at each USB serial device: {"serial", "older"?, "message", "ok"}"""
        try:
            ports = await asyncio.to_thread(cls.ports)
        except ImportError:
            raise ScalerError("A package is missing. Update Pixel Portal again, or run deploy/install.sh.") from None
        for path in ports:
            for older in (False, True):
                me = cls({"serial": path, "older": older})
                if "FW Version" in await me._say("ver"):
                    return {"ok": True, "serial": path, "older": older, "message": "Found the RetroTINK."}
        if not ports:
            raise ScalerError("Nothing is plugged into the Pi's USB ports that looks like a RetroTINK. "
                              "Use a USB cable that carries data, not only power.")
        if len(ports) == 1:
            return {"ok": False, "serial": ports[0], "message": "Something is plugged in but it didn't answer. Turn the RetroTINK on "
                    "and try again. If its firmware is older than 1.75, switch that on below, then press Test."}
        raise ScalerError("The RetroTINK didn't answer. Turn it on and try again.")


KINDS: dict[str, Any] = {"morph": Morph, "retrotink": RetroTink}
CLEAN = {"morph": clean_preset, "retrotink": clean_profile}


class ScalerControl:
    def __init__(self, settings: Callable[[], dict], tell: Callable[[str, bool], Awaitable[None]]):
        self.settings, self.tell = settings, tell
        self.status, self.bad = "", False
        self.kinds = dict(KINDS)
        self._want: Any = None
        self._task: asyncio.Task | None = None
        self._lock = asyncio.Lock()     # one conversation at a time

    def state(self) -> dict:
        """For the screens. Never includes the password."""
        s = self.settings()
        return {**{k: s[k] for k in ("kind", "enabled", "host", "user", "serial", "older")},
                "has_password": bool(s["password"]), "status": self.status, "bad": self.bad}

    def device(self) -> Any:
        s = self.settings()
        if s["kind"] not in self.kinds:
            raise ScalerError("Choose your upscaler in Settings → Upscaler first.")
        return self.kinds[s["kind"]](s)

    async def do(self, job: Callable[[Any], Awaitable[Any]]) -> Any:
        async with self._lock:
            return await job(self.device())

    def console_picked(self, port: dict) -> None:
        """Load the console's preset in the background. Picking another one meanwhile replaces it."""
        s = self.settings()
        want = (port.get("scaler") or {}).get(s["kind"])
        self._want = want if s["enabled"] else None
        if self._want is not None and (not self._task or self._task.done()):
            self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while self._want is not None:
            want, self._want = self._want, None
            try:
                self.status, self.bad = await self.do(lambda d: d.load(want)), False
            except asyncio.CancelledError:
                raise
            except ScalerError as exc:
                self.status, self.bad = str(exc), True
            except Exception:  # noqa: BLE001 - the upscaler must never take the switch down with it
                log.exception("upscaler control failed")
                self.status, self.bad = "Something went wrong talking to the upscaler. Try again.", True
            if self.bad:
                log.warning("upscaler: %s", self.status)
            await self.tell(self.status, self.bad)

    async def stop(self) -> None:
        self._want = None
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
