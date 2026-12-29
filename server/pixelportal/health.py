"""Settings → System → Health: is the Pi (or something it talks to) the reason things feel slow?

Each check gives {"id", "label", "value", "state", "advice"}; state is ok | warn | bad | unknown.
A check that can't be done on this machine says "unknown" and never fails the page.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Callable

GB = 1024 ** 3
SUPPLY = "Use the official Raspberry Pi power supply (5 V, 2.5 A or more) with a short, thick cable, and nothing extra on its USB ports."


def item(id_: str, label: str, value: str, state: str = "ok", advice: str = "") -> dict:
    return {"id": id_, "label": label, "value": value, "state": state, "advice": "" if state == "ok" else advice}


def ago(seconds: float) -> str:
    m = int(seconds // 60)
    if m < 60:
        return f"{m} min"
    if m < 48 * 60:
        return f"{m // 60} h {m % 60} min"
    return f"{m // 1440} days"


def power(answer: str | None) -> dict:
    """From ``vcgencmd get_throttled``: bits 0-3 are happening now, 16-19 have happened since the Pi started."""
    try:
        bits = int(str(answer).split("=")[-1].strip(), 16)
    except ValueError:
        return item("power", "Power supply", "Can't tell on this machine", "unknown")
    if bits & 1:
        return item("power", "Power supply", "Too weak right now", "bad", "The Pi slows itself down or restarts when this happens. " + SUPPLY)
    if bits & 1 << 16:
        return item("power", "Power supply", "Was too weak since the Pi started", "warn", SUPPLY)
    return item("power", "Power supply", "Good")


def temperature(root: Path) -> dict:
    try:
        c = int((root / "sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except (OSError, ValueError):
        return item("temp", "Temperature", "Can't tell on this machine", "unknown")
    value = f"{c:.0f} °C ({c * 9 / 5 + 32:.0f} °F)"
    if c >= 80:
        return item("temp", "Temperature", value, "bad", "Hot enough that the Pi slows itself down. Give the case more air, or add a heatsink.")
    if c >= 70:
        return item("temp", "Temperature", value, "warn", "Getting hot. Check that the case's vents aren't covered.")
    return item("temp", "Temperature", value)


def memory(root: Path) -> dict:
    try:
        info = {k: int(v.split()[0]) for k, v in (line.split(":", 1) for line in (root / "proc/meminfo").read_text().splitlines() if ":" in line)}
        total, free = info["MemTotal"], info["MemAvailable"]
    except (OSError, ValueError, KeyError, IndexError):
        return item("memory", "Memory", "Can't tell on this machine", "unknown")
    pct = 100 * free / max(1, total)
    state = "bad" if pct < 7 else "warn" if pct < 15 else "ok"
    return item("memory", "Memory", f"{free // 1024} of {total // 1024} MB free", state, "Nearly full, which makes everything slow. Reboot the Pi.")


def processor(root: Path, cores: int | None = None) -> dict:
    try:
        load = float((root / "proc/loadavg").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return item("cpu", "Processor", "Can't tell on this machine", "unknown")
    pct = round(100 * load / (cores or os.cpu_count() or 1))
    return item("cpu", "Processor", f"{min(pct, 100)}% busy in the last minute", "warn" if pct > 120 else "ok",
                "More work than it can keep up with. Settings → Display → Effects → Lite helps; so does rebooting.")


def storage(folder: Path) -> dict:
    try:
        d = shutil.disk_usage(folder)
        read_only = hasattr(os, "statvfs") and bool(os.statvfs(folder).f_flag & getattr(os, "ST_RDONLY", 1))
    except OSError:
        return item("disk", "SD card", "Can't tell on this machine", "unknown")
    if read_only:
        return item("disk", "SD card", "Can't be written to", "bad",
                    "Settings won't be saved. The card may be failing: save a backup from your phone, reboot, and replace the card if it happens again.")
    value = f"{d.free / GB:.1f} of {d.total / GB:.0f} GB free"
    state = "bad" if d.free < .3 * GB else "warn" if d.free < GB else "ok"
    return item("disk", "SD card", value, state, "Nearly full, so updates may fail. Remove files you don't need from the Pi.")


def wifi(signal: int | None, connected: bool, has_network: bool) -> dict:
    if not connected:
        return item("wifi", "Wi-Fi", "Not used (network cable)") if has_network else \
            item("wifi", "Wi-Fi", "Not connected", "bad", "Lights, Alexa, the TV and phones need it. See Settings → Wi-Fi.")
    if signal is None:
        return item("wifi", "Wi-Fi", "Connected, strength unknown")
    state = "bad" if signal < 30 else "warn" if signal < 50 else "ok"
    word = {"ok": "Good", "warn": "Weak", "bad": "Very weak"}[state]
    return item("wifi", "Wi-Fi", f"{word}, {signal}%", state,
                "Lights, Alexa and the TV may react late or not at all. Move the router or the stand closer, or add a Wi-Fi repeater.")


def clock(synced: str | None) -> dict:
    if synced == "yes":
        return item("clock", "Clock", "Set from the internet")
    if synced == "no":
        return item("clock", "Clock", "Not checked with the internet yet", "warn",
                    "The Pi forgets the time when it's unplugged, so night mode may start at the wrong time until it's online.")
    return item("clock", "Clock", "Can't tell on this machine", "unknown")


def checked(id_: str, label: str, check: Callable[[], dict]) -> dict:
    """The check's answer, or "unknown" if it breaks on something odd."""
    try:
        return check()
    except Exception:  # noqa: BLE001 - the page must open when things are broken: that's what it's for
        return item(id_, label, "Couldn't check", "unknown")


def summary(items: list[dict]) -> str:
    n = sum(i["state"] in ("warn", "bad") for i in items)
    return "Everything looks good." if not n else f"{n} thing{'s' if n > 1 else ''} to look at."
