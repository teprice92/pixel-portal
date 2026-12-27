import asyncio
import copy

import pytest

from pixelportal import scaler as sc
from pixelportal.config import DEFAULTS
from pixelportal.mocks import FakeMorph, FakeTink


async def _tell(*_):
    pass


def control(kind, fake, **extra):
    cfg = {**copy.deepcopy(DEFAULTS["scaler"]), "kind": kind, "serial": "/dev/fake-tink", **extra}
    said = []

    async def tell(text, bad):
        said.append((text, bad))
    c = sc.ScalerControl(lambda: cfg, tell)
    c.kinds = {kind: fake.client(sc.KINDS[kind])}
    return c, cfg, said


async def finish(c):
    while c._task and not c._task.done():
        await asyncio.sleep(.01)


def test_morph():
    async def go():
        fake = await FakeMorph().start()
        fake.password = "it's a pass"
        c, cfg, said = control("morph", fake, password="it's a pass")
        assert "4.1.8" in await c.do(lambda d: d.check())
        await c.do(lambda d: d.press("menu"))
        await c.do(lambda d: d.press("up", True))
        assert fake.pressed == ["o/0", "u/1"]
        for fake.tickets in (True, False):
            r = await c.do(lambda d: d.presets())
            assert r["files"] == ["N64.ini", "Saturn RGB.ini"] and r["folders"] == ["Auto", "CRT looks"]
        # a preset with a space, dropped once because the picture changed: put back
        fake.forget_next = True
        c.console_picked({"scaler": {"morph": "/sdcard/presets/Saturn RGB.ini"}})
        await finish(c)
        assert fake.loaded == "/sdcard/presets/Saturn RGB.ini" and len(fake.applied) == 2
        assert said == [("Morph preset: Saturn RGB.", False)]
        # no preset, or turned off: leave it alone
        c.console_picked({"scaler": {"morph": None}})
        cfg["enabled"] = False
        c.console_picked({"scaler": {"morph": "/sdcard/presets/N64.ini"}})
        await finish(c)
        assert len(fake.applied) == 2
        cfg["enabled"] = True
        c.console_picked({"scaler": {"morph": "/sdcard/presets/Gone.ini"}})
        await finish(c)
        assert c.bad and "Gone.ini" in c.status
        cfg["password"] = "wrong"
        with pytest.raises(sc.ScalerError, match="refused the login"):
            await c.do(lambda d: d.check())
        assert "wrong" not in str(c.state()) and c.state()["has_password"]
        await fake.stop()
        with pytest.raises(sc.ScalerError, match="No Morph answers"):
            await c.do(lambda d: d.check())
    asyncio.run(go())


def test_retrotink():
    async def go():
        fake = FakeTink()
        c, cfg, said = control("retrotink", fake)
        assert "1.75" in await c.do(lambda d: d.check())
        assert (await c.kinds["retrotink"].find())["older"] is False
        c.console_picked({"scaler": {"retrotink": 3}})
        await finish(c)
        assert fake.heard[-1] == "remote prof3" and said == [("RetroTINK profile 3.", False)]
        # asleep: wakes it, waits until it listens, then loads
        fake.on, fake.heard[:] = False, []
        await c.do(lambda d: d.load(5))
        assert fake.on and fake.heard[0] == "remote prof5" and fake.heard[1] == "pwr on" and fake.heard[-1] == "remote prof5"
        # a menu press that only wakes it isn't sent again
        fake.on, fake.heard[:] = False, []
        await c.do(lambda d: d.press("menu"))
        assert fake.heard.count("remote menu") == 1
        # older firmware: other speed, no answers
        fake.baud = 115_200
        with pytest.raises(sc.ScalerError, match="isn't answering"):
            await c.do(lambda d: d.check())
        cfg["older"] = True
        await c.do(lambda d: d.load(7))
        assert fake.heard[-1] == "remote prof7"
        fake.plugged = False
        c.console_picked({"scaler": {"retrotink": 1}})
        await finish(c)
        assert c.bad and "isn't plugged" in c.status
    asyncio.run(go())


def test_checks_what_it_is_given():
    assert sc.clean_host(" Morph4K.local ") == "morph4k.local"
    for bad in ("example.com", "8.8.8.8", "morph.local/x", "a@b.local"):
        with pytest.raises(sc.ScalerError):
            sc.clean_host(bad)
    assert sc.clean_preset("-") == "-" and sc.clean_preset("") is None
    for bad in ("/sdcard/presets/../fw/x.ini", "/etc/x.ini", "/sdcard/a.txt", "/sdcard/a?b.ini"):
        with pytest.raises(sc.ScalerError):
            sc.clean_preset(bad)
    for bad in (0, 13, "3", True):
        with pytest.raises(sc.ScalerError):
            sc.clean_profile(bad)
    c = sc.ScalerControl(lambda: DEFAULTS["scaler"], _tell)
    with pytest.raises(sc.ScalerError, match="Choose your upscaler"):
        c.device()
