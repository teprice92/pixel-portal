"""Fake hardware for development and tests.

``PIXELPORTAL_MOCK=1`` starts a fake TESmart switch on 127.0.0.1 and a fake
set of Govee strips, so the whole app runs on a laptop with no hardware.
The real drivers talk to these fakes, so mock mode exercises real code paths.
"""
from __future__ import annotations

import asyncio
import contextlib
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
        self.picture = "normal"
        self.takes = "direct"           # how it lets its picture mode be changed: direct | alert | never
        self.allowed: set[str] = set()  # keys that came with permission for that
        self._alert: dict | None = None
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
                        if "READ_SETTINGS" in p["manifest"]["permissions"]:
                            self.allowed.add(self.key)
                    await reply("registered", {"client-key": self.key})
                    continue
                uri = m["uri"].removeprefix("ssap://")
                self.asked.append(uri)
                out: dict = {"returnValue": True}
                if uri.endswith("getPowerState"):
                    out["state"] = self.state
                elif uri.endswith("turnOnScreen"):
                    self.state = "Active"
                elif uri == "system/turnOff":
                    self.state = "Active Standby"
                elif uri.endswith("getForegroundAppInfo"):
                    out["appId"] = self.showing
                elif uri.startswith(("settings/", "system.notifications/")) and self.key not in self.allowed:
                    await reply("error", error="401 insufficient permissions")
                    continue
                elif uri == "settings/getSystemSettings":
                    out["settings"] = {"pictureMode": self.picture}
                elif uri == "settings/setSystemSettings" and self.takes == "direct":
                    self.picture = m["payload"]["settings"]["pictureMode"]
                elif uri == "system.notifications/createAlert":
                    self._alert, out["alertId"] = m["payload"]["onclose"]["params"], "alert-1"
                elif uri == "system.notifications/closeAlert":
                    if self.takes == "alert":
                        self.picture = self._alert["settings"]["pictureMode"]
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


class FakeMorph:
    """A Morph 4K on localhost: digest login, buttons, presets, and the SD card list over a websocket."""
    FILES = {"/sdcard/presets": [("N64.ini", False), ("Saturn RGB.ini", False), ("Auto", True), ("CRT looks", True), ("notes.txt", False)],
             "/sdcard/presets/CRT looks": [("PVM.ini", False)]}

    def __init__(self) -> None:
        self.port = self.ws_port = 0
        self.user, self.password = "morph4k", ""
        self.loaded = "/sdcard/presets/Auto/default.ini"
        self.pressed: list[str] = []
        self.applied: list[str] = []
        self.tickets = True             # False = older firmware
        self.forget_next = False        # drops the next preset, as when the picture changes underneath it
        self._servers: list = []

    async def start(self) -> "FakeMorph":
        from websockets import serve
        web = await asyncio.start_server(self._http, "127.0.0.1", 0)
        ws = await serve(self._ws, "127.0.0.1", 0, subprotocols=["morph4k"])
        self.port = web.sockets[0].getsockname()[1]
        self.ws_port = next(iter(ws.sockets)).getsockname()[1]
        self._servers = [web, ws]
        return self

    async def stop(self) -> None:
        for s in self._servers:
            s.close()

    def client(self, Morph):
        fake = self

        class Local(Morph):
            port, ws_port = fake.port, fake.ws_port

            def __init__(self, settings: dict):
                super().__init__({**settings, "host": "127.0.0.1"})
                self.settle = 0.05
        return Local

    def _login_ok(self, method: str, header: str) -> bool:
        import hashlib
        import re
        p = {k: a or b for k, a, b in re.findall(r'(\w+)=(?:"([^"]*)"|([^\s,]+))', header)}

        def md5(x: str) -> str:
            return hashlib.md5(x.encode()).hexdigest()
        want = md5(":".join([md5(f"{self.user}:Morph:{self.password}"), p.get("nonce", ""), p.get("nc", ""),
                             p.get("cnonce", ""), "auth", md5(f"{method}:{p.get('uri', '')}")]))
        return p.get("username") == self.user and p.get("response") == want

    async def _http(self, reader, writer) -> None:
        import json
        import urllib.parse
        with contextlib.suppress(OSError, asyncio.IncompleteReadError):
            lines = (await reader.readuntil(b"\r\n\r\n")).decode().split("\r\n")
            method, path, _ = lines[0].split(" ")
            login = next((x.split(":", 1)[1] for x in lines if x.lower().startswith("authorization:")), "")
            path = urllib.parse.unquote(path)
            code, body = 200, "OK"
            if not self._login_ok(method, login):
                code, body = 401, "login"
            elif path.startswith("/btn/"):
                self.pressed.append(path[5:])
            elif path == "/loaded_preset":
                body = self.loaded
            elif path == "/firmware-info":
                body = json.dumps({"driver_id": "morph4k", "standby_mode": False, "firmware": {"version": "fx-framework 4.1.8"}})
            elif path == "/ws/ticket" and self.tickets:
                body = "ab" * 16
            elif path.startswith("/preset-apply/"):
                preset = path.removeprefix("/preset-apply")
                folder, _, name = preset.rpartition("/")
                self.applied.append(preset)
                if preset == "/-":
                    self.loaded = "/sdcard/presets/Auto/default.ini"
                    body = "OK: " + self.loaded
                elif (name, False) not in self.FILES.get(folder, []):
                    body = "ERROR_APPLYING_PRESET_FILE_ERROR"
                elif self.forget_next:
                    self.forget_next = False
                else:
                    self.loaded = preset
            else:
                code, body = 404, "not found"
            extra = 'WWW-Authenticate: Digest realm="Morph", nonce="n1", qop="auth", algorithm=MD5\r\n' if code == 401 else ""
            writer.write(f"HTTP/1.1 {code} X\r\n{extra}Content-Length: {len(body.encode())}\r\nConnection: close\r\n\r\n{body}".encode())
            await writer.drain()
        writer.close()

    async def _ws(self, ws) -> None:
        import json
        async for msg in ws:
            if msg == "start_sdcard":
                await ws.send("1")
            elif msg.startswith("sdcard="):
                folder = json.loads(msg[7:])["v"][0]
                await ws.send(json.dumps({"e": [{"n": f"/{n}", "d": d} for n, d in self.FILES.get(folder, [])], "r": folder}))


class FakeTink:
    """A RetroTINK 4K's serial port. Also stands in for the port object itself."""

    def __init__(self) -> None:
        self.baud = 2_000_000
        self.on, self.plugged = True, True
        self.boot_reads = 0             # how many "ver" it misses while starting
        self.heard: list[str] = []
        self._out = b""

    def client(self, RetroTink):
        fake = self

        class Local(RetroTink):
            @staticmethod
            def ports() -> list[str]:
                return ["/dev/fake-tink"] if fake.plugged else []

            @staticmethod
            def _open(path: str, baud: int):
                if not fake.plugged:
                    raise OSError("No such file")
                fake._speed, fake._out = baud, b""
                return fake
        return Local

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        pass

    def reset_input_buffer(self) -> None:
        self._out = b""

    def flush(self) -> None:
        pass

    def write(self, data: bytes) -> None:
        if self._speed != self.baud:
            return                      # wrong speed: just noise
        line = data.decode().strip()
        self.heard.append(line)
        if self.baud == 115_200:
            return                      # older firmware doesn't answer
        if not self.on:
            if line == "pwr on":
                self.on, self.boot_reads = True, 1
                self._out = b"[COM] Power On Requested\r\n"
        elif self.boot_reads:
            self.boot_reads -= 1
        elif line == "ver":
            self._out = b"[COM] RT4K FW Version: 1.75\r\n"
        elif line.startswith("remote "):
            self._out = f"[COM] Serial Remote: {line[7:]}\r\n".encode()
        else:
            self._out = f"[COM] Bad Command: {line}\r\n".encode()

    def read(self, _n: int) -> bytes:
        import time
        out, self._out = self._out, b""
        if not out:
            time.sleep(0.01)
        return out


class FakeNmcli:
    """Stands in for the nmcli program: a few networks nearby, and saved ones in memory."""

    def __init__(self) -> None:
        self.on, self.allowed = True, True
        self.air = [("Arcade", 82, "WPA2", "insert-coin"), ("Arcade", 45, "WPA2", "insert-coin"), ("Café: Free\\Wi-Fi", 61, "", None),
                    ("Upstairs", 38, "WPA1 WPA2", "p@ss w0rd!#"), ("Office", 55, "WPA2 802.1X", "x")]
        self.saved = {"00000000-0000-4000-8000-000000000001": {"ssid": "Arcade", "psk": "insert-coin", "auto": "yes"}}
        self.active: str | None = "00000000-0000-4000-8000-000000000001"
        self.calls: list[list[str]] = []

    async def exec(self, cmd: list[str], stdin: str, timeout: float) -> tuple[int, str, str]:
        self.calls.append(cmd)
        await asyncio.sleep(0.02)
        if not self.allowed and cmd[0] != "sudo" and ("add" in cmd or "up" in cmd):
            return 1, "", "Error: Failed to add connection: Insufficient privileges"
        a = cmd[cmd.index("nmcli") + 1:]

        def esc(s: str) -> str:
            return s.replace("\\", "\\\\").replace(":", "\\:")

        def after(key: str) -> str:
            return a[a.index(key) + 1]
        if a[:2] == ["radio", "wifi"]:
            self.on = self.on or a[-1] == "on"
            return 0, "enabled\n" if self.on else "disabled\n", ""
        if a[-1] == "device":
            return 0, f"eth0:ethernet:connected\nwlan0:wifi:{'connected' if self.active else 'disconnected'}\nlo:loopback:unmanaged\n", ""
        if "IN-USE,SIGNAL" in a:
            return 0, " :45\n*:82\n", ""
        if "wifi" in a and "list" in a:
            return 0, "".join(f" :{esc(s)}:{q}:{sec}\n" for s, q, sec, _ in self.air) + " ::30:WPA2\n", ""
        if "GENERAL.STATE" in a:
            return 0, "30 (disconnected)\n", ""
        if a[-2:] == ["connection", "show"]:
            return 0, "9f0d9f0d-0000-4000-8000-00000000000e:802-3-ethernet:yes\n" + "".join(
                f"{u}:802-11-wireless:{'yes' if u == self.active else 'no'}\n" for u in self.saved), ""
        if "add" in a:
            self.saved[after("connection.uuid")] = {"ssid": after("ssid"), "psk": None, "auto": "no"}
            return 0, "", ""
        con = self.saved.get(after("uuid"))
        if con is None:
            return 10, "", "Error: unknown connection"
        if "edit" in a:
            con["psk"] = stdin.split("\n")[0].removeprefix("set 802-11-wireless-security.psk ")
        elif "modify" in a:
            con["auto"] = a[-1]
        elif "delete" in a:
            del self.saved[after("uuid")]
            if self.active == after("uuid"):
                self.active = None
        elif "show" in a:
            return 0, (con["ssid"] if "802-11-wireless.ssid" in a else con["psk"] or "") + "\n", ""
        elif "up" in a:
            self.active = None
            await asyncio.sleep(0.3)
            real = next((n for n in self.air if n[0] == con["ssid"]), None)
            if real is None:
                return 4, "", "Error: Connection activation failed: The Wi-Fi network could not be found"
            if real[3] != con["psk"]:
                return 4, "", "Error: Connection activation failed: Secrets were required, but not provided"
            self.active = after("uuid")
        return 0, "", ""
