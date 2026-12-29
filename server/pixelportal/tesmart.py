"""TESmart HSW801-E23 (8x1 HDMI switch) control over TCP.

Frame format (6 bytes): ``AA BB 03 <cmd> <value> EE``

=========================  ===========================  =========================
Action                     Frame                        Notes
=========================  ===========================  =========================
Switch to input N (1-8)    AA BB 03 01 0N EE
Query active input         AA BB 03 10 00 EE            reply AA BB 03 11 XX ??
Buzzer off / on            AA BB 03 02 00|01 EE
Front LED timeout          AA BB 03 03 00|0A|1E EE      never / 10 s / 30 s
Auto detect off / on       AA BB 03 81 00|01 EE         jump to a source that turns on
=========================  ===========================  =========================

TESmart's sheet says replies end in EE, but real switches end them with 0x16 + XX
(seen on an HSW-1601), so the last byte is ignored. Choosing an input is answered
with the same reply; the buzzer, LED and auto detect settings aren't answered and can't be read.
The HSW801-E23 manual prints auto detect as AA BB 02 81; TESmart's own program sends 03.
Auto scan (the Scan button) and the output off/on (Close) have no command at all.

The reply's XX is 0-based on most units (config ``response_zero_based``);
run ``tools/tesmart_probe.py`` once against your switch to confirm.
Default network settings: 192.168.1.10, TCP port 5000.
"""
from __future__ import annotations

import asyncio
import logging

log = logging.getLogger("pixelportal.tesmart")

HEADER = b"\xAA\xBB\x03"
FOOTER = b"\xEE"

CMD_SWITCH = 0x01
CMD_BUZZER = 0x02
CMD_LED_TIMEOUT = 0x03
CMD_QUERY = 0x10
CMD_AUTO_DETECT = 0x81
REPLY_STATUS = 0x11

LED_TIMEOUTS = {0: 0x00, 10: 0x0A, 30: 0x1E}


def frame(cmd: int, value: int = 0) -> bytes:
    if not (0 <= cmd <= 0xFF and 0 <= value <= 0xFF):
        raise ValueError("cmd/value must be a byte")
    return HEADER + bytes([cmd, value]) + FOOTER


def switch_frame(port: int) -> bytes:
    if not 1 <= port <= 16:
        raise ValueError("port must be 1-16")
    return frame(CMD_SWITCH, port)


def query_frame() -> bytes:
    return frame(CMD_QUERY, 0)


def buzzer_frame(on: bool) -> bytes:
    return frame(CMD_BUZZER, 1 if on else 0)


def auto_detect_frame(on: bool) -> bytes:
    return frame(CMD_AUTO_DETECT, 1 if on else 0)


def led_timeout_frame(seconds: int) -> bytes:
    if seconds not in LED_TIMEOUTS:
        raise ValueError("LED timeout must be 0, 10 or 30")
    return frame(CMD_LED_TIMEOUT, LED_TIMEOUTS[seconds])


def parse_status(data: bytes, zero_based: bool = True) -> int | None:
    """Find the last status reply in ``data`` and return the 1-based input."""
    result = None
    i = data.find(HEADER)
    while i != -1 and i + 6 <= len(data):
        chunk = data[i:i + 6]
        if chunk[3] == REPLY_STATUS and chunk[4] <= 16:     # chunk[5] varies: see the top of this file
            result = chunk[4] + 1 if zero_based else chunk[4]
        i = data.find(HEADER, i + 1)
    return result


class TesmartSwitch:
    """Async client with a persistent connection and automatic reconnect."""

    def __init__(self, host: str, port: int = 5000, zero_based: bool = True, timeout: float = 2.0):
        self.host = host
        self.port = port
        self.zero_based = zero_based
        self.timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()
        self.connected = False
        self.last_error: str | None = None
        self.odd_reply = b""      # the last reply we couldn't read, for the Test button and the log

    def configure(self, host: str, port: int, zero_based: bool) -> None:
        if (host, port) != (self.host, self.port):
            self._drop()
        self.host, self.port, self.zero_based = host, port, zero_based

    async def _ensure(self) -> None:
        if self._writer and not self._writer.is_closing():
            return
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port), self.timeout)
        self.connected = True
        self.last_error = None
        log.info("connected to switch %s:%s", self.host, self.port)

    def _drop(self) -> None:
        if self._writer:
            try:
                self._writer.close()
            except Exception:  # noqa: BLE001
                pass
        self._reader = self._writer = None
        self.connected = False

    async def _send(self, payload: bytes, expect_reply: bool) -> bytes:
        async with self._lock:
            # A live connection gets one retry (it may have gone stale). A switch that's already
            # known to be unreachable gets one try, so a tap fails in ~2 s instead of ~4 s.
            tries = 2 if self.connected else 1
            for attempt in range(1, tries + 1):
                try:
                    await self._ensure()
                    assert self._reader and self._writer
                    # Throw away anything unsolicited (front-panel presses etc.)
                    try:
                        while True:
                            stale = await asyncio.wait_for(self._reader.read(64), 0.01)
                            if not stale:
                                raise ConnectionError("closed by switch")
                    except asyncio.TimeoutError:
                        pass
                    self._writer.write(payload)
                    await self._writer.drain()
                    if not expect_reply:
                        return b""
                    buf = b""
                    loop = asyncio.get_running_loop()
                    deadline = loop.time() + self.timeout
                    while loop.time() < deadline:
                        try:
                            chunk = await asyncio.wait_for(self._reader.read(64), deadline - loop.time())
                        except asyncio.TimeoutError:
                            if buf:
                                break         # it answered, just not in a way we understand
                            raise
                        if not chunk:
                            raise ConnectionError("closed by switch")
                        buf += chunk
                        if parse_status(buf, self.zero_based) is not None:
                            return buf
                    if buf != self.odd_reply:
                        log.warning("the switch's reply wasn't understood: %s", buf.hex(" "))
                    self.odd_reply = buf
                    return buf
                except (OSError, ConnectionError, asyncio.TimeoutError, ValueError, TypeError) as exc:
                    # ValueError/TypeError: a blank or mistyped host in Settings
                    self.last_error = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
                    self._drop()
                    if attempt == tries:
                        raise
            return b""

    async def reset(self) -> int | None:
        """Close the connection, give the switch a moment to notice, connect again and ask for the input."""
        async with self._lock:
            writer = self._writer
            self._drop()
            if writer:
                try:
                    await asyncio.wait_for(writer.wait_closed(), 1)
                except (OSError, asyncio.TimeoutError):
                    pass
            await asyncio.sleep(1)
        log.info("switch connection reset")
        return await self.query()

    async def switch(self, port: int) -> None:
        log.info("switch -> input %d", port)
        await self._send(switch_frame(port), expect_reply=False)

    async def query(self) -> int | None:
        data = await self._send(query_frame(), expect_reply=True)
        return parse_status(data, self.zero_based)

    async def set_buzzer(self, on: bool) -> None:
        await self._send(buzzer_frame(on), expect_reply=False)

    async def set_auto_detect(self, on: bool) -> None:
        await self._send(auto_detect_frame(on), expect_reply=False)

    async def set_led_timeout(self, seconds: int) -> None:
        await self._send(led_timeout_frame(seconds), expect_reply=False)

    async def close(self) -> None:
        self._drop()
