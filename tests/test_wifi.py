import asyncio

import pytest

from pixelportal import wifi as w
from pixelportal.mocks import FakeNmcli

HOME = "00000000-0000-4000-8000-000000000001"


def setup():
    fake, wifi = FakeNmcli(), w.Wifi()
    wifi._exec = fake.exec
    return fake, wifi


def test_reads_nmcli():
    assert w.split(r" :Home\: Net\\5:82:WPA1 WPA2") == [" ", "Home: Net\\5", "82", "WPA1 WPA2"]
    assert [w.kind(s) for s in ("", "--", "WPA2", "WPA3", "WEP", "WPA2 802.1X")] == \
        ["open", "open", "password", "password", "unsupported", "unsupported"]


def test_look_join_forget():
    async def go():
        fake, wifi = setup()
        r = await wifi.look()
        assert r["current"] == "Arcade" and [n["ssid"] for n in r["networks"]] == ["Arcade", "Café: Free\\Wi-Fi", "Office", "Upstairs"]
        assert r["networks"][0]["saved"] and r["networks"][0]["signal"] == 82
        # wrong password: says so, cleans up, and goes back
        with pytest.raises(w.WifiError, match="didn't accept") as e:
            await wifi.join("Upstairs", "wrong password")
        assert e.value.password and fake.active == HOME and list(fake.saved) == [HOME]
        # right one, with symbols and a space; never on a command line
        assert await wifi.join("Upstairs", "p@ss w0rd!#") == "Connected to Upstairs."
        assert fake.saved[fake.active] == {"ssid": "Upstairs", "psk": "p@ss w0rd!#", "auto": "yes"}
        assert not any("p@ss" in a or "wrong password" in a for c in fake.calls for a in c)
        # saved: no password needed. A new password replaces the saved one only if it works
        await wifi.join("Arcade")
        assert fake.active == HOME
        fake.air[0] = ("Arcade", 82, "WPA2", "changed-it")
        with pytest.raises(w.WifiError):
            await wifi.join("Arcade")
        await wifi.join("Arcade", "changed-it")
        assert HOME not in fake.saved and [c["ssid"] for c in fake.saved.values()].count("Arcade") == 1
        await wifi.join("Café: Free\\Wi-Fi")
        assert await wifi.forget("Arcade") == "Forgot Arcade."
        with pytest.raises(w.WifiError, match="out of range"):
            await wifi.join("Hidden", "long enough", hidden=True)
        for args in (("Upstairs", "short"), ("Upstairs", " spaces ok? "), ("Upstairs", "a\nquit\nxxxx"), ("", None), ("x" * 33, None), ("Office", "whatever1"), (None, None)):
            with pytest.raises(w.WifiError):
                await wifi.join(*args)
    asyncio.run(go())


def test_permission():
    async def go():
        fake, wifi = setup()
        fake.allowed = False                        # no polkit rule yet: uses sudo
        await wifi.join("Upstairs", "p@ss w0rd!#")
        assert any(c[0] == "sudo" for c in fake.calls)
        fake, wifi = setup()
        fake.allowed, real = False, fake.exec

        async def no_sudo(cmd, *a):
            return (1, "", "sudo: a password is required") if cmd[0] == "sudo" else await real(cmd, *a)
        wifi._exec = no_sudo
        with pytest.raises(w.WifiError, match="install.sh"):
            await wifi.join("Upstairs", "p@ss w0rd!#")
    asyncio.run(go())


def test_wifi_off():
    async def go():
        fake, wifi = setup()
        fake.on = False
        assert not (await wifi.look())["on"]
        await wifi.turn_on()
        assert (await wifi.look())["on"]
    asyncio.run(go())
