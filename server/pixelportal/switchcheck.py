"""Why won't the HDMI switch answer? A few quick checks, explained in plain words for the settings page."""
from __future__ import annotations

import asyncio
import logging
import re
import sys

log = logging.getLogger("pixelportal.switchcheck")


async def port_state(host: str, port: int, timeout: float = 3) -> str:
    """"open", "refused" (something is there but says no) or "silent"."""
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    except ConnectionRefusedError:
        return "refused"
    except (OSError, asyncio.TimeoutError, ValueError, OverflowError):
        return "silent"
    writer.close()
    return "open"


async def _run(*cmd: str) -> tuple[int, str]:
    try:
        p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(p.communicate(), 4)
        return p.returncode or 0, out.decode(errors="replace")
    except (OSError, asyncio.TimeoutError):
        return 1, ""


async def link_to(host: str) -> str:
    """The network connection the Pi uses to reach ``host``: "eth0", "wlan0"... or "" if unknown."""
    if not sys.platform.startswith("linux"):
        return ""
    _, out = await _run("ip", "-o", "route", "get", host)
    m = re.search(r"\bdev (\S+)", out)
    return m.group(1) if m else ""


def explain(host: str, port: int, *, link: str, pings: bool, control: str) -> str:
    """What the checks mean, for the settings page."""
    via = {"eth": "the network cable", "end": "the network cable", "wla": "Wi-Fi", "wlp": "Wi-Fi"}.get(link[:3], "")
    how = f" (over {via})" if via else ""
    if control == "open":
        text = (f"The switch accepts a connection at {host}{how} but doesn't answer questions on port {port}. "
                "Try Reset connection below.")
    elif control == "refused" or pings:
        text = (f"Something is at {host}{how}, but port {port} is closed. If it's the switch, "
                "try Reset connection below.")
    else:
        text = f"Nothing answers at {host}{how}. Check the switch's power, its network cable and its address."
    if via == "Wi-Fi":
        text += " The Pi is looking for it on Wi-Fi: if it's cabled straight to the Pi, run deploy/switch-lan.sh."
    return text


async def diagnose(host: str, port: int) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]*", host or ""):
        return f"\"{host}\" isn't an address like 192.168.1.10."
    link, control, (code, _) = await asyncio.gather(
        link_to(host), port_state(host, port), _run("ping", "-c", "1", "-W", "2", host))
    log.warning("switch check: %s via %s, ping %s, port %s %s", host, link or "?",
                "ok" if code == 0 else "no", port, control)
    return explain(host, port, link=link, pings=code == 0, control=control)
