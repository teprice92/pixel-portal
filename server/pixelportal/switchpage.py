"""The HDMI switch's own web page, passed through the Pi, and a plain-words check of why it won't answer.

The switch usually sits on a private cable to the Pi (deploy/switch-lan.sh), so no phone or computer can
open its page. ``SwitchPage`` listens on the hub's port + 1 and forwards to the switch's port 80, and
nowhere else. It gets its own port (not a path) because such pages link to things like ``/style.css``.
It only runs after someone asks for it, and closes itself when it hasn't been used for a while.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import sys
import time
from typing import Callable

from .alexa import local_ip

log = logging.getLogger("pixelportal.switchpage")

WEB_PORT = 80
IDLE_SECONDS = 30 * 60
AT_ONCE = 3                # small devices only take a few connections at a time
MAX_HEAD = 64 * 1024


def request_head(head: bytes, host: str) -> bytes:
    """The browser's request, readdressed to the switch, one request per connection."""
    first, *lines = head.decode("latin-1").rstrip("\r\n").split("\r\n")
    names = [line.split(":", 1)[0].strip().lower() for line in lines]
    here = next((line.split(":", 1)[1].strip() for n, line in zip(names, lines) if n == "host"), "")
    upgrade = "upgrade" in names
    out = [first, f"Host: {host}"]
    for name, line in zip(names, lines):
        if name == "host" or (name in ("connection", "keep-alive") and not upgrade):
            continue
        if name in ("origin", "referer") and here:
            line = line.replace(f"http://{here}", f"http://{host}")
        out.append(line)
    if not upgrade:
        out.append("Connection: close")
    return ("\r\n".join(out) + "\r\n\r\n").encode("latin-1")


def response_head(head: bytes, host: str) -> bytes:
    """The switch's answer: redirects to its own address stay here, and it may be shown inside the app."""
    first, *lines = head.decode("latin-1").rstrip("\r\n").split("\r\n")
    upgrade = " 101" in first
    out = [first]
    for line in lines:
        name = line.split(":", 1)[0].strip().lower()
        if name in ("x-frame-options", "content-security-policy") or (name in ("connection", "keep-alive") and not upgrade):
            continue
        if name == "location":
            line = re.sub(rf"(?i)(location:\s*)http://{re.escape(host)}(:\d+)?(?=/|$)", r"\1", line)
            if line.split(":", 1)[1].strip() == "":
                line = "Location: /"
        out.append(line)
    if not upgrade:
        out.append("Connection: close")
    return ("\r\n".join(out) + "\r\n\r\n").encode("latin-1")


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, used: Callable[[], None]) -> None:
    while data := await reader.read(16384):
        used()
        writer.write(data)
        await writer.drain()


class SwitchPage:
    def __init__(self, host: Callable[[], str], port: int):
        self.host = host                  # looked up for every request: it can change in Settings
        self.port = port
        self.web_port = WEB_PORT          # the mock uses another one
        self._server: asyncio.AbstractServer | None = None
        self._idle: asyncio.Task | None = None
        self._used = 0.0
        self._slots = asyncio.Semaphore(AT_ONCE)

    @property
    def running(self) -> bool:
        return self._server is not None

    def _touch(self) -> None:
        self._used = time.monotonic()

    async def start(self) -> None:
        self._touch()
        if self._server:
            return
        self._server = await asyncio.start_server(self._handle, "0.0.0.0", self.port, limit=MAX_HEAD)
        self._idle = asyncio.create_task(self._close_when_idle())
        log.info("switch page open on port %d", self.port)

    async def stop(self) -> None:
        if self._idle and self._idle is not asyncio.current_task():
            self._idle.cancel()
        self._idle = None
        server, self._server = self._server, None
        if server:
            server.close()
            log.info("switch page closed")

    async def _close_when_idle(self) -> None:
        while (left := self._used + IDLE_SECONDS - time.monotonic()) > 0:
            await asyncio.sleep(left)
        await self.stop()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        up: asyncio.StreamWriter | None = None
        self._touch()
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 30)
            host = self.host()
            async with self._slots:
                up_reader, up = await asyncio.wait_for(asyncio.open_connection(host, self.web_port, limit=MAX_HEAD), 5)
                up.write(request_head(head, host))
                await up.drain()
                sending = asyncio.create_task(_pipe(reader, up, self._touch))
                answering = asyncio.create_task(self._answer(up_reader, writer, host))
                try:
                    # finished when the switch has answered, or the browser went away
                    await asyncio.wait({sending, answering}, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for t in (sending, answering):
                        t.cancel()
                    await asyncio.gather(sending, answering, return_exceptions=True)
        except (OSError, asyncio.TimeoutError) as exc:
            log.info("switch page: %s", exc or type(exc).__name__)
            body = b"The HDMI switch didn't answer. Check that it's on, then reload this page."
            with contextlib.suppress(OSError):
                writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain\r\nConnection: close\r\n"
                             b"Content-Length: %d\r\n\r\n" % len(body) + body)
                await writer.drain()
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass                          # browser opened a connection and didn't use it
        finally:
            for w in (up, writer):
                if w:
                    w.close()

    async def _answer(self, up: asyncio.StreamReader, writer: asyncio.StreamWriter, host: str) -> None:
        try:
            writer.write(response_head(await up.readuntil(b"\r\n\r\n"), host))
        except asyncio.IncompleteReadError as exc:
            writer.write(exc.partial)     # an answer with no proper headers: pass it on as it is
        await _pipe(up, writer, self._touch)
        await writer.drain()


# ---- why won't it answer? ----------------------------------------------------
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


def explain(host: str, port: int, *, link: str, pings: bool, control: str, web: str) -> str:
    """What the checks mean, for the settings page."""
    via = {"eth": "the network cable", "end": "the network cable", "wla": "Wi-Fi", "wlp": "Wi-Fi"}.get(link[:3], "")
    how = f" (over {via})" if via else ""
    if control == "open":
        text = (f"The switch accepts a connection at {host}{how} but doesn't answer questions on port {port}. "
                "Turn its power off for 10 seconds and test again.")
    elif control == "refused" or web != "silent" or pings:
        text = (f"Something is at {host}{how}, but port {port} is closed. If it's the switch, turn its power off for "
                "10 seconds (it may be holding on to an old connection)")
        text += f", or look on its page for the right TCP port instead of {port}." if web == "open" else ", then test again."
    else:
        text = f"Nothing answers at {host}{how}. Check the switch's power, its network cable and its address."
    if via == "Wi-Fi":
        text += " The Pi is looking for it on Wi-Fi: if it's cabled straight to the Pi, run deploy/switch-lan.sh."
    return text


async def diagnose(host: str, port: int) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]*", host or ""):
        return f"\"{host}\" isn't an address like 192.168.1.10."
    link, control, web, (code, _) = await asyncio.gather(
        link_to(host), port_state(host, port), port_state(host, WEB_PORT),
        _run("ping", "-c", "1", "-W", "2", host))
    log.warning("switch check: %s via %s, ping %s, port %s %s, port 80 %s", host, link or "?",
                "ok" if code == 0 else "no", port, control, web)
    return explain(host, port, link=link, pings=code == 0, control=control, web=web)


def page_url(port: int) -> str | None:
    """Where a phone or computer finds the page."""
    ip = local_ip()
    return None if ip.startswith("127.") else f"http://{ip}:{port}/"
