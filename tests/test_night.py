"""Done button, night mode and console notes."""
import asyncio
import importlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from pixelportal.config import clean_notes
from pixelportal.night import is_night
from pixelportal.power import Backlight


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


def until(check, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(.05)
    return False


def lit(client):
    return [d for d in client.hub.lights._sent.values() if d.get("on")]


def at(hour, minute=0):
    return datetime(2026, 1, 1, hour, minute)


def test_schedule():
    late = {"mode": "auto", "start": "22:00", "end": "07:00"}
    assert [is_night(late, at(*t)) for t in ((21, 59), (22,), (0,), (6, 59), (7,))] == [False, True, True, True, False]
    day = {"mode": "auto", "start": "13:00", "end": "14:30"}
    assert [is_night(day, at(*t)) for t in ((12, 59), (13,), (14, 29), (14, 30))] == [False, True, True, False]
    assert not is_night({**late, "end": "22:00"}, at(22)) and not is_night({**late, "start": "soon"}, at(23))
    assert is_night({"mode": "on"}) and not is_night({**late, "mode": "off"}, at(23))


def test_backlight_dims_and_goes_back(tmp_path):
    d = tmp_path / "panel"
    d.mkdir()
    (d / "bl_power").write_text("0")
    (d / "max_brightness").write_text("31\n")
    (d / "brightness").write_text("25\n")
    b = Backlight(tmp_path)
    assert b.dim(30) and (d / "brightness").read_text() == "9"
    assert b.dim(10) and (d / "brightness").read_text() == "3"
    assert b.dim(None) and (d / "brightness").read_text() == "25"
    (d / "brightness").write_text("9")          # left dark by a crash
    b = Backlight(tmp_path)
    assert b.dim(30) and b.dim(None) and (d / "brightness").read_text() == "31"
    assert not Backlight(tmp_path / "none").dim(30)


def test_done_and_back(client):
    client.post("/api/tv/pair", json={"host": "127.0.0.1"})
    client.put("/api/settings/tv", json={"input": "HDMI_2"})
    tv = client.hub.fake_tv
    client.post("/api/select/2")
    assert until(lambda: tv.showing.endswith("hdmi2") and lit(client) and client.hub.tv._task.done())
    switched = client.hub.fake_switch.active

    client.post("/api/done")
    s = client.get("/api/state").json()
    assert s["asleep"] and not s["power"]["screen_on"] and not lit(client)
    assert until(lambda: tv.state == "Active Standby")
    assert client.hub.fake_switch.active == switched and s["active"] == 2

    client.post("/api/screen", json={"on": True})           # touching the screen doesn't light up the room
    assert client.get("/api/state").json()["asleep"] and not lit(client)
    client.post("/api/select/3")
    assert until(lambda: tv.state == "Active" and lit(client))
    assert not client.get("/api/state").json()["asleep"]
    assert until(lambda: client.hub.tv._task.done(), 20)


def test_done_leaves_a_busy_tv_alone_and_follows_settings(client):
    tv = client.hub.fake_tv
    tv.showing = "netflix"
    client.put("/api/settings/done", json={"screen": False, "lights": False})
    client.post("/api/done")
    assert until(lambda: client.hub.tv._task.done())
    s = client.get("/api/state").json()
    assert tv.state == "Active" and "something else" in s["tv"]["status"]
    assert s["power"]["screen_on"] and not s["asleep"] and lit(client)
    client.put("/api/settings/done", json={"screen": True, "lights": True})


def test_picking_a_console_beats_turning_off(client):
    async def go():
        off = client.hub.tv.turn_off()
        on = client.hub.tv.start()
        assert off is not on
        return await on
    tv = client.hub.fake_tv
    tv.showing = "com.webos.app.hdmi2"
    assert client.portal.call(go) and tv.state == "Active"


def test_button_can_mean_done(client):
    client.put("/api/settings/power", json={"short_press": "done"})
    client.put("/api/settings/done", json={"tv": False})
    client.post("/api/button", json={"press": "short"})
    assert client.get("/api/state").json()["asleep"]
    client.post("/api/button", json={"press": "short"})
    assert client.get("/api/state").json()["power"]["screen_on"]
    client.put("/api/settings/lights", json={"mode": "spotlight"})      # asking for light wakes them
    assert not client.get("/api/state").json()["asleep"]
    client.put("/api/settings/power", json={"short_press": "screen"})


def test_night_dims_lights_and_silences_the_switch(client):
    said = []

    async def buzzer(on):
        said.append(on)
    client.hub.switch.set_buzzer = buzzer
    client.post("/api/select/1")
    assert until(lambda: {d["brightness"] for d in lit(client)} == {100})
    assert until(lambda: client.hub.switch.connected)
    client.put("/api/settings/night", json={"mode": "on", "lights": 40})
    s = client.get("/api/state").json()["night"]
    assert s["active"] and not s["screen_dimmed"]           # no real backlight here: the page dims itself
    assert {d["brightness"] for d in lit(client)} == {40} and said[-1:] == [False]
    client.put("/api/settings/switch", json={"buzzer": True})
    assert said[-1] is False                                 # still night
    client.put("/api/settings/night", json={"mode": "off"})
    assert {d["brightness"] for d in lit(client)} == {100} and said[-1] is True
    assert client.get("/api/state").json()["lights"]["brightness"] == 100


def test_night_settings_checked(client):
    for bad in ({"mode": "maybe"}, {"start": "25:00"}, {"end": "7"}, {"screen": "dark"}):
        assert client.put("/api/settings/night", json=bad).status_code == 400
    assert client.put("/api/settings/night", json={"screen": 0}).json()["screen"] == 5


def test_notes(client):
    notes = [{"title": "Pair", "text": "Hold  Share\n+ PS", "x": 1}, {"title": " "}, "junk"]
    port = client.put("/api/ports/4", json={"notes": notes}).json()
    assert port["notes"] == [{"title": "Pair", "text": "Hold Share + PS"}]
    client.put("/api/ports/4", json={"name": "N64"})
    saved = client.get("/api/backup").json()
    assert saved["config"]["ports"][3]["notes"] == port["notes"]
    from pixelportal import backup
    saved["config"]["ports"][3]["notes"].append({"title": ["bad"], "text": "x" * 999})
    new, _ = backup.read(saved, client.hub.cfg.data)
    assert new["ports"][3]["notes"][0] == port["notes"][0] and len(new["ports"][3]["notes"][1]["text"]) == 240
    assert clean_notes("no") == [] and len(clean_notes([{"text": "a"}] * 50)) == 20


def test_ready_made_notes_fit(client):
    root = Path(__file__).resolve().parents[1]
    ids = {c["id"] for c in json.loads((root / "consoles/consoles.json").read_text(encoding="utf-8"))["consoles"]}
    tips = client.get("/api/tips").json()
    assert tips
    for t in tips:
        assert set(t.get("consoles", [])) <= ids
        assert clean_notes([t]) == [{"title": t["title"], "text": t["text"]}]


def test_picking_a_console_sets_the_tv_picture(client):
    tv = client.hub.fake_tv
    assert client.put("/api/ports/2", json={"tv_picture": "cinema"}).json()["tv_picture"] == "cinema"
    assert client.put("/api/ports/3", json={"tv_picture": ["x"]}).json()["tv_picture"] is None
    client.post("/api/select/2")
    assert until(lambda: tv.picture == "cinema", 20) and until(lambda: client.hub.tv._task.done(), 20)
    assert client.get("/api/tv/picture").json() == {"picture": "cinema"}
    assert client.get("/api/backup").json()["config"]["ports"][1]["tv_picture"] == "cinema"
