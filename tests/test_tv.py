import asyncio
import copy
import shutil
import socket
import ssl
import subprocess

import pytest

from pixelportal import tv as tvmod
from pixelportal.config import DEFAULTS
from pixelportal.mocks import FakeLgTv


async def _setup(**fake_settings):
    fake = FakeLgTv()
    for k, v in fake_settings.items():
        setattr(fake, k, v)
    await fake.start()
    cfg, said = copy.deepcopy(DEFAULTS["tv"]), []

    async def tell(text, bad):
        said.append((text, bad))
    c = tvmod.TvControl(lambda: cfg, cfg.update, tell)
    c.settle, c.wake_seconds = .02, 3
    fake.attach(c)
    return fake, cfg, c, said


def run(coro):
    asyncio.run(asyncio.wait_for(coro, 20))


def test_pair_then_change_input():
    async def go():
        fake, cfg, c, said = await _setup(showing="com.webos.app.hdmi3")
        await c.pair("127.0.0.1", "Den TV")
        assert cfg["key"] == "fake-key" and cfg["input"] == "HDMI_3"      # it was showing us
        assert cfg["macs"] == ["aa:bb:cc:00:11:22", "aa:bb:cc:00:11:23"]
        assert "key" not in c.state()
        cfg["input"], fake.showing = "HDMI_2", "netflix"
        assert await c.start() and fake.showing == "com.webos.app.hdmi2" and fake.wakes == 0
        assert said[-1] == ("Den TV is on HDMI 2.", False)
        fake.asked.clear()
        assert await c.start() and "tv/switchInput" not in fake.asked     # already there: leave it alone
        assert fake.prompts == 1
        await fake.stop()
    run(go())


@pytest.mark.parametrize("off", [None, "Active Standby", "Suspend"])
def test_turns_on_then_changes_input(off):
    async def go():
        fake, cfg, c, said = await _setup()
        await c.pair("127.0.0.1")
        cfg["input"] = "HDMI_1"
        if off is None:
            await fake.turn_off()
        fake.state, fake.refusals, fake.home_after_start = off, 3, 2
        assert await c.start(), said
        assert fake.wakes and fake.state == "Active" and fake.showing == "com.webos.app.hdmi1"
        assert said[0][0].startswith("Turning on")
        await fake.stop()
    run(go())


def test_dark_screen_and_newer_firmware():
    async def go():
        fake, cfg, c, _ = await _setup(newer=True)
        await c.pair("127.0.0.1")
        cfg["input"], fake.state = "HDMI_1", "Screen Off"
        assert await c.start() and fake.state == "Active" and not fake.wakes
        await fake.stop()
    run(go())


def test_problems_are_explained():
    async def go():
        fake, cfg, c, said = await _setup(answer="no")
        with pytest.raises(tvmod.TvError, match="said no"):
            await c.pair("127.0.0.1")
        assert not c.paired
        for bad in ("", "tv.example.com", "8.8.8.8", None):
            with pytest.raises(tvmod.TvError):
                await c.pair(bad)
        fake.answer = "yes"
        await c.pair("127.0.0.1")
        assert not await c.start() and "Choose which" in said[-1][0]
        cfg["input"] = "HDMI_1"
        fake.key, before = "changed", fake.prompts       # TV was reset: say so, don't leave us waiting on a question
        assert not await c.start() and "forgotten" in said[-1][0] and fake.prompts > before
        fake.key = "fake-key"
        await fake.turn_off()

        async def nothing(*_):
            pass
        c.wake, c.wake_seconds = nothing, .1
        assert not await c.start() and "Turn on via Wi-Fi" in said[-1][0]
    run(go())


def test_many_taps_make_one_job():
    async def go():
        fake, cfg, c, _ = await _setup()
        c.console_picked()
        assert c._task is None                           # no TV connected: nothing happens
        await c.pair("127.0.0.1")
        cfg["input"] = "HDMI_1"
        c.console_picked()
        first = c._task
        c.console_picked()
        assert c._task is first and await first
        cfg["enabled"] = False
        c.console_picked()
        assert c._task is first
        await fake.stop()
    run(go())


def test_wake_packet():
    async def go():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        s.settimeout(2)
        await tvmod.wake("127.0.0.1", ["aa:bb:cc:00:11:22"], port=s.getsockname()[1])
        assert s.recv(200) == b"\xff" * 6 + bytes.fromhex("aabbcc001122") * 16
        s.close()
    run(go())
    assert tvmod.clean_mac("AA-BB-CC-00-11-22") == "aa:bb:cc:00:11:22"
    assert tvmod.clean_mac("") is None and tvmod.clean_mac("00:00:00:00:00:00") is None


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl to make a certificate")
def test_secure_connection_with_the_tvs_own_certificate(tmp_path):
    key, crt = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=LG", "-days", "2",
                    "-keyout", key, "-out", crt], check=True, capture_output=True)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(crt, key)

    async def go():
        fake = await FakeLgTv().start(tls)
        tv = tvmod.LgWebOs("127.0.0.1", "fake-key")
        tv.wss_port, tv.ws_port = fake.port, 1
        async with tv:
            assert await tv.power() == "on"
        await fake.stop()
    run(go())


@pytest.mark.parametrize("takes", ["direct", "alert"])
def test_picture_for_each_console(takes):
    async def go():
        fake, cfg, c, said = await _setup(showing="com.webos.app.hdmi1", takes=takes)
        await c.pair("127.0.0.1", "Den TV")
        assert c.state()["pictures"]
        c.console_picked("game")
        assert await c._task and fake.picture == "game" and said[-1] == ("Den TV is on HDMI 1.", False)
        fake.picture = "hdrStandard"                        # an HDR picture has its own set of modes
        c.console_picked("cinema")
        assert await c._task and fake.picture == "hdrCinema" and await c.picture_now() == "cinema"
        fake.asked.clear()
        c.console_picked(None)
        assert await c._task and fake.picture == "hdrCinema" and not [a for a in fake.asked if "ettings" in a]
        c.console_picked("vivid")
        first = c._task
        await asyncio.sleep(.03)
        c.console_picked("game")                            # changed your mind while it was busy
        assert c._task is first and await first and fake.picture == "hdrGame"
        await fake.stop()
    run(go())


def test_picture_picked_at_the_last_moment():
    async def go():
        fake, cfg, c, said = await _setup(showing="com.webos.app.hdmi1")
        await c.pair("127.0.0.1")
        tell = c.tell

        async def slow(text, bad):
            if c.wanted == "game":
                c.console_picked("vivid")                   # while the first one is being announced
            await tell(text, bad)
        c.tell = slow
        c.console_picked("game")
        assert await c._task and fake.picture == "vivid"
        await fake.stop()
    run(go())


def test_picture_refused():
    async def go():
        fake, cfg, c, said = await _setup(showing="com.webos.app.hdmi1", takes="never", picture="eco")
        await c.pair("127.0.0.1")
        c.console_picked("game")
        assert not await c._task and "wouldn't change its picture mode" in said[-1][0]
        with pytest.raises(tvmod.TvError, match="eco"):
            await c.picture_now()
        await fake.stop()
    run(go())


def test_tv_connected_before_pictures_existed():
    async def go():
        fake, cfg, c, _ = await _setup(showing="com.webos.app.hdmi1")
        cfg.update(host="127.0.0.1", key=fake.key, name="Old", macs=["aa:bb:cc:00:11:22"], input="HDMI_1",
                   inputs=[{"id": "HDMI_1", "label": "HDMI 1", "app": "com.webos.app.hdmi1"}])
        c.console_picked("game")                            # still works, without a question or an error
        assert await c._task and fake.picture == "normal" and not fake.prompts and not c.state()["pictures"]
        await c.pair("127.0.0.1")
        assert fake.prompts == 1 and cfg["name"] == "Old" and c.state()["pictures"]
        c.console_picked("game")
        assert await c._task and fake.picture == "game"
        assert "READ_SETTINGS" not in tvmod.registration("k", False)["payload"]["manifest"]["permissions"]
        await fake.stop()
    run(go())
