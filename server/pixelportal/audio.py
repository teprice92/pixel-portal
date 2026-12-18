"""The Pi's own output volume (whatever the TV/speaker hears), for Settings → System.

Raspberry Pi OS Bookworm routes sound through PipeWire (``wpctl``); older or Lite images use
plain ALSA (``amixer``). Both are tried. The app runs as a system service, outside the desktop
session that owns PipeWire, so ``XDG_RUNTIME_DIR`` is pointed at that session's folder.
Every function returns a dict with ``ok`` and never raises.
"""
from __future__ import annotations

import asyncio
import os
import re
import sys

SINK = "@DEFAULT_AUDIO_SINK@"
ALSA_CONTROLS = ("Master", "PCM", "Headphone", "HDMI", "Speaker", "Digital")


class Volume:
    def __init__(self, fake: bool = False):
        self.fake = fake or not sys.platform.startswith("linux")   # mock mode / dev box: pretend
        self._fake = {"volume": 60, "muted": False}
        self.backend: str | None = None   # "pipewire" | "alsa" once found
        self.control: str | None = None   # ALSA mixer control in use

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _env() -> dict:
        env = dict(os.environ)
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        return env

    async def _run(self, *cmd: str) -> tuple[int, str]:
        try:
            proc = await asyncio.create_subprocess_exec(*cmd, env=self._env(), stdout=asyncio.subprocess.PIPE,
                                                        stderr=asyncio.subprocess.STDOUT)
        except FileNotFoundError:
            return 127, f"{cmd[0]} not installed"
        except OSError as exc:
            return 126, str(exc)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), 5)
        except asyncio.TimeoutError:
            proc.kill()
            return 124, f"{cmd[0]} timed out"
        return proc.returncode or 0, out.decode(errors="replace")

    async def _pipewire(self) -> dict | None:
        code, out = await self._run("wpctl", "get-volume", SINK)
        m = re.search(r"Volume:\s*([\d.]+)", out) if code == 0 else None
        if not m:
            return None
        return {"volume": round(float(m.group(1)) * 100), "muted": "MUTED" in out}

    async def _alsa(self) -> dict | None:
        names = [self.control] if self.control else list(ALSA_CONTROLS)
        code, out = await self._run("amixer", "scontrols")
        if code == 0:   # use what the card actually has, preferred names first
            have = re.findall(r"'([^']+)'", out)
            names = [n for n in names if n in have] + [n for n in have if n not in names]
        for name in names:
            code, out = await self._run("amixer", "-M", "get", name)
            m = re.search(r"\[(\d+)%\]", out) if code == 0 else None
            if m:
                self.control = name
                return {"volume": int(m.group(1)), "muted": "[off]" in out}
        return None

    # ------------------------------------------------------------------ API
    async def get(self) -> dict:
        if self.fake:
            return {"ok": True, "backend": "mock", **self._fake}
        for backend, probe in (("pipewire", self._pipewire), ("alsa", self._alsa)):
            if self.backend in (None, backend):
                got = await probe()
                if got:
                    self.backend = backend
                    return {"ok": True, "backend": backend, **got}
        self.backend = None
        return {"ok": False, "message": "No volume control found (no PipeWire or ALSA mixer). "
                                        "Is a speaker or HDMI audio connected?"}

    async def set(self, volume: int | None = None, muted: bool | None = None) -> dict:
        if volume is not None:
            volume = max(0, min(100, int(volume)))
        if self.fake:
            if volume is not None:
                self._fake["volume"] = volume
            if muted is not None:
                self._fake["muted"] = bool(muted)
            return await self.get()
        if not self.backend:
            state = await self.get()
            if not state["ok"]:
                return state
        if self.backend == "pipewire":
            if volume is not None:
                await self._run("wpctl", "set-volume", "-l", "1.0", SINK, f"{volume / 100:.2f}")
            if muted is not None:
                await self._run("wpctl", "set-mute", SINK, "1" if muted else "0")
        else:
            if volume is not None:
                await self._run("amixer", "-M", "-q", "sset", self.control, f"{volume}%")
            if muted is not None:
                await self._run("amixer", "-q", "sset", self.control, "mute" if muted else "unmute")
        return await self.get()
