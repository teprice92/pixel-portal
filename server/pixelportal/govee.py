"""Govee LAN API (local UDP, no cloud).

Each strip must have **LAN Control** switched on in the Govee Home app
(device settings) and be on the same network/subnet as the Pi.

* Discovery: send ``scan`` to multicast 239.255.255.250:4001, replies arrive on UDP 4002.
* Control:   JSON to ``<device ip>:4003`` — ``turn``, ``brightness``, ``colorwc``.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import socket
import struct

from .alexa import local_ip

log = logging.getLogger("pixelportal.govee")

MCAST_GROUP = "239.255.255.250"
SCAN_PORT = 4001
LISTEN_PORT = 4002
CONTROL_PORT = 4003


def hex_to_rgb(color: str) -> dict:
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return {"r": int(c[0:2], 16), "g": int(c[2:4], 16), "b": int(c[4:6], 16)}


def command(cmd: str, data: dict) -> bytes:
    return json.dumps({"msg": {"cmd": cmd, "data": data}}).encode()


# ---- segment control (RGBIC strips) ---------------------------------------
# Govee's documented LAN API only colors a whole strip. RGBIC strips also accept
# "ptReal": raw 20-byte BLE-style packets (base64) over the same LAN socket.
# Segment color packet:
#   33 05 15 01 RR GG BB 00 00 00 00 00 <segment bitmask, little-endian, 7 bytes> XOR
# Bit 0 of the mask = segment 1. Last byte = XOR of the first 19.
# This is UNDOCUMENTED and model-dependent — use Settings → Lights → Blink
# segment to confirm your strip supports it.
MAX_SEGMENTS = 56


def _packet(body: list[int]) -> bytes:
    body = (body + [0] * 19)[:19]
    cs = 0
    for b in body:
        cs ^= b
    return bytes(body + [cs])


def segment_color_packet(color: str, segments: list[int]) -> bytes:
    rgb = hex_to_rgb(color)
    mask = 0
    for s in segments:
        if not 1 <= s <= MAX_SEGMENTS:
            raise ValueError(f"segment {s} out of range")
        mask |= 1 << (s - 1)
    mask_bytes = list(mask.to_bytes(7, "little"))
    return _packet([0x33, 0x05, 0x15, 0x01, rgb["r"], rgb["g"], rgb["b"], 0, 0, 0, 0, 0] + mask_bytes)


def pt_real(packets: list[bytes]) -> dict:
    return {"command": [base64.b64encode(p).decode() for p in packets]}


def decode_segment_packet(b64: str) -> tuple[str, list[int]] | None:
    """Inverse of segment_color_packet (used by the mock and tests)."""
    raw = base64.b64decode(b64)
    if len(raw) != 20 or raw[:4] != b"\x33\x05\x15\x01":
        return None
    color = "#{:02x}{:02x}{:02x}".format(raw[4], raw[5], raw[6])
    mask = int.from_bytes(raw[12:19], "little")
    return color, [i + 1 for i in range(MAX_SEGMENTS) if mask >> i & 1]


class _Collector(asyncio.DatagramProtocol):
    def __init__(self):
        self.found: dict[str, dict] = {}

    def datagram_received(self, data: bytes, addr) -> None:
        try:
            msg = json.loads(data.decode()).get("msg", {})
        except (ValueError, UnicodeDecodeError):
            return
        if msg.get("cmd") != "scan":
            return
        d = msg.get("data", {})
        dev_id = d.get("device") or d.get("ip") or addr[0]
        self.found[dev_id] = {
            "id": dev_id,
            "ip": d.get("ip") or addr[0],
            "sku": d.get("sku", ""),
            "name": f"{d.get('sku', 'Govee')} …{dev_id[-5:]}",
        }


class GoveeLan:
    def __init__(self):
        self._sock: socket.socket | None = None

    def _out(self) -> socket.socket:
        if self._sock is None:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setblocking(False)
        return self._sock

    async def discover(self, timeout: float = 2.5) -> list[dict]:
        loop = asyncio.get_running_loop()
        # Search on the home network, never on a cable that only goes to the HDMI switch
        ip = local_ip()
        home = socket.inet_aton("0.0.0.0" if ip.startswith("127.") else ip)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("", LISTEN_PORT))
        except OSError as exc:
            sock.close()
            log.warning("govee discovery: can't listen on UDP %d: %s", LISTEN_PORT, exc)
            return []
        try:
            mreq = struct.pack("4s4s", socket.inet_aton(MCAST_GROUP), home)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        except OSError:
            pass
        transport, proto = await loop.create_datagram_endpoint(_Collector, sock=sock)
        try:
            scan = command("scan", {"account_topic": "reserve"})
            sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            try:
                sender.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                sender.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, home)
                for _ in range(3):
                    try:
                        sender.sendto(scan, (MCAST_GROUP, SCAN_PORT))
                    except OSError as exc:   # e.g. no network yet
                        log.warning("govee discovery: %s", exc)
                    await asyncio.sleep(timeout / 3)
            finally:
                sender.close()
        finally:
            transport.close()
        return list(proto.found.values())

    async def send(self, ip: str, cmd: str, data: dict) -> None:
        try:
            self._out().sendto(command(cmd, data), (ip, CONTROL_PORT))
        except Exception as exc:  # noqa: BLE001 - bad IP, network down, ...: lights just don't change
            log.warning("govee %s %s failed: %s", ip, cmd, exc)

    async def close(self) -> None:
        if self._sock:
            self._sock.close()
            self._sock = None
