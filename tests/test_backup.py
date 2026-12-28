import copy
import json

import pytest
from test_api import client  # noqa: F401 - fixture

PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="


@pytest.fixture
def quiet(client, monkeypatch):  # noqa: F811
    from pixelportal import system
    monkeypatch.setattr(system, "schedule_restart", lambda *a: client.__dict__.__setitem__("restarted", True))
    before = copy.deepcopy(client.hub.cfg.data)
    yield client
    client.hub.cfg.data = before


def test_round_trip_without_secrets(quiet):
    c, cfg = quiet, quiet.hub.cfg
    from pixelportal.config import UPLOADS_DIR
    name = c.post("/api/upload", json={"data": PNG}).json()["file"]
    c.put("/api/ports/2", json={"name": "Skeleton", "console": "xbox", "casing": "smoke", "image": name})
    cfg.data["tv"].update(host="192.168.1.50", key="TVKEY123")
    cfg.data["scaler"].update(host="morph", password="hunter22")
    cfg.data["lights"]["devices"] = {"AA:BB": {"ip": "1.2.3.4", "sku": "H1", "name": "Shelf"}}
    r = c.get("/api/backup")
    assert "attachment" in r.headers["content-disposition"]
    assert "TVKEY123" not in r.text and "hunter22" not in r.text
    saved = r.json()

    (UPLOADS_DIR / name).unlink()
    cfg.reset()                                     # a new SD card
    assert c.post("/api/restore", json=saved).json()["ok"] and c.restarted
    port = cfg.data["ports"][1]
    assert (port["name"], port["casing"], port["image"]) == ("Skeleton", "smoke", name)
    assert (UPLOADS_DIR / name).exists()
    assert cfg.data["lights"]["devices"]["AA:BB"]["name"] == "Shelf"
    assert cfg.data["tv"]["key"] == ""
    assert json.loads(cfg.path.read_text()) == cfg.data
    assert cfg.path.with_suffix(".before-restore.json").exists()

    cfg.data["tv"]["key"] = "NEW"                   # same TV: stays paired. Another address: not
    c.post("/api/restore", json=saved)
    assert cfg.data["tv"]["key"] == "NEW"
    saved["config"]["tv"]["host"] = "10.0.0.66"
    c.post("/api/restore", json=saved)
    assert cfg.data["tv"]["key"] == ""


def test_bad_files_change_nothing(quiet):
    before = copy.deepcopy(quiet.hub.cfg.data)
    good = quiet.get("/api/backup").json()
    for bad in ({}, {"app": "other"}, {**good, "format": 99}, {**good, "config": {}},
                {**good, "images": {"0123456789ab.png": "%%%"}}):
        assert quiet.post("/api/restore", json=bad).status_code == 400
    assert quiet.hub.cfg.data == before


def test_odd_values_are_dropped(quiet):
    good = quiet.get("/api/backup").json()
    good["config"]["switch"].update(port="lots", junk=1)
    good["config"]["ports"][0].update(name=["x"], image="../config.json", scaler="no")
    good["config"]["system"] = {"update_remote": "evil"}
    good["images"] = {"../evil.png": "AAAA"}
    assert quiet.post("/api/restore", json=good).status_code == 200
    d = quiet.hub.cfg.data
    assert d["switch"]["port"] == 5000 and "junk" not in d["switch"]
    assert d["ports"][0]["name"] == "NES" and d["ports"][0]["image"] is None and isinstance(d["ports"][0]["scaler"], dict)
    assert d["system"]["update_remote"] == "origin"


def test_games_link_follows_the_console(quiet):
    hub = quiet.hub
    was = hub.active
    try:
        for console, end in (("ps2", "#games=ps2"), ("gamecube", "#games=gc"), ("xbox360", "#games=x360"), ("other", "#games")):
            hub.active = 2
            hub.cfg.data["ports"][1]["console"] = console
            assert quiet.get("/api/games").json()["url"]== "https://pour-decisions-sepia.vercel.app/" + end
            assert quiet.get("/api/state").json()["games"]["link"].endswith(end)
        hub.active = None
        assert hub.games_link().endswith("/#games")
        hub.cfg.data["games"]["url"] = "https://example.com/"      # some other app: left as it is
        assert hub.games_link() == "https://example.com/"
    finally:
        hub.active = was


def test_old_games_address_moves_once(tmp_path):
    from pixelportal.config import OLD_GAMES_URL, Config
    path = tmp_path / "config.json"
    def load(cfg):
        path.write_text(json.dumps(cfg))
        return Config(path).data
    new = "https://pour-decisions-sepia.vercel.app/"
    assert load({"version": 1, "games": {"url": OLD_GAMES_URL}})["games"]["url"] == new
    assert load({"version": 1})["games"]["url"] == new
    assert load({"version": 1, "games": {"url": ""}})["games"]["url"] == ""
    assert load({"version": 1, "games": {"url": "https://example.com/"}})["games"]["url"] == "https://example.com/"
    assert load({"version": 2, "games": {"url": OLD_GAMES_URL}})["games"]["url"] == OLD_GAMES_URL   # chosen since


def test_games_link(quiet):
    assert "pour-decisions" in quiet.get("/api/games").json()["url"]
    assert quiet.put("/api/settings/games", json={"url": "javascript:alert(1)"}).status_code == 400
    assert quiet.put("/api/settings/games", json={"url": "example.com/games"}).json()["url"] == "https://example.com/games"
    assert quiet.put("/api/settings/games", json={"url": ""}).json()["url"] == ""
    assert quiet.get("/api/games").json()["qr"] is None
