"""Turn the TV on and put it on Pixel Portal's input when a console is picked (what HDMI-CEC would do).

LG webOS TVs, over the home network, no internet or LG account:

* find:   SSDP search for ``urn:lge-com:service:webos-second-screen:1`` (the TV must be on)
* talk:   JSON over a WebSocket, ``wss://tv:3001`` (self-signed) or ``ws://tv:3000`` on older TVs
* pair:   ``register`` shows a yes/no question on the TV once and returns a key to keep
* wake:   Wake-on-LAN, since an off TV doesn't listen (needs "Turn on via Wi-Fi" in the TV's settings)

* picture: ``settingsservice`` changes the picture mode. LG doesn't document it: 2024 and newer TVs take it
  directly, older ones only as the button of a message that's closed at once (from bscpylgtv, github.com/chros73/bscpylgtv)

Every job opens its own short connection, so nothing is held open or polled while you play.
Handshake details follow aiowebostv (Apache-2.0, github.com/home-assistant-libs/aiowebostv).
To support another brand, write a class with ``LgWebOs``'s methods and add it to ``BRANDS``.
"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import logging
import re
import socket
import ssl
import time
import urllib.parse
from typing import Any, Awaitable, Callable

from .alexa import SSDP_ADDR, SSDP_PORT, local_ip

log = logging.getLogger("pixelportal.tv")

SEARCH_TARGET = "urn:lge-com:service:webos-second-screen:1"
OFF_STATES = ("Power Off", "Suspend", "Active Standby")
TURNING_OFF = ("power off", "active standby", "suspend")
WAKE_HINT = ("If the TV is off, look for \"Turn on via Wi-Fi\" (or \"Mobile TV On\") in its settings and turn it on. "
             "If it's on, check its address below.")


class TvError(Exception):
    """Something to tell the user, in plain words."""


class NotPaired(TvError):
    pass


class Unreachable(TvError):
    pass


# The app description LG's own open-source Connect SDK signs in with. Older TVs want it signed; newer
# ones refuse the signature and take the same list unsigned (LgWebOs._register tries both).
_PERMISSIONS = ["LAUNCH", "CLOSE", "CONTROL_DISPLAY", "CONTROL_INPUT_TV", "CONTROL_POWER", "CONTROL_TV_SCREEN",
                "READ_APP_STATUS", "READ_INPUT_DEVICE_LIST", "READ_NETWORK_STATE", "READ_RUNNING_APPS",
                "READ_POWER_STATE", "TEST_OPEN", "TEST_PROTECTED", "WRITE_NOTIFICATION_TOAST"]
# Only asked for when someone connects the TV: a key made without them may stop working if they're added later.
_PICTURE_PERMISSIONS = ["READ_SETTINGS", "WRITE_SETTINGS", "WRITE_NOTIFICATION_ALERT"]
_SIGNED = {
    "appId": "com.lge.test", "created": "20140509",
    "localizedAppNames": {"": "LG Remote App", "ko-KR": "리모컨 앱", "zxx-XX": "ЛГ Rэмotэ AПП"},
    "localizedVendorNames": {"": "LG Electronics"},
    "permissions": ["TEST_SECURE", "CONTROL_INPUT_TEXT", "CONTROL_MOUSE_AND_KEYBOARD", "READ_INSTALLED_APPS",
                    "READ_LGE_SDX", "READ_NOTIFICATIONS", "SEARCH", "WRITE_SETTINGS", "WRITE_NOTIFICATION_ALERT",
                    "CONTROL_POWER", "READ_CURRENT_CHANNEL", "READ_RUNNING_APPS", "READ_UPDATE_INFO",
                    "UPDATE_FROM_REMOTE_APP", "READ_LGE_TV_INPUT_EVENTS", "READ_TV_CURRENT_TIME"],
    "serial": "2f930e2d2cfe083771f68e4fe7bb07", "vendorId": "com.lge",
}
_SIGNATURE = (
    "eyJhbGdvcml0aG0iOiJSU0EtU0hBMjU2Iiwia2V5SWQiOiJ0ZXN0LXNpZ25pbmctY2VydCIsInNpZ25hdHVyZVZlcnNpb24iOjF9."
    "hrVRgjCwXVvE2OOSpDZ58hR+59aFNwYDyjQgKk3auukd7pcegmE2CzPCa0bJ0ZsRAcKkCTJrWo5iDzNhMBWRyaMOv5zWSrthlf7G128q"
    "vIlpMT0YNY+n/FaOHE73uLrS/g7swl3/qH/BGFG2Hu4RlL48eb3lLKqTt2xKHdCs6Cd4RMfJPYnzgvI4BNrFUKsjkcu+WD4OO2A27Pq1"
    "n50cMchmcaXadJhGrOqH5YmHdOCj5NSHzJYrsW0HPlpuAx/ECMeIZYDh6RMqaFM2DXzdKX9NmmyqzJ3o/0lkk/N97gfVRLW5hA29yeAw"
    "aCViZNCP8iC9aO0q9fQojoa7NQnAtw==")


# Picture modes a console can have: (normal picture, HDR, Dolby Vision). The TV keeps a separate set for each.
PICTURES: dict[str, tuple[str, str, str]] = {
    "game": ("game", "hdrGame", "dolbyHdrGame"),
    "normal": ("normal", "hdrStandard", "dolbyHdrStandard"),
    "vivid": ("vivid", "hdrVivid", "dolbyHdrVivid"),
    "cinema": ("cinema", "hdrCinema", "dolbyHdrCinema"),
    "filmMaker": ("filmMaker", "hdrFilmMaker", "dolbyHdrCinema"),
    "expert1": ("expert1", "hdrCinemaBright", "dolbyHdrCinemaBright"),
    "expert2": ("expert2", "hdrCinema", "dolbyHdrCinema"),
}


def picture_for(wanted: str, now: str) -> str:
    """The name of that mode for the kind of picture the TV shows now."""
    return PICTURES[wanted][2 if now.startswith("dolby") else 1 if now.startswith("hdr") else 0]


def picture_id(now: str) -> str | None:
    """The other way round; None for a mode that isn't in the list, like Eco."""
    return next((k for k, names in PICTURES.items() if now in names), None)


def registration(key: str | None, signed: bool, pictures: bool = False) -> dict:
    manifest: dict[str, Any] = {"appVersion": "1.1", "manifestVersion": 1,
                                "permissions": _PERMISSIONS + (_PICTURE_PERMISSIONS if pictures else [])}
    if signed:
        manifest["signed"] = _SIGNED
        manifest["signatures"] = [{"signature": _SIGNATURE, "signatureVersion": 1}]
    payload: dict[str, Any] = {"forcePairing": False, "pairingType": "PROMPT", "manifest": manifest}
    if key:
        payload["client-key"] = key
    return {"type": "register", "id": "register_0", "payload": payload}


def _no_verify() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)   # TVs make their own certificate, so there's nothing to check it against
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


async def _open(host: str, port: int, timeout: float) -> bool:
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    return True


class LgWebOs:
    """One short conversation with an LG webOS TV: ``async with LgWebOs(host, key) as tv: ...``"""

    ws_port, wss_port = 3000, 3001

    def __init__(self, host: str, key: str | None = None, prompt: bool = False, pictures: bool = False):
        self.host, self.key, self.pictures = host, key, pictures
        self.prompt = prompt            # allowed to put the pairing question on the TV and wait for it?
        self._ws: Any = None
        self._id = 0

    async def __aenter__(self) -> "LgWebOs":
        try:
            await self._connect()
            await self._register()
        except BaseException:
            await self.close()
            raise
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.close()

    async def close(self) -> None:
        ws, self._ws = self._ws, None
        if ws:
            with contextlib.suppress(Exception):
                await ws.close()

    async def _connect(self) -> None:
        from websockets import connect
        secure, plain = await asyncio.gather(_open(self.host, self.wss_port, 2), _open(self.host, self.ws_port, 2))
        for scheme, port, there in (("wss", self.wss_port, secure), ("ws", self.ws_port, plain)):
            if not there:
                continue
            try:
                self._ws = await connect(f"{scheme}://{self.host}:{port}", ssl=_no_verify() if scheme == "wss" else None,
                                         open_timeout=4, close_timeout=1, ping_interval=None, compression=None,
                                         max_size=2 ** 22)
                return
            except Exception as exc:  # noqa: BLE001 - TLS, refused upgrade, timeout: try the other one
                log.debug("tv %s %s: %r", self.host, scheme, exc)
        raise Unreachable("The TV isn't answering.")

    async def _receive(self, timeout: float) -> dict:
        try:
            msg = json.loads(await asyncio.wait_for(self._ws.recv(), timeout))
        except Exception as exc:  # noqa: BLE001 - closed, timed out or not JSON
            raise Unreachable("The TV stopped answering.") from exc
        return msg if isinstance(msg, dict) else {}

    async def _send(self, msg: dict) -> None:
        try:
            await self._ws.send(json.dumps(msg))
        except Exception as exc:  # noqa: BLE001
            raise Unreachable("The TV stopped answering.") from exc

    async def _register(self) -> None:
        reply: dict = {}
        for signed in (True, False):
            await self._send(registration(self.key, signed, self.pictures))
            reply = await self._receive(10)
            if reply.get("type") != "error":
                break
        if reply.get("type") == "response":     # the question is on the TV now
            if not self.prompt:
                raise NotPaired("The TV has forgotten Pixel Portal. Connect it again in Settings → TV.")
            try:
                reply = await self._receive(130)    # the TV gives up after 120 s
            except Unreachable:
                raise TvError("Nobody answered the question on the TV. Try again.") from None
            if reply.get("type") == "error":
                raise TvError("The TV said no. Try again, and choose Yes (or Accept) on the TV.")
        if reply.get("type") != "registered":
            raise NotPaired(f"The TV refused the connection: {reply.get('error') or 'no reason given'}.")
        self.key = (reply.get("payload") or {}).get("client-key") or self.key

    async def ask(self, uri: str, payload: dict | None = None) -> dict:
        self._id += 1
        me = f"pp_{self._id}"
        await self._send({"type": "request", "id": me, "uri": f"ssap://{uri}", "payload": payload or {}})
        end = time.monotonic() + 8
        while (left := end - time.monotonic()) > 0:
            msg = await self._receive(left)
            if msg.get("id") != me:
                continue
            answer = msg.get("payload") or {}
            if msg.get("type") == "error" or answer.get("returnValue") is False:
                raise TvError(f"The TV refused: {msg.get('error') or answer.get('errorText') or uri}")
            return answer
        raise Unreachable("The TV stopped answering.")

    # ---- what the rest of the app uses ------------------------------------
    async def power(self) -> str:
        """"on", "off" (or on its way there) or "screen-off" (on, but with a dark screen)."""
        try:
            p = await self.ask("com.webos.service.tvpower/power/getPowerState")
        except Unreachable:
            raise
        except TvError:                         # older TVs can't say; when they show something they're on
            return "on" if await self.showing() else "off"
        state, doing = p.get("state"), str(p.get("processing") or "").lower()
        if state is None or state in OFF_STATES or any(x in doing for x in TURNING_OFF):
            return "off"
        return "screen-off" if state == "Screen Off" else "on"

    async def showing(self) -> str:
        """The app on screen, e.g. "netflix" or "com.webos.app.hdmi2"."""
        return str((await self.ask("com.webos.applicationManager/getForegroundAppInfo")).get("appId") or "")

    async def screen_on(self) -> None:
        await self.ask("com.webos.service.tvpower/power/turnOnScreen", {"standbyMode": "active"})

    async def turn_off(self) -> None:
        await self.ask("system/turnOff")

    async def show_input(self, input_id: str) -> None:
        await self.ask("tv/switchInput", {"inputId": input_id})

    async def picture(self) -> str:
        """The picture mode now, in the TV's own words, e.g. "game" or "hdrCinema"."""
        got = await self.ask("settings/getSystemSettings", {"category": "picture", "keys": ["pictureMode"]})
        return str((got.get("settings") or {}).get("pictureMode") or "")

    async def set_picture(self, mode: str, direct: bool) -> None:
        """`direct`: the way newer TVs take it. Neither way says whether it worked: read picture() after."""
        wish = {"category": "picture", "settings": {"pictureMode": mode}}
        if direct:
            await self.ask("settings/setSystemSettings", wish)
            return
        luna = "luna://com.webos.settingsservice/setSystemSettings"
        box = await self.ask("system.notifications/createAlert", {
            "message": " ", "buttons": [{"label": "", "onClick": luna, "params": wish}],
            "onclose": {"uri": luna, "params": wish}, "onfail": {"uri": luna, "params": wish}})
        if not box.get("alertId"):
            raise TvError("The TV refused to change its picture mode.")
        await self.ask("system.notifications/closeAlert", {"alertId": box["alertId"]})

    async def inputs(self) -> list[dict]:
        found = []
        for d in (await self.ask("tv/getExternalInputList")).get("devices") or []:
            if isinstance(d, dict) and d.get("id"):
                found.append({"id": str(d["id"]), "label": str(d.get("label") or d["id"]), "app": str(d.get("appId") or "")})
        return found

    async def macs(self) -> list[str]:
        """Network card addresses, for waking it up."""
        try:
            info = await self.ask("com.webos.service.connectionmanager/getinfo")
        except Unreachable:
            raise
        except TvError:
            return []
        found = [clean_mac((info.get(k) or {}).get("macAddress")) for k in ("wiredInfo", "wifiInfo")]
        return [m for m in found if m]

    async def model(self) -> str:
        try:
            return str((await self.ask("system/getSystemInfo")).get("modelName") or "")
        except Unreachable:
            raise
        except TvError:
            return ""

    # ---- finding ------------------------------------------------------------
    @staticmethod
    async def discover(timeout: float = 3) -> list[dict]:
        found: dict[str, dict] = {}

        class Listener(asyncio.DatagramProtocol):
            def datagram_received(self, data: bytes, addr) -> None:
                text = data.decode("utf-8", "replace")
                if SEARCH_TARGET not in text and "webos" not in text.lower():
                    return
                name = re.search(r"(?im)^DLNADeviceName\.lge\.com:\s*(.+?)\s*$", text)
                where = re.search(r"(?im)^LOCATION:\s*(\S+)", text)
                found.setdefault(addr[0], {"host": addr[0], "brand": "webos",
                                           "name": urllib.parse.unquote(name.group(1)) if name else "",
                                           "_where": where.group(1) if where else ""})

        ip = local_ip()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # out over the home network, not the HDMI switch's cable
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF,
                            socket.inet_aton("0.0.0.0" if ip.startswith("127.") else ip))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            sock.bind(("0.0.0.0", 0))
            sock.setblocking(False)
            transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(Listener, sock=sock)
        except BaseException:
            sock.close()
            raise
        search = (f"M-SEARCH * HTTP/1.1\r\nHOST: {SSDP_ADDR}:{SSDP_PORT}\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\n"
                  f"ST: {SEARCH_TARGET}\r\n\r\n").encode()
        try:
            for _ in range(3):
                transport.sendto(search, (SSDP_ADDR, SSDP_PORT))
                await asyncio.sleep(timeout / 3)
        finally:
            transport.close()
        for tv in found.values():
            where = tv.pop("_where")
            tv["name"] = tv["name"] or await _friendly_name(where, tv["host"]) or "LG TV"
        return sorted(found.values(), key=lambda t: t["name"])


async def _friendly_name(url: str, host: str) -> str:
    """The TV's name from its description page (only ever fetched from the TV itself)."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "http" or u.hostname != host:
        return ""
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, u.port or 80), 2)
        try:
            writer.write(f"GET {u.path or '/'} HTTP/1.0\r\nHost: {host}\r\n\r\n".encode())
            page = b""
            with contextlib.suppress(asyncio.TimeoutError):
                async with asyncio.timeout(2):
                    while len(page) < 65536 and (part := await reader.read(8192)):
                        page += part
        finally:
            writer.close()
    except (OSError, ValueError, asyncio.TimeoutError):
        return ""
    m = re.search(r"<friendlyName>([^<]{1,80})</friendlyName>", page.decode("utf-8", "replace"))
    return m.group(1).strip() if m else ""


# ---- waking ------------------------------------------------------------------
def clean_mac(mac: Any) -> str | None:
    digits = re.sub(r"[^0-9a-f]", "", str(mac or "").lower())
    return ":".join(re.findall("..", digits)) if len(digits) == 12 and digits.strip("0") else None


def magic_packet(mac: str) -> bytes:
    return b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16


async def wake(host: str, macs: list[str], port: int = 9) -> None:
    """Wake-on-LAN. Sent to everyone and to the TV itself, a few times: Wi-Fi drops these easily."""
    targets = ["255.255.255.255", host]
    if host.count(".") == 3:
        targets.append(host.rsplit(".", 1)[0] + ".255")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        with contextlib.suppress(OSError):
            s.bind((local_ip(host), 0))
        for _ in range(3):
            for mac in macs:
                for t in targets:
                    with contextlib.suppress(OSError):
                        s.sendto(magic_packet(mac), (t, port))
            await asyncio.sleep(0.1)


def check_host(host: Any) -> str:
    """Only addresses at home: Pixel Portal never needs to talk to a TV anywhere else."""
    try:
        ip = ipaddress.IPv4Address(str(host).strip())
    except ValueError:
        raise TvError("That isn't an address like 192.168.1.50.") from None
    if not ip.is_private or ip.is_unspecified:
        raise TvError("That isn't an address on your home network.")
    return str(ip)


BRANDS: dict[str, type[LgWebOs]] = {"webos": LgWebOs}


class TvControl:
    """The chosen TV: pairing it, and getting it ready when a console is picked."""

    wake_seconds = 45       # how long a TV may take to start
    settle = 1.5            # between telling it something and checking

    def __init__(self, settings: Callable[[], dict], save: Callable[[dict], None],
                 tell: Callable[[str, bool], Awaitable[None]]):
        self.settings, self.save, self.tell = settings, save, tell
        self.status, self.bad = "", False
        self.pairing = False
        self._task: asyncio.Task | None = None
        self.wanted: str | None = None  # picture mode of the console picked last
        self._sent: str | None = None   # the one this job has dealt with
        self._leaving = False           # is that task turning the TV off?
        self.wake = wake

    @property
    def paired(self) -> bool:
        s = self.settings()
        return bool(s["host"] and s["key"])

    def state(self) -> dict:
        """For the screens. Never includes the pairing key."""
        s = self.settings()
        return {"enabled": s["enabled"], "paired": self.paired, "host": s["host"], "name": s["name"],
                "inputs": s["inputs"], "input": s["input"], "can_wake": bool(s["macs"]),
                "pictures": bool(self.paired and s["pictures"]),
                "status": self.status, "bad": self.bad, "busy": bool(self._task and not self._task.done())}

    def _brand(self, name: str | None = None) -> type[LgWebOs]:
        return BRANDS.get(name or self.settings()["brand"], LgWebOs)

    async def discover(self) -> list[dict]:
        lists = await asyncio.gather(*(b.discover() for b in BRANDS.values()))
        return [tv for found in lists for tv in found]

    async def pair(self, host: Any, name: str = "", brand: str = "webos") -> None:
        host = check_host(host)
        if self.pairing:
            raise TvError("Already waiting for an answer on the TV.")
        s = self.settings()
        same = s["host"] == host
        key = s["key"] if same and s["pictures"] else None      # an older key can't change the picture: ask anew
        await self.stop()
        self.pairing = True
        try:
            async with self._brand(brand)(host, key, prompt=True, pictures=True) as tv:
                inputs, macs, model, showing = await tv.inputs(), await tv.macs(), await tv.model(), ""
                with contextlib.suppress(TvError):
                    showing = await tv.showing()
                key = tv.key
        except Unreachable:
            raise TvError(f"No LG TV answers at {host}. Turn the TV on and check that it's on the same network.") from None
        finally:
            self.pairing = False
        # A TV that's showing an HDMI input while being set up is most likely showing us; it can be changed.
        old = s["input"] if same else None
        now = next((i["id"] for i in inputs if i["app"] and i["app"] == showing), None)
        self.save({"brand": brand, "host": host, "key": key, "name": name or (s["name"] if same else "") or model or "LG TV",
                   "pictures": True, "macs": macs or (s["macs"] if same else []), "inputs": inputs, "input": old or now, "enabled": True})
        self.status, self.bad = "Connected.", False

    async def forget(self) -> None:
        await self.stop()
        self.save({"host": "", "key": "", "pictures": False, "name": "", "macs": [], "inputs": [], "input": None})
        self.status, self.bad = "", False

    def console_picked(self, picture: str | None = None) -> None:
        """Get the TV ready in the background; never holds up the switch."""
        self.wanted = picture if picture in PICTURES else None
        if self.settings()["enabled"] and self.paired:
            self.start()

    def start(self) -> asyncio.Task:
        if self._task and not self._task.done():
            if not self._leaving:       # already on its way: same input for every console, and it looks at `wanted` again
                return self._task
            self._task.cancel()         # changed your mind about turning it off
        self._leaving = False
        self._task = asyncio.create_task(self._run(self._get_ready))
        return self._task

    def turn_off(self) -> asyncio.Task | None:
        """Turn the TV off in the background, unless it's busy with something else, like Netflix."""
        if not (self.settings()["enabled"] and self.paired):
            return None
        if self._task and not self._task.done():
            if self._leaving:
                return self._task
            self._task.cancel()
        self._leaving = True
        self._task = asyncio.create_task(self._run(self._turn_off))
        return self._task

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _say(self, text: str, bad: bool = False) -> None:
        self.status, self.bad = text, bad
        await self.tell(text, bad)

    async def _run(self, job: Callable[[], Awaitable[str]]) -> bool:
        try:
            self._sent = None
            text = await job()
            await self._say(text)
            while job == self._get_ready and self._unsent():        # another console was picked meanwhile
                await self._say(await job())
            return True
        except TvError as exc:
            log.warning("tv: %s", exc)
            await self._say(str(exc), True)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - the TV must never take the switch down with it
            log.exception("tv control failed")
            await self._say("Something went wrong talking to the TV. Try again.", True)
        return False

    def _unsent(self) -> bool:
        return self.wanted is not None and self.wanted != self._sent and self.settings()["pictures"]

    async def _set_picture(self, tv: LgWebOs) -> None:
        """Put the TV on the console's picture mode, and check that it stays there: the TV picks a mode of
        its own when the new console's signal arrives."""
        while self._unsent():
            wanted = self._sent = self.wanted
            right, tries, refusal, now = 0, 0, None, ""
            for _ in range(8):
                try:
                    now = await tv.picture()
                    if now == picture_for(wanted, now):
                        right += 1
                        if right >= 3:
                            break
                    else:
                        right = 0
                        tries += 1
                        await tv.set_picture(picture_for(wanted, now), direct=tries % 2 == 1)
                except Unreachable:
                    raise
                except TvError as exc:
                    refusal = exc
                await asyncio.sleep(self.settle)
                if self.wanted != wanted:
                    break                       # someone picked another console
            else:
                if not right:
                    log.warning("tv picture: wanted %s, still %s (%s)", wanted, now or "?", refusal)
                    raise TvError("The TV is on the right input, but it wouldn't change its picture mode. Some models don't "
                                  "allow it, and Game Optimizer can hold on to its own. Choose \"No change\" for this console to skip it.")

    async def picture_now(self) -> str:
        """The mode the TV is using now, as an id from PICTURES."""
        s = self.settings()
        if not (self.paired and s["pictures"]):
            raise TvError("Connect the TV again first, in Settings → TV.")
        try:
            async with self._brand()(s["host"], s["key"], pictures=True) as tv:
                if await tv.power() == "off":
                    raise TvError("The TV is off. Turn it on and try again.")
                now = await tv.picture()
        except Unreachable:
            raise TvError("The TV isn't answering. Turn it on and try again.") from None
        found = picture_id(now)
        if not found:
            raise TvError(f"The TV is using a picture mode Pixel Portal doesn't have ({now or 'unknown'}). Choose one from the list.")
        return found

    async def _turn_off(self) -> str:
        s = self.settings()
        ours = next((i["app"] for i in s["inputs"] if i["id"] == s["input"]), "")
        try:
            async with self._brand()(s["host"], s["key"], pictures=s["pictures"]) as tv:
                if await tv.power() == "off":
                    return f"{s['name']} is off."
                showing = ""
                with contextlib.suppress(TvError):
                    showing = await tv.showing()
                if ours and showing and showing != ours:
                    return f"{s['name']} stayed on: it's showing something else."
                with contextlib.suppress(Unreachable):      # it may hang up before it answers
                    await tv.turn_off()
        except Unreachable:
            return f"{s['name']} is off."                   # an off TV doesn't answer
        return f"Turning off {s['name']}."

    async def _get_ready(self) -> str:
        s = self.settings()
        deadline = time.monotonic() + self.wake_seconds
        woken = False
        refused = 0
        while True:
            try:
                async with self._brand()(s["host"], s["key"], pictures=s["pictures"]) as tv:
                    refused = 0
                    power = await tv.power()
                    if power != "off":
                        if power == "screen-off":
                            with contextlib.suppress(TvError):
                                await tv.screen_on()
                        text = await self._to_input(tv, s, woken)
                        await self._set_picture(tv)
                        return text
            except NotPaired:
                refused += 1                       # a TV that's still starting refuses for a moment
                if refused >= (8 if woken else 2):
                    raise
                await asyncio.sleep(self.settle)
                if time.monotonic() < deadline:
                    continue
                raise
            except Unreachable:
                pass
            if time.monotonic() >= deadline:
                raise TvError("The TV didn't turn on. " + WAKE_HINT)
            if not s["macs"]:
                raise TvError("The TV isn't answering, and Pixel Portal doesn't know how to wake it. "
                              "Turn it on, then connect it again in Settings → TV.")
            if not woken:
                woken = True
                await self._say(f"Turning on {s['name']}…")
            await self.wake(s["host"], s["macs"])
            await asyncio.sleep(self.settle)

    async def _to_input(self, tv: LgWebOs, s: dict, woken: bool) -> str:
        target = next((i for i in s["inputs"] if i["id"] == s["input"]), None)
        if not target:
            raise TvError("The TV is on. Choose which of its inputs Pixel Portal is plugged into, in Settings → TV.")
        done = f"{s['name']} is on {target['label']}."
        sent, refusal, showing, right = 0, None, "", 0
        for _ in range(10 if woken else 4):
            showing = await tv.showing()
            if target["app"] and showing == target["app"]:
                right += 1
                if not woken or right >= 3:       # a TV that just started may still jump to its home screen
                    return done
            else:
                right = 0
                try:
                    await tv.show_input(target["id"])
                    sent += 1
                    if not target["app"]:
                        return done               # can't check on this TV
                except Unreachable:
                    raise
                except TvError as exc:
                    refusal = exc
            await asyncio.sleep(self.settle)
        if right:
            return done
        if not sent and refusal:
            raise refusal
        raise TvError(f"Told the TV to change to {target['label']}, but it still shows something else.")
