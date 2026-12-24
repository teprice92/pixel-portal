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
    """Speaks the TESmart hex protocol over TCP, the way real switches do: the last byte of a reply isn't the
    documented EE, replies come in two pieces, and choosing an input is answered too."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0, zero_based: bool = True):
        self.host, self.port, self.zero_based = host, port, zero_based
        self.active = 1
        self.stuck = False       # takes connections but never answers, like a switch holding a dead one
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
        return HEADER + bytes([REPLY_STATUS, value, 0x16 + value])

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
                    if cmd in (CMD_SWITCH, CMD_QUERY) and not self.stuck:
                        reply = self.status_frame()
                        writer.write(reply[:4])
                        await writer.drain()
                        await asyncio.sleep(0.02)
                        writer.write(reply[4:])
                        await writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            self._writers.discard(writer)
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
