"""Join a Wi-Fi network from the touch screen. Uses NetworkManager's ``nmcli``, which Raspberry Pi OS has.

deploy/install.sh allows the app to do this (a polkit rule). Installs from before that rule fall back to
``sudo -n``, which works on most Pis because the first user may use sudo without a password.

A new network is set up next to the old ones and only replaces them once it works; if it doesn't, the Pi goes
back to the network it was on. Passwords go to nmcli through stdin, never on a command line or in a log.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import uuid
from typing import Any

log = logging.getLogger("pixelportal.wifi")

ENV = {"LC_ALL": "C.UTF-8"}     # English messages, and names with accents stay intact
DENIED = re.compile(r"not authorized|insufficient privileges|permission denied|scanning not allowed(?! immediately)", re.I)
UUID = re.compile(r"[0-9a-f-]{36}")


class WifiError(Exception):
    """Something to tell the user, in plain words. ``password``: asking for the password again may help."""

    def __init__(self, text: str, password: bool = False):
        super().__init__(text)
        self.password = password


def split(line: str) -> list[str]:
    """One line of ``nmcli -t``: fields separated by ":", with ":" and "\\" in a value escaped."""
    out, cur, chars = [], "", iter(line)
    for ch in chars:
        if ch == "\\":
            cur += next(chars, "")
        elif ch == ":":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [*out, cur]


def kind(security: str) -> str:
    """What joining takes: open | password | unsupported."""
    if not security.strip("- "):
        return "open"
    if "802.1X" in security or "OWE" in security or "WPA" not in security:
        return "unsupported"        # work/school logins, and old WEP
    return "password"


class Wifi:
    wait = 40                       # seconds to give a connection

    def __init__(self) -> None:
        self._sudo = False
        self._lock = asyncio.Lock()
        self._security: dict[str, str] = {}     # from the last search

    # ---- nmcli -----------------------------------------------------------
    async def _exec(self, cmd: list[str], stdin: str, timeout: float) -> tuple[int, str, str]:
        try:
            p = await asyncio.create_subprocess_exec(
                *cmd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, env={**os.environ, **ENV})
        except FileNotFoundError:
            raise WifiError("Wi-Fi can only be changed here on a Raspberry Pi with NetworkManager.") from None
        try:
            out, err = await asyncio.wait_for(p.communicate(stdin.encode()), timeout)
        except asyncio.TimeoutError:
            p.kill()
            await p.wait()
            return 3, "", "timed out"
        return p.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")

    async def _nmcli(self, *args: str, stdin: str = "", timeout: float = 20) -> tuple[int, str, str]:
        plain = ["nmcli", *args]
        sudo = ["sudo", "-n", "env", *(f"{k}={v}" for k, v in ENV.items()), *plain]
        code, out, err = await self._exec(sudo if self._sudo else plain, stdin, timeout)
        if code and not self._sudo and DENIED.search(err):
            code, out, err = await self._exec(sudo, stdin, timeout)
            if code and err.startswith("sudo:"):
                raise WifiError("Pixel Portal isn't allowed to change the Wi-Fi yet. Run deploy/install.sh once on the Pi.")
            self._sudo = True
        return code, out, err

    async def _device(self) -> tuple[str, str]:
        """The Wi-Fi adapter and its state."""
        code, out, err = await self._nmcli("-t", "-f", "DEVICE,TYPE,STATE", "device")
        if code:
            log.warning("nmcli: %s", err.strip())
            raise WifiError("The Pi's network service isn't running. Reboot the Pi and try again.")
        for name, typ, state, *_ in (f for f in map(split, out.splitlines()) if len(f) >= 3):
            if typ == "wifi":
                return name, state
        raise WifiError("The Pi has no Wi-Fi adapter.")

    async def _saved(self) -> list[dict]:
        """Saved Wi-Fi networks: [{"uuid", "active", "ssid"}]"""
        _, out, _ = await self._nmcli("-t", "-f", "UUID,TYPE,ACTIVE", "connection", "show")
        found = []
        for f in map(split, out.splitlines()):
            if len(f) == 3 and f[1] == "802-11-wireless" and UUID.fullmatch(f[0]):
                _, ssid, _ = await self._nmcli("-e", "no", "-g", "802-11-wireless.ssid", "connection", "show", "uuid", f[0])
                found.append({"uuid": f[0], "active": f[2] == "yes", "ssid": ssid.rstrip("\n")})
        return found

    # ---- what the screen asks for ------------------------------------------
    async def look(self) -> dict:
        """{"on", "current", "networks": [{"ssid", "signal", "kind", "saved", "active"}]}, strongest first"""
        async with self._lock:
            dev, _ = await self._device()
            _, radio, _ = await self._nmcli("radio", "wifi")
            if radio.strip() == "disabled":
                return {"on": False, "current": None, "networks": []}
            ask = ("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "ifname", dev, "--rescan")
            code, out, err = await self._nmcli(*ask, "yes", timeout=30)
            if code:                # e.g. it searched a moment ago
                code, out, err = await self._nmcli(*ask, "no")
            if code:
                log.warning("wifi search: %s", err.strip())
                raise WifiError("The Pi couldn't search for networks. Try again.")
            saved = await self._saved()
        names = {s["ssid"] for s in saved}
        current = next((s["ssid"] for s in saved if s["active"]), None)
        best: dict[str, dict] = {}
        for f in map(split, out.splitlines()):
            if len(f) != 4 or not f[1]:
                continue            # hidden networks have no name
            _, ssid, signal, security = f
            strength = int(signal) if signal.isdigit() else 0
            if ssid in best and best[ssid]["signal"] >= strength:
                continue            # the same network from another access point
            best[ssid] = {"ssid": ssid, "signal": strength, "kind": kind(security),
                          "saved": ssid in names, "active": ssid == current}
            self._security[ssid] = security
        return {"on": True, "current": current,
                "networks": sorted(best.values(), key=lambda n: (not n["active"], -n["signal"]))}

    async def strength(self) -> tuple[bool, int | None]:
        """(connected, signal in %), without searching for networks."""
        dev, state = await self._device()
        if not state.startswith("connected"):
            return False, None
        _, out, _ = await self._nmcli("-t", "-f", "IN-USE,SIGNAL", "device", "wifi", "list", "ifname", dev, "--rescan", "no")
        return True, next((int(f[1]) for f in map(split, out.splitlines()) if len(f) == 2 and f[0] == "*" and f[1].isdigit()), None)

    async def turn_on(self) -> None:
        async with self._lock:
            code, _, err = await self._nmcli("radio", "wifi", "on")
            if code:
                log.warning("wifi on: %s", err.strip())
                raise WifiError("The Wi-Fi couldn't be turned on.")
            for _ in range(20):     # the adapter takes a moment
                if (await self._device())[1] != "unavailable":
                    return
                await asyncio.sleep(.5)

    async def join(self, ssid: Any, password: Any = None, hidden: bool = False) -> str:
        """Join a network. Without a password: a saved or an open one."""
        if not isinstance(ssid, str) or not 1 <= len(ssid.encode()) <= 32 or not ssid.isprintable():
            raise WifiError("That isn't a Wi-Fi name.")
        security = self._security.get(ssid, "WPA2" if password else "")
        sae = "WPA3" in security and "WPA2" not in security and "WPA1" not in security
        if kind(security) == "unsupported":
            raise WifiError(f"{ssid} uses a kind of login that Pixel Portal can't do.")
        if password is not None:
            if not isinstance(password, str) or not password.isprintable() or not password:
                raise WifiError("That password has characters a Wi-Fi password can't have.", True)
            if password != password.strip():     # nmcli's editor drops them
                raise WifiError("Passwords that start or end with a space aren't supported.", True)
            if not sae and not (8 <= len(password.encode()) <= 63 or re.fullmatch(r"[0-9a-fA-F]{64}", password)):
                raise WifiError("Wi-Fi passwords have at least 8 characters.", True)
        async with self._lock:
            dev, _ = await self._device()
            saved = await self._saved()
            before = next((s["uuid"] for s in saved if s["active"]), None)
            same = [s["uuid"] for s in saved if s["ssid"] == ssid]
            if password is None and same:
                new, target = None, next((u for u in same if u == before), same[0])
            else:
                if password is None and kind(security) == "password":
                    raise WifiError(f"{ssid} needs a password.", True)
                new = target = str(uuid.uuid4())
            try:
                if new:
                    await self._add(new, dev, ssid, password, sae, hidden)
                await self._up(target, dev, ssid)
            except BaseException:   # also when cancelled: never leave the Pi without its old network
                await asyncio.shield(self._undo(new, before, target, dev))
                raise
            if new:
                for old in same:    # replaced by the one that works
                    await self._nmcli("connection", "delete", "uuid", old)
        return f"Connected to {ssid}."

    async def _add(self, new: str, dev: str, ssid: str, password: str | None, sae: bool, hidden: bool) -> None:
        extra = ["802-11-wireless.hidden", "yes"] if hidden else []
        if password is not None:
            extra += ["802-11-wireless-security.key-mgmt", "sae" if sae else "wpa-psk"]
        # autoconnect only once it has worked: a wrong password must not compete with the old network
        code, _, err = await self._nmcli("connection", "add", "type", "wifi", "ifname", dev, "con-name", ssid, "ssid", ssid,
                                         "connection.uuid", new, "connection.autoconnect", "no", *extra)
        if code:
            log.warning("wifi add: %s", err.strip())
            raise WifiError("The Pi couldn't save that network.")
        if password is not None:
            # nmcli's editor takes the password from stdin. It echoes it, so its output is never logged,
            # and it reports success even when it fails, so read the password back.
            await self._nmcli("connection", "edit", "uuid", new,
                              stdin=f"set 802-11-wireless-security.psk {password}\nsave persistent\nquit\n")
            _, got, _ = await self._nmcli("-s", "-e", "no", "-g", "802-11-wireless-security.psk", "connection", "show", "uuid", new)
            if got.removesuffix("\n") != password:
                raise WifiError("The Pi couldn't save that password.", True)

    async def _up(self, target: str, dev: str, ssid: str) -> None:
        code, _, err = await self._nmcli("-w", str(self.wait), "connection", "up", "uuid", target, "ifname", dev,
                                         timeout=self.wait + 10)
        if not code:
            await self._nmcli("connection", "modify", "uuid", target, "connection.autoconnect", "yes")
            return
        _, state, _ = await self._nmcli("-g", "GENERAL.STATE", "device", "show", dev)
        log.warning("wifi join: %s (%s)", err.strip(), state.strip())
        low = err.lower()
        # the desktop's own password window can hold it at "need authentication" (60)
        if "secrets were required" in low or "psk" in low or state.startswith("60"):
            raise WifiError(f"{ssid} didn't accept the password.", True)
        if "could not be found" in low or "not available" in low or "no suitable device" in low:
            raise WifiError(f"{ssid} is out of range.")
        if "ip configuration" in low:
            raise WifiError(f"{ssid} let the Pi in but gave it no address. Restart the router and try again.")
        raise WifiError(f"Couldn't connect to {ssid}. Check the password, or move the Pi closer to the router.", True)

    async def _undo(self, new: str | None, before: str | None, target: str, dev: str) -> None:
        if new:
            await self._nmcli("connection", "delete", "uuid", new)
        if before and before != target:
            await self._nmcli("-w", str(self.wait), "connection", "up", "uuid", before, "ifname", dev, timeout=self.wait + 10)

    async def forget(self, ssid: Any) -> str:
        async with self._lock:
            same = [s["uuid"] for s in await self._saved() if s["ssid"] == ssid]
            for u in same:
                code, _, err = await self._nmcli("connection", "delete", "uuid", u)
                if code:
                    log.warning("wifi forget: %s", err.strip())
                    raise WifiError(f"The Pi couldn't forget {ssid}.")
        return f"Forgot {ssid}." if same else f"{ssid} wasn't saved."
