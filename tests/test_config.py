import json

from pixelportal.config import Config, NUM_PORTS


def test_old_config_gets_new_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"ports": [{"name": "Atari"}], "lights": {"mode": "solo"}}))
    cfg = Config(path)
    assert len(cfg.data["ports"]) == NUM_PORTS
    assert cfg.data["ports"][0]["name"] == "Atari"
    assert cfg.data["ports"][0]["lights"] == []
    assert cfg.data["lights"]["mode"] == "solo"
    assert cfg.data["lights"]["brightness"] == 100


def test_broken_config_is_set_aside(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json")
    cfg = Config(path)
    assert cfg.data["ui"]["theme"] == "pixel-portal"
    assert (tmp_path / "config.broken.json").exists()


def test_update_ignores_unknown_keys(tmp_path):
    cfg = Config(tmp_path / "c.json")
    cfg.update_section("ui", {"theme": "neon-arcade", "evil": 1})
    assert cfg.data["ui"]["theme"] == "neon-arcade" and "evil" not in cfg.data["ui"]
    assert json.loads((tmp_path / "c.json").read_text())["ui"]["theme"] == "neon-arcade"


def test_config_that_is_not_an_object_is_set_aside(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('["not", "a", "config"]')
    cfg = Config(path)
    assert cfg.data["ui"]["theme"] == "pixel-portal"
    assert (tmp_path / "config.broken.json").exists()
