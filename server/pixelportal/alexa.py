"""Local Alexa support by emulating WeMo-style smart plugs on the LAN.

Echo devices discover these with "Alexa, discover devices" and control them
directly over the local network — no Amazon skill, no AWS, no port forwarding.
Each console port becomes a plug named after the port ("Alexa, turn on N64"),
plus optional "Game Lights" and "Attract Mode" plugs.

Protocol: SSDP responder on UDP 1900 + one tiny HTTP server per device that
serves ``/setup.xml`` and the ``basicevent1`` SOAP SetBinaryState/GetBinaryState.
"""
from __future__ import annotations

import asyncio
import email.utils
import hashlib
import logging
import re
import socket
import struct
from dataclasses import dataclass
from typing import Awaitable, Callable

log = logging.getLogger("pixelportal.alexa")

SSDP_ADDR = "239.255.255.250"
SSDP_PORT = 1900


def local_ip(toward: str = "10.255.255.255") -> str:
    """The Pi's own address on the home network, i.e. on whatever connection leads out (Wi-Fi when the
    HDMI switch is cabled to the Ethernet port, see deploy/switch-lan.sh). ``toward``: the address the Pi
    uses to reach that IP instead."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((toward, 1))  # no packet is sent
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


@dataclass
class VirtualDevice:
    key: str                                   # stable id, e.g. "port3"
    name: str                                  # what you say to Alexa
    port: int                                  # TCP port of its HTTP server
    on_change: Callable[[bool], Awaitable[None]]
    get_state: Callable[[], bool]

    @property
    def serial(self) -> str:
        return "PP" + hashlib.sha1(self.key.encode()).hexdigest()[:12].upper()


SETUP_XML = """<?xml version="1.0"?>
<root xmlns="urn:Belkin:device-1-0">
<specVersion><major>1</major><minor>0</minor></specVersion>
<device>
<deviceType>urn:Belkin:device:controllee:1</deviceType>
<friendlyName>{name}</friendlyName>
<manufacturer>Belkin International Inc.</manufacturer>
<modelName>Socket</modelName>
<modelNumber>3.1415</modelNumber>
<modelDescription>Pixel Portal virtual switch</modelDescription>
<UDN>uuid:Socket-1_0-{serial}</UDN>
<serialNumber>{serial}</serialNumber>
<binaryState>{state}</binaryState>
<serviceList><service>
<serviceType>urn:Belkin:service:basicevent:1</serviceType>
<serviceId>urn:Belkin:serviceId:basicevent1</serviceId>
<controlURL>/upnp/control/basicevent1</controlURL>
<eventSubURL>/upnp/event/basicevent1</eventSubURL>
<SCPDURL>/eventservice.xml</SCPDURL>
</service></serviceList>
</device>
</root>"""

EVENTSERVICE_XML = """<?xml version="1.0"?>
<scpd xmlns="urn:Belkin:service-1-0"><specVersion><major>1</major><minor>0</minor></specVersion>
<actionList>
<action><name>SetBinaryState</name><argumentList><argument><retval/><name>BinaryState</name>
<relatedStateVariable>BinaryState</relatedStateVariable><direction>in</direction></argument></argumentList></action>
<action><name>GetBinaryState</name><argumentList><argument><retval/><name>BinaryState</name>
<relatedStateVariable>BinaryState</relatedStateVariable><direction>out</direction></argument></argumentList></action>
</actionList>
<serviceStateTable><stateVariable sendEvents="yes"><name>BinaryState</name><dataType>Boolean</dataType>
<defaultValue>0</defaultValue></stateVariable></serviceStateTable></scpd>"""

SOAP = """<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" \
s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>
<u:{action}Response xmlns:u="urn:Belkin:service:basicevent:1"><BinaryState>{state}</BinaryState>\
</u:{action}Response></s:Body></s:Envelope>"""


def ssdp_reply(ip: str, dev: VirtualDevice) -> bytes:
    return (
        "HTTP/1.1 200 OK\r\n"
        "CACHE-CONTROL: max-age=86400\r\n"
        f"DATE: {email.utils.formatdate(usegmt=True)}\r\n"
        "EXT:\r\n"
        f"LOCATION: http://{ip}:{dev.port}/setup.xml\r\n"
        'OPT: "http://schemas.upnp.org/upnp/1/0/"; ns=01\r\n'
        f"01-NLS: {dev.serial}\r\n"
        "SERVER: Unspecified, UPnP/1.0, Unspecified\r\n"
        "ST: urn:Belkin:device:**\r\n"
        f"USN: uuid:Socket-1_0-{dev.serial}::urn:Belkin:device:**\r\n"
        "X-User-Agent: redsonic\r\n\r\n"
    ).encode()


def wants_reply(msg: str) -> bool:
    if not msg.startswith("M-SEARCH"):
        return False
    return any(t in msg for t in ("urn:Belkin:device:**", "ssdp:all", "upnp:rootdevice"))


class _SSDP(asyncio.DatagramProtocol):
    def __init__(self, hub: "AlexaHub"):
        self.hub = hub
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        msg = data.decode(errors="ignore")
        if not wants_reply(msg):
            return
        for dev in list(self.hub.devices.values()):
            assert self.transport
            self.transport.sendto(ssdp_reply(self.hub.ip, dev), addr)


class AlexaHub:
    def __init__(self, ip: str | None = None):
        self._fixed_ip = ip              # tests pass one; otherwise looked up at each start
        self.ip = ip or local_ip()
        self.devices: dict[str, VirtualDevice] = {}
        self._servers: dict[str, asyncio.AbstractServer] = {}
        self._ssdp: asyncio.DatagramTransport | None = None
        self.running = False
        self.last_error: str | None = None
        self._jobs: set[asyncio.Task] = set()

    async def start(self) -> None:
        if self._ssdp:
            return
        # Look the address up now, not at import: at boot the app often starts before Wi-Fi is up.
        self.ip = self._fixed_ip or local_ip()
        if self.ip.startswith("127."):
            self.last_error = "waiting for the network (no IP address yet)"
            return
        loop = asyncio.get_running_loop()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        try:
            sock.bind(("", SSDP_PORT))
            mreq = struct.pack("4s4s", socket.inet_aton(SSDP_ADDR), socket.inet_aton(self.ip))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        except OSError as exc:
            sock.close()
            self.last_error = f"SSDP port {SSDP_PORT} unavailable: {exc}"
            log.warning(self.last_error)
            return
        self._ssdp, _ = await loop.create_datagram_endpoint(lambda: _SSDP(self), sock=sock)
        self.running = True
        self.last_error = None
        log.info("Alexa emulation on %s", self.ip)

    async def sync(self, wanted: list[VirtualDevice]) -> None:
        """Make the running device set match ``wanted`` (by key + name)."""
        want = {d.key: d for d in wanted}
        for key in list(self.devices):
            if key not in want or want[key].name != self.devices[key].name or want[key].port != self.devices[key].port:
                await self._remove(key)
        for key, dev in want.items():
            if key in self.devices:
                self.devices[key] = dev  # refresh callbacks
            else:
                await self._add(dev)

    async def _add(self, dev: VirtualDevice) -> None:
        try:
            server = await asyncio.start_server(lambda r, w, d=dev: self._http(r, w, d), "0.0.0.0", dev.port)
        except OSError as exc:
            log.warning("cannot open port %s for %s: %s", dev.port, dev.name, exc)
            return
        self._servers[dev.key] = server
        self.devices[dev.key] = dev

    async def _remove(self, key: str) -> None:
        self.devices.pop(key, None)
        server = self._servers.pop(key, None)
        if server:
            server.close()
            await server.wait_closed()

    async def stop(self) -> None:
        for key in list(self.devices):
            await self._remove(key)
        if self._ssdp:
            self._ssdp.close()
            self._ssdp = None
        self.running = False

    @staticmethod
    async def _change(dev: VirtualDevice, on: bool) -> None:
        try:
            await dev.on_change(on)
        except Exception as exc:  # noqa: BLE001
            log.warning("Alexa: %s -> %s failed: %s", dev.name, "on" if on else "off", exc)

    async def _http(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, dev: VirtualDevice) -> None:
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
            text = head.decode(errors="ignore")
            m = re.search(r"content-length:\s*(\d+)", text, re.I)
            body = (await asyncio.wait_for(reader.readexactly(int(m.group(1))), 5)).decode(errors="ignore") if m else ""
            first = text.split("\r\n", 1)[0]
            dev = self.devices.get(dev.key, dev)
            if first.startswith("GET /setup.xml"):
                payload = SETUP_XML.format(name=_xml(dev.name), serial=dev.serial, state=int(dev.get_state()))
                ctype = "text/xml"
            elif first.startswith("GET /eventservice.xml"):
                payload, ctype = EVENTSERVICE_XML, "text/xml"
            elif first.startswith("POST /upnp/control/basicevent1"):
                ctype = 'text/xml; charset="utf-8"'
                if "SetBinaryState" in text or "SetBinaryState" in body:
                    m2 = re.search(r"<BinaryState>(\d)</BinaryState>", body)
                    on = bool(m2 and m2.group(1) == "1")
                    log.info("Alexa: %s -> %s", dev.name, "on" if on else "off")
                    # Answer Alexa straight away and do the work in the background: switching
                    # waits on the HDMI switch (up to a few seconds, or an error if it's
                    # unplugged), and a slow or missing reply makes Alexa say the device
                    # isn't responding.
                    job = asyncio.create_task(self._change(dev, on))
                    self._jobs.add(job)
                    job.add_done_callback(self._jobs.discard)
                    payload = SOAP.format(action="SetBinaryState", state=int(on))
                else:
                    payload = SOAP.format(action="GetBinaryState", state=int(dev.get_state()))
            else:
                writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
                await writer.drain()
                return
            data = payload.encode()
            writer.write(
                f"HTTP/1.1 200 OK\r\nCONTENT-TYPE: {ctype}\r\nCONTENT-LENGTH: {len(data)}\r\n"
                f"DATE: {email.utils.formatdate(usegmt=True)}\r\nEXT:\r\nSERVER: Unspecified, UPnP/1.0, Unspecified\r\n"
                "X-User-Agent: redsonic\r\nCONNECTION: close\r\n\r\n".encode() + data)
            await writer.drain()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, OSError):
            pass
        except Exception:  # noqa: BLE001
            log.exception("alexa http handler")
        finally:
            writer.close()


def _xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
