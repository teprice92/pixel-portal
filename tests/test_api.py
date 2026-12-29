"""End-to-end API test in mock mode (fake switch + fake lights)."""
import importlib
import os
import sys

import pytest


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


def test_select_switches_and_lights(client):
    r = client.post("/api/select/3")
    assert r.status_code == 200 and r.json()["active"] == 3
    assert client.hub.fake_switch.active == 3
    assert client.get("/api/state").json()["active"] == 3


def test_bad_port(client):
    assert client.post("/api/select/9").status_code == 400


def test_rename_port_and_validation(client):
    r = client.put("/api/ports/2", json={"name": "Super Famicom", "color": "not-a-color", "console": "snes"})
    assert r.json()["name"] == "Super Famicom" and r.json()["color"] is None


def test_settings_and_reset(client):
    client.put("/api/settings/lights", json={"mode": "solo"})
    assert client.get("/api/state").json()["lights"]["mode"] == "solo"
    assert client.put("/api/settings/lights", json={"mode": "disco"}).status_code == 400
    assert client.post("/api/system/factory-reset", json={}).status_code == 400
    assert client.post("/api/system/factory-reset", json={"confirm": "RESET"}).json()["ok"]
    assert client.get("/api/state").json()["lights"]["mode"] == "spotlight"


def test_themes_and_consoles_listed(client):
    ids = {t["id"] for t in client.get("/api/themes").json()}
    assert {"pixel-portal", "neon-arcade"} <= ids
    assert any(c["id"] == "xbox360" for c in client.get("/api/consoles").json())


def test_upload_rejects_non_images(client):
    assert client.post("/api/upload", json={"data": "data:text/html;base64,PGh0bWw+"}).status_code == 400
    png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    r = client.post("/api/upload", json={"data": png})
    assert r.status_code == 200
    got = client.get(r.json()["url"])
    assert got.status_code == 200 and "default-src 'none'" in got.headers["content-security-policy"]


def test_performance_setting_validated(client):
    assert client.put("/api/settings/ui", json={"performance": "turbo"}).status_code == 400
    assert client.put("/api/settings/ui", json={"performance": "lite"}).json()["performance"] == "lite"


def test_pi_volume_api(client):
    v = client.get("/api/volume").json()
    assert v["ok"] and v["backend"] == "mock"
    assert client.put("/api/volume", json={"volume": 135}).json()["volume"] == 100
    r = client.put("/api/volume", json={"volume": 30, "muted": True}).json()
    assert r["volume"] == 30 and r["muted"] is True
    assert client.put("/api/volume", json={"volume": "loud"}).status_code == 400


def test_network_info_has_url_and_qr(client):
    n = client.get("/api/network").json()
    assert set(n) >= {"urls", "url", "qr", "local_name"}
    if n["url"]:                      # containers without a network may have none
        assert n["url"].startswith("http://") and n["url"].endswith(":8080/")
        assert n["qr"].startswith("<svg")


def test_select_tells_other_screens_who_switched(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()   # initial state
        assert client.post("/api/select/2", headers={"X-Client-Id": "phone-123"}).status_code == 200
        for _ in range(10):
            msg = ws.receive_json()
            if msg.get("type") == "selected":
                break
        assert msg == {"type": "selected", "port": 2, "source": "touch", "client": "phone-123"}


def test_switch_reset(client):
    r = client.post("/api/switch/reset").json()
    assert r["ok"] and f"input {client.hub.fake_switch.active}." in r["message"]
    client.hub.fake_switch.stuck = True
    r = client.post("/api/switch/reset").json()
    assert not r["ok"] and "wait 10 seconds" in r["message"]
    client.hub.fake_switch.stuck = False
    assert client.post("/api/switch/reset").json()["ok"]


def test_tv_follows_a_console_pick(client):
    import time
    assert client.post("/api/tv/test").json()["ok"] is False
    host = client.post("/api/tv/discover").json()["tvs"][0]["host"]
    assert client.post("/api/tv/pair", json={"host": host, "name": "Den"}).json()["ok"]
    assert client.put("/api/settings/tv", json={"input": "HDMI_9"}).status_code == 400
    out = client.put("/api/settings/tv", json={"input": "HDMI_2", "host": "10.0.0.1", "key": "x"})
    assert out.json()["host"] == host and "fake-key" not in out.text + client.get("/api/state").text
    client.post("/api/select/4")
    for _ in range(50):
        if client.hub.fake_tv.showing.endswith("hdmi2"):
            break
        time.sleep(.05)
    assert client.hub.fake_tv.showing == "com.webos.app.hdmi2"
    client.post("/api/tv/forget")
    assert not client.get("/api/state").json()["tv"]["paired"] and not client.hub.cfg.data["tv"]["key"]


def test_upscaler(client):
    import time
    hub = client.hub

    def until(fn):
        end = time.monotonic() + 6
        while not fn() and time.monotonic() < end:
            time.sleep(.02)
        return fn()
    r = client.put("/api/settings/scaler", json={"kind": "morph", "password": "", "serial": "/dev/sda"})
    assert r.status_code == 200 and "password" not in r.json() and r.json()["serial"] == ""
    assert client.put("/api/settings/scaler", json={"host": "example.com"}).status_code == 400
    assert client.put("/api/settings/scaler", json={"kind": "toaster"}).status_code == 400
    assert client.post("/api/scaler/test").json()["ok"]
    assert "N64.ini" in client.get("/api/scaler/presets").json()["files"]
    assert client.put("/api/ports/4", json={"scaler": {"morph": "/etc/passwd"}}).status_code == 400
    p = client.put("/api/ports/4", json={"scaler": {"morph": "/sdcard/presets/N64.ini"}}).json()
    assert p["scaler"] == {"morph": "/sdcard/presets/N64.ini", "retrotink": None}
    client.post("/api/select/4")
    assert until(lambda: hub.fake_morph.loaded == "/sdcard/presets/N64.ini")
    assert client.post("/api/scaler/button", json={"button": "menu"}).json()["ok"]
    assert client.post("/api/scaler/button", json={"button": "self-destruct"}).status_code == 400

    # a console plugged into the upscaler: the switch stays put, and polling it doesn't take over
    client.put("/api/settings/scaler", json={"kind": "retrotink"})
    assert client.post("/api/scaler/find").json()["ok"]
    client.put("/api/ports/5", json={"direct": True, "scaler": {"retrotink": 2}})
    client.post("/api/select/5")
    assert until(lambda: "remote prof2" in hub.fake_tink.heard)
    assert hub.fake_switch.active == 4
    time.sleep(2.5)
    assert client.get("/api/state").json()["active"] == 5
    # someone presses the switch's own button: the app follows
    hub.fake_switch.active = 6
    assert until(lambda: client.get("/api/state").json()["active"] == 6)


def test_wifi_only_on_the_pi(client):
    assert client.get("/api/wifi").status_code == 403       # the test client isn't 127.0.0.1
    assert client.post("/api/wifi/join", json={"ssid": "Arcade"}).status_code == 403
    from fastapi.testclient import TestClient
    here = TestClient(client.app, client=("127.0.0.1", 5000))
    assert here.get("/api/wifi").json()["current"] == "Arcade"
    r = here.post("/api/wifi/join", json={"ssid": "Upstairs", "password": "nope-nope"}).json()
    assert not r["ok"] and r["password"]


def test_input_turned_off(client):
    client.post("/api/select/1")
    assert client.put("/api/ports/7", json={"hidden": True}).json()["hidden"]
    r = client.post("/api/select/7")
    assert r.status_code == 400 and client.hub.fake_switch.active == 1
    for i in (2, 3, 4, 5, 6, 8):
        client.put(f"/api/ports/{i}", json={"hidden": True})
    assert client.put("/api/ports/1", json={"hidden": True}).status_code == 400     # the last one stays
    for i in range(2, 9):
        client.put(f"/api/ports/{i}", json={"hidden": False})
    assert client.post("/api/select/7").status_code == 200


def test_casing(client):
    assert "ocean" in [c["id"] for c in client.get("/api/casings").json()]
    assert client.put("/api/ports/6", json={"casing": "ocean"}).json()["casing"] == "ocean"
    assert client.put("/api/ports/6", json={"casing": "../x"}).json()["casing"] is None


def test_exit_to_desktop_is_for_the_pi_only(client):
    assert client.post("/api/system/desktop").status_code == 403      # the test client isn't on this machine


def test_desktop_shortcuts(client, tmp_path):
    from pixelportal import system
    system.write_shortcuts(tmp_path, tmp_path / "Desktop")
    icon = (tmp_path / "Desktop" / "pixelportal.desktop").read_text()
    entry = tmp_path / ".local/share/applications/pixelportal.desktop"
    assert f"URL={entry}" in icon and "deploy/kiosk.sh" in entry.read_text()


def test_home_screen_app(client):
    page = client.get("/").text
    m = client.get("/manifest.json").json()
    assert m["display"] == "standalone" and 'href="manifest.json"' in page
    for path in [i["src"] for i in m["icons"]] + ["img/app-180.png"]:
        r = client.get(f"/{path}")
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
        size = int.from_bytes(r.content[16:20], "big")
        assert str(size) in path and size == int.from_bytes(r.content[20:24], "big")


def test_android_app_download(client):
    import io
    import re
    import zipfile
    from pathlib import Path
    r = client.get("/app/pixel-portal.apk")
    assert r.status_code == 200 and r.headers["content-type"] == "application/vnd.android.package-archive"
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert {"AndroidManifest.xml", "classes.dex"} <= set(z.namelist())
    gradle = (Path(__file__).resolve().parents[1] / "android/app/build.gradle").read_text()
    assert client.get("/app/version.json").json()["version"] == re.search(r'versionName = "([^"]+)"', gradle).group(1)
    n = client.get("/api/network").json()
    assert not n["url"] or n["app_url"] == n["url"] + "#get-app"


def test_auto_detect(client):
    from pixelportal.app import hub
    assert client.get("/api/state").json()["switch"]["auto_detect"] is None
    sent = []

    async def ok(on):
        sent.append(on)

    async def dead(on):
        raise OSError("no route")

    real = hub.switch.set_auto_detect
    try:
        hub.switch.set_auto_detect = ok
        assert client.put("/api/settings/switch", json={"auto_detect": False}).status_code == 200
        hub.switch.set_auto_detect = dead
        assert client.put("/api/settings/switch", json={"auto_detect": True}).status_code == 502
    finally:
        hub.switch.set_auto_detect = real
    assert sent == [False] and client.get("/api/state").json()["switch"]["auto_detect"] is False
