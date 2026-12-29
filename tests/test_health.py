"""Health page checks and Surprise me."""
import importlib
import os
import sys
import time

import pytest

from pixelportal import health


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


def test_power():
    states = [health.power(a)["state"] for a in ("throttled=0x0", "throttled=0x50000", "throttled=0x50005", "", None)]
    assert states == ["ok", "warn", "bad", "unknown", "unknown"]


def test_files(tmp_path):
    zone = tmp_path / "sys/class/thermal/thermal_zone0"
    zone.mkdir(parents=True)
    (tmp_path / "proc").mkdir()
    for milli, state in ((48312, "ok"), (72000, "warn"), (83000, "bad")):
        (zone / "temp").write_text(f"{milli}\n")
        assert health.temperature(tmp_path)["state"] == state
    assert "83 °C (181 °F)" in health.temperature(tmp_path)["value"]
    for free, state in ((500000, "ok"), (100000, "warn"), (30000, "bad")):
        (tmp_path / "proc/meminfo").write_text(f"MemTotal: 948000 kB\nMemFree: 1 kB\nMemAvailable: {free} kB\n")
        assert health.memory(tmp_path)["state"] == state
    for load, state in (("0.80", "ok"), ("6.10", "warn")):
        (tmp_path / "proc/loadavg").write_text(f"{load} 1 1 1/200 999\n")
        assert health.processor(tmp_path, 4)["state"] == state
    assert health.storage(tmp_path)["state"] in ("ok", "warn", "bad")
    for f in (health.temperature, health.memory, health.processor, health.storage):
        assert f(tmp_path / "nothing")["state"] == "unknown"


def test_wifi_clock_and_summary():
    assert [health.wifi(s, True, True)["state"] for s in (82, 40, 20, None)] == ["ok", "warn", "bad", "ok"]
    assert health.wifi(None, False, True)["state"] == "ok" and health.wifi(None, False, False)["state"] == "bad"
    assert [health.clock(s)["state"] for s in ("yes", "no", None)] == ["ok", "warn", "unknown"]
    assert health.checked("x", "X", lambda: 1 / 0)["state"] == "unknown"
    good, bad = health.item("a", "A", "1"), health.item("b", "B", "2", "bad", "Do this")
    assert health.summary([good]) == "Everything looks good." and health.summary([good, bad, bad]) == "2 things to look at."
    assert health.ago(125) == "2 min" and health.ago(7300) == "2 h 1 min" and health.ago(300000) == "3 days"


def test_health_api(client):
    assert until(lambda: client.hub.switch.connected)
    r = client.get("/api/health").json()
    items = {i["id"]: i for i in r["items"]}
    assert items["power"]["state"] == items["switch"]["state"] == "ok" and items["wifi"]["value"] == "Good, 82%"
    client.hub.fake_nmcli.active, was = None, client.hub.fake_nmcli.active
    assert client.get("/api/health").json()["items"]
    client.hub.fake_nmcli.active = was


def test_surprise_lands_on_another_console(client):
    client.post("/api/select/4")
    client.put("/api/ports/8", json={"hidden": True})
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        assert client.post("/api/surprise").status_code == 200
        client.post("/api/surprise")                                # a second tap changes nothing
        while (m := ws.receive_json())["type"] != "surprise":
            pass
        assert len(m["ride"]) == len(m["waits"]) and 2000 < sum(m["waits"]) < 6000
        assert m["ride"][-1] != 4 and 8 not in m["ride"] and all(a != b for a, b in zip(m["ride"], m["ride"][1:]))
        while (sel := ws.receive_json())["type"] != "selected":
            pass
    assert sel["source"] == "surprise" and sel["port"] == m["ride"][-1] == client.hub.active == client.hub.fake_switch.active
    client.put("/api/ports/8", json={"hidden": False})


def test_choosing_yourself_stops_the_ride(client):
    client.post("/api/surprise")
    client.post("/api/select/5")
    assert until(lambda: not client.hub.spinning)
    assert client.hub.active == 5 and not client.hub.surprised


def test_surprise_needs_a_choice(client):
    ports = client.hub.cfg.data["ports"]
    for p in ports[1:]:
        p["hidden"] = True
    assert client.post("/api/surprise").status_code == 400
    for p in ports:
        p["hidden"] = False
