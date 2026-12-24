"""Fake hardware for development and tests.

``PIXELPORTAL_MOCK=1`` starts a fake TESmart switch on 127.0.0.1 and a fake
set of Govee strips, so the whole app runs on a laptop with no hardware.
The real drivers talk to these fakes, so mock mode exercises real code paths.
"""
from __future__ import annotations

import asyncio
import logging

from .govee import decode_segment_packet
from .tesmart import HEADER, FOOTER, CMD_QUERY, CMD_SWITCH, REPLY_STATUS

log = logging.getLogger("pixelportal.mock")


class FakeTesmartServer:
    """Speaks the TESmart hex protocol over TCP."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0, zero_based: bool = True):
        self.host, self.port, self.zero_based = host, port, zero_based
        self.active = 1
        self.received: list[bytes] = []
        self._server: asyncio.AbstractServer | None = None
        self._writers: set[asyncio.StreamWriter] = set()

    async def start(self) -> "FakeTesmartServer":
        self._server = await asyncio.start_server(self._handle, self.host, self.port)
        self.port = self._server.sockets[0].getsockname()[1]
        log.info("fake TESmart listening on %s:%s", self.host, self.port)
        return self

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            for w in list(self._writers):
                w.close()
            await self._server.wait_closed()

    def status_frame(self) -> bytes:
        value = self.active - 1 if self.zero_based else self.active
        return HEADER + bytes([REPLY_STATUS, value]) + FOOTER

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        buf = b""
        self._writers.add(writer)
        try:
            while True:
                chunk = await reader.read(64)
                if not chunk:
                    break
                buf += chunk
                while len(buf) >= 6:
                    i = buf.find(HEADER)
                    if i == -1:
                        buf = b""
                        break
                    if len(buf) - i < 6:
                        buf = buf[i:]
                        break
                    f, buf = buf[i:i + 6], buf[i + 6:]
                    if f[5:6] != FOOTER:
                        continue
                    self.received.append(f)
                    cmd, val = f[3], f[4]
                    log.info("fake TESmart got %s", f.hex(" "))
                    if cmd == CMD_SWITCH and 1 <= val <= 8:
                        self.active = val
                    elif cmd == CMD_QUERY:
                        writer.write(self.status_frame())
                        await writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()


class FakeSwitchPage:
    """A small stand-in for the switch's own web page."""
    PAGE = (b"<!doctype html><title>Fake switch</title><link rel=stylesheet href=/style.css><h1>Fake TESmart</h1>"
            b"<form method=post action=/save>IP address <input name=ip value=192.168.1.10> <button>Save</button></form>"
            + b"<p>Mock page line</p>" * 60)

    def __init__(self) -> None:
        self.port = 0
        self.requests: list[bytes] = []
        self._server: asyncio.AbstractServer | None = None

    async def start(self) -> "FakeSwitchPage":
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def stop(self) -> None:
        if self._server:
            self._server.close()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            length = next((int(x.split(b":")[1]) for x in head.lower().split(b"\r\n") if x.startswith(b"content-length:")), 0)
            self.requests.append(head + await reader.readexactly(length))
            path = head.split(b" ")[1]
            if path == b"/save":
                writer.write(b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1/saved\r\nContent-Length: 0\r\n\r\n")
            else:
                kind, body = (b"text/css", b"body{font:20px sans-serif;background:#eef}") if path == b"/style.css" else (b"text/html", self.PAGE)
                writer.write(b"HTTP/1.1 200 OK\r\nX-Frame-Options: DENY\r\nContent-Type: %s\r\nContent-Length: %d\r\n\r\n" % (kind, len(body)) + body)
            await writer.drain()
        except (OSError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()


class MockGovee:
    """Drop-in for GoveeLan that records commands instead of sending UDP."""

    def __init__(self, count: int = 8):
        self.devices = [
            {"id": f"MOCK:{i + 1:02d}", "ip": f"10.0.0.{100 + i}", "sku": "H61A0", "name": f"Mock strip {i + 1}"}
            for i in range(count)
        ]
        self.log: list[tuple[str, str, dict]] = []
        self.state: dict[str, dict] = {}

    async def discover(self, timeout: float = 2.0) -> list[dict]:
        await asyncio.sleep(0.2)
        return list(self.devices)

    async def send(self, ip: str, cmd: str, data: dict) -> None:
        self.log.append((ip, cmd, data))
        self.log[:] = self.log[-200:]
        st = self.state.setdefault(ip, {})
        if cmd == "turn":
            st["on"] = bool(data.get("value"))
        elif cmd == "brightness":
            st["brightness"] = data.get("value")
        elif cmd == "colorwc":
            c = data.get("color", {})
            st["color"] = "#{:02x}{:02x}{:02x}".format(c.get("r", 0), c.get("g", 0), c.get("b", 0))
            st["on"] = True
            st.pop("segments", None)
        elif cmd == "ptReal":
            segs = st.setdefault("segments", {})
            for b64 in data.get("command", []):
                decoded = decode_segment_packet(b64)
                if decoded:
                    color, nums = decoded
                    for n in nums:
                        segs[n] = color

    async def close(self) -> None:
        pass
