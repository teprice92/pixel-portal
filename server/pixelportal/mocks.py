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


class FakeLgTv:
    """An LG webOS TV on localhost: pairing question, power states, inputs, and waking up."""
    INPUTS = [{"id": f"HDMI_{n}", "label": f"HDMI {n}", "appId": f"com.webos.app.hdmi{n}"} for n in (1, 2, 3)]

    def __init__(self) -> None:
        self.port = 0
        self.state = "Active"           # getPowerState's answer; None = off and not listening at all
        self.showing = "com.webos.app.home"
        self.answer = "yes"             # what someone picks on the TV: yes | no
        self.key = "fake-key"
        self.newer = False              # newer firmware refuses the signed registration
        self.refusals = 0               # registrations to refuse, like a TV that's still starting
        self.home_after_start = 0       # input changes it ignores after starting (it opens its home screen)
        self.wakes = 0
        self.prompts = 0
        self.asked: list[str] = []
        self._server = None

    async def start(self, tls=None) -> "FakeLgTv":
        from websockets import serve
        self._server = await serve(self._handle, "127.0.0.1", self.port, ssl=tls)
        self.port = next(iter(self._server.sockets)).getsockname()[1]
        return self

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    def attach(self, control) -> None:
        """Point a TvControl at this TV instead of the network."""
        LgWebOs = control._brand()
        fake = self

        class Local(LgWebOs):
            wss_port = 1                # nothing there: falls back to the plain port, like an older TV

            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self.ws_port = fake.port

            @staticmethod
            async def discover(timeout: float = 0) -> list[dict]:
                return [{"host": "127.0.0.1", "brand": "webos", "name": "Fake LG TV"}] if fake.state else []

        control._brand = lambda name=None: Local

        async def discover():
            return await Local.discover()
        control.discover = discover

        async def wake(host, macs):
            await fake.wake()
        control.wake = wake

    async def turn_off(self) -> None:
        self.state = None
        await self.stop()

    async def wake(self) -> None:
        self.wakes += 1
        if self.state is None:
            self.state, self.showing = "Active", "com.webos.app.home"
            await self.start()
        elif self.state != "Active":
            self.state = "Active"

    async def _handle(self, ws) -> None:
        import json
        try:
            async for raw in ws:
                m = json.loads(raw)

                async def reply(kind: str, payload: dict | None = None, **extra) -> None:
                    await ws.send(json.dumps({"type": kind, "id": m.get("id"), "payload": payload or {}, **extra}))

                if m["type"] == "register":
                    p = m["payload"]
                    if self.refusals or (self.newer and "signatures" in p["manifest"]):
                        self.refusals = max(0, self.refusals - 1)
                        await reply("error", error="403 cancelled")
                        continue
                    if p.get("client-key") != self.key:
                        self.prompts += 1
                        await reply("response", {"pairingType": "PROMPT", "returnValue": True})
                        await asyncio.sleep(0.2)
                        if self.answer != "yes":
                            await reply("error", error="403 User denied access")
                            continue
                    await reply("registered", {"client-key": self.key})
                    continue
                uri = m["uri"].removeprefix("ssap://")
                self.asked.append(uri)
                out: dict = {"returnValue": True}
                if uri.endswith("getPowerState"):
                    out["state"] = self.state
                elif uri.endswith("turnOnScreen"):
                    self.state = "Active"
                elif uri.endswith("getForegroundAppInfo"):
                    out["appId"] = self.showing
                elif uri == "tv/getExternalInputList":
                    out["devices"] = self.INPUTS
                elif uri == "system/getSystemInfo":
                    out["modelName"] = "FAKE55"
                elif uri.endswith("connectionmanager/getinfo"):
                    out |= {"wiredInfo": {"macAddress": "AA:BB:CC:00:11:22"}, "wifiInfo": {"macAddress": "aabbcc001123"}}
                elif uri == "tv/switchInput":
                    if self.home_after_start:
                        self.home_after_start -= 1
                    else:
                        self.showing = next(i["appId"] for i in self.INPUTS if i["id"] == m["payload"]["inputId"])
                else:
                    await reply("error", error="404 no such service or method")
                    continue
                await reply("response", out)
        except Exception as exc:  # noqa: BLE001 - the app hung up
            log.debug("fake tv: %r", exc)
