"""Power button: press/hold logic, input-device discovery, backlight, and the API."""
import asyncio
import importlib
import os
import struct
import sys

import pytest

from pixelportal import power


def run(coro):
    return asyncio.run(coro)


class Recorder:
    def __init__(self):
        self.calls = []

    async def short(self):
        self.calls.append("short")

    async def hold(self):
        self.calls.append("hold")

    async def holding(self, on, secs):
        self.calls.append(("holding", on))


def make_button(rec, hold=1.6):
    b = power.Button(rec.short, rec.hold, rec.holding, lambda: hold)
    b.short_max = 0.2
    b._uptime = lambda: 1000.0   # well past the boot grace period
    return b


async def hold_for(b, seconds):
    await b.press()
    await asyncio.sleep(seconds)
    await b.release()


def test_short_press():
    rec = Recorder()

    async def go():
        b = make_button(rec)
        await b.press()
        await asyncio.sleep(0.08)
        await b.release()
    run(go())
    assert rec.calls == ["short"]


def test_bounce_is_ignored():
    rec = Recorder()

    async def go():
        b = make_button(rec)
        await b.press()
        await b.release()
    run(go())
    assert rec.calls == []


def test_hold_runs_action():
    rec = Recorder()

    async def go():
        b = make_button(rec, hold=0.5)
        await b.press()
        await asyncio.sleep(0.8)
        await b.release()   # letting go after the action does nothing more
    run(go())
    assert rec.calls == [("holding", True), "hold"]


def test_letting_go_mid_hold_cancels():
    rec = Recorder()

    async def go():
        b = make_button(rec, hold=1.0)
        await b.press()
        await asyncio.sleep(0.4)
        await b.release()
        await asyncio.sleep(0.8)
    run(go())
    assert rec.calls == [("holding", True), ("holding", False)]


def test_find_button_by_key_capability(tmp_path):
    bits = struct.calcsize("l") * 8

    def dev(name, keys):
        mask = 0
        for k in keys:
            mask |= 1 << k
        words = []
        while mask:
            words.append(f"{mask & ((1 << bits) - 1):x}")
            mask >>= bits
        d = tmp_path / name / "device" / "capabilities"
        d.mkdir(parents=True)
        (d / "key").write_text(" ".join(reversed(words or ["0"])) + "\n")

    dev("event0", [30, 31, 32])               # a keyboard
    dev("event1", [])                          # touch screen (no keys)
    dev("event2", [power.KEY_PROG1])           # the gpio-key button
    assert power.find_button(sys_root=tmp_path) == power.Path("/dev/input/event2")
    assert power.find_button(keycode=200, sys_root=tmp_path) is None


def test_backlight_writes_bl_power(tmp_path):
    bl = tmp_path / "10-0045"
    bl.mkdir()
    (bl / "bl_power").write_text("0")
    b = power.Backlight(tmp_path)
    assert b.set(False) and (bl / "bl_power").read_text() == "4"
    assert b.set(True) and (bl / "bl_power").read_text() == "0"
    assert not power.Backlight(tmp_path / "none").set(False)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    os.environ["PIXELPORTAL_MOCK"] = "1"
    os.environ["PIXELPORTAL_DATA"] = str(tmp_path_factory.mktemp("data"))
    for m in [m for m in sys.modules if m.startswith("pixelportal")]:
        del sys.modules[m]
    app_mod = importlib.import_module("pixelportal.app")
    app_mod.hub.cfg.data["alexa"]["enabled"] = False
    from fastapi.testclient import TestClient
    with TestClient(app_mod.app) as c:
        c.hub = app_mod.hub
        yield c


def test_screen_toggle_api(client):
    st = client.get("/api/state").json()["power"]
    assert st["screen_on"] and st["short_press"] == "screen" and st["hold_action"] == "shutdown"
    assert client.post("/api/button", json={"press": "short"}).json()["screen_on"] is False
    assert client.get("/api/state").json()["power"]["screen_on"] is False
    # choosing a console wakes the screen
    client.post("/api/select/2")
    assert client.get("/api/state").json()["power"]["screen_on"] is True
    assert client.post("/api/screen", json={"on": False}).json()["screen_on"] is False
    assert client.post("/api/screen", json={}).json()["screen_on"] is True


def test_power_settings(client):
    assert client.put("/api/settings/power", json={"short_press": "none"}).status_code == 200
    client.post("/api/button", json={"press": "short"})
    assert client.get("/api/state").json()["power"]["screen_on"] is True
    assert client.put("/api/settings/power", json={"hold_action": "explode"}).status_code == 400
    assert client.put("/api/settings/power", json={"hold_seconds": 99}).json()["hold_seconds"] == 10
    assert client.post("/api/button", json={"press": "sideways"}).status_code == 400
    client.put("/api/settings/power", json={"short_press": "screen", "hold_seconds": 3})


# ---------------------------------------------------------------- boot-loop protection
def test_no_hold_action_right_after_boot():
    rec = Recorder()

    async def go():
        b = make_button(rec, hold=0.5)
        b._uptime = lambda: 20.0
        await hold_for(b, 0.8)
        return b
    b = run(go())
    assert "hold" not in rec.calls
    assert "booted" in b.hold_blocked()


def test_button_down_at_startup_is_ignored_until_released():
    """A pin stuck low would otherwise mean: boot, hold, shut down, wake (GPIO3), boot..."""
    rec = Recorder()

    async def go():
        b = make_button(rec, hold=0.5)
        b.armed = False                       # what _read() does if the key is down at startup
        b.problem = "held down when Pixel Portal started"
        await b.press()
        await asyncio.sleep(0.8)
        assert "hold" not in rec.calls        # stuck: never shuts down
        await b.release()                     # once it lets go, it works normally
        assert b.armed and b.problem is None
        await hold_for(b, 0.8)
    run(go())
    assert rec.calls.count("hold") == 1


def test_chattering_button_is_switched_off():
    rec = Recorder()

    async def go():
        b = make_button(rec)
        for _ in range(power.CHATTER_PRESSES + 5):
            await b.press()
            await asyncio.sleep(0.04)
            await b.release()
        return b
    b = run(go())
    assert b.disabled and "loose wire" in b.problem
    assert rec.calls.count("short") == power.CHATTER_PRESSES - 1


def test_key_is_down_handles_bad_fd():
    assert power.key_is_down(-1) is None


def test_start_never_raises(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("weird sysfs")
    monkeypatch.setattr(power, "find_button", boom)
    monkeypatch.setattr(power.sys, "platform", "linux")
    b = make_button(Recorder())
    b.start()
    assert b.device is None


def test_safe_mode_after_repeated_failed_starts(tmp_path, monkeypatch):
    from pixelportal import safety
    monkeypatch.delenv("PIXELPORTAL_SAFE", raising=False)
    f = tmp_path / "startup.json"
    results = [safety.begin(f) for _ in range(safety.SAFE_AFTER + 1)]
    assert results == [False] * safety.SAFE_AFTER + [True]
    run(safety.mark_healthy(f, after=0))      # stayed up: back to normal next time
    assert safety.begin(f) is False
    f.write_text("garbage")
    assert safety.begin(f) is False


def test_clean_exit_resets_the_crash_count(tmp_path, monkeypatch):
    from pixelportal import safety
    monkeypatch.delenv("PIXELPORTAL_SAFE", raising=False)
    f = tmp_path / "startup.json"
    for _ in range(safety.SAFE_AFTER):   # stop/start several times in a row...
        safety.begin(f)
        safety.clean_exit(f)             # ...each one a normal stop
    assert safety.begin(f) is False


def test_volume_parses_wpctl_and_amixer(monkeypatch):
    from pixelportal.audio import Volume

    async def go(replies):
        v = Volume()
        v.fake = False

        async def fake_run(*cmd):
            for key, reply in replies.items():
                if " ".join(cmd).startswith(key):
                    return reply
            return 1, ""
        v._run = fake_run
        return await v.get()

    pw = run(go({"wpctl get-volume": (0, "Volume: 0.45 [MUTED]\n")}))
    assert pw == {"ok": True, "backend": "pipewire", "volume": 45, "muted": True}
    alsa = run(go({"amixer scontrols": (0, "Simple mixer control 'PCM',0\n"),
                   "amixer -M get PCM": (0, "  Mono: Playback -2000 [72%] [-20.00dB] [on]\n")}))
    assert alsa == {"ok": True, "backend": "alsa", "volume": 72, "muted": False}
    assert run(go({}))["ok"] is False
