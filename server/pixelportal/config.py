"""Persistent configuration for Pixel Portal.

Config lives in ``data/config.json`` (git-ignored). Every read is merged over
DEFAULTS so older config files keep working when new fields are added —
never remove or rename a field without a migration in ``_migrate``.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

log = logging.getLogger("pixelportal.config")

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("PIXELPORTAL_DATA", ROOT / "data"))
CONFIG_PATH = DATA_DIR / "config.json"
UPLOADS_DIR = DATA_DIR / "uploads"
WEB_DIR = ROOT / "web"
THEMES_DIR = ROOT / "themes"
CONSOLES_DIR = ROOT / "consoles"

NUM_PORTS = 8

# Default console on each input so a fresh install looks alive.
_DEFAULT_CONSOLES = ["nes", "snes", "genesis", "n64", "ps1", "ps2", "gamecube", "xbox360"]
_DEFAULT_NAMES = ["NES", "Super NES", "Genesis", "N64", "PlayStation", "PS2", "GameCube", "Xbox 360"]

OLD_GAMES_URL = "https://teprice92.github.io/pour-decisions/"     # the default in version 1

DEFAULTS: dict[str, Any] = {
    "version": 2,
    "switch": {
        "host": "192.168.1.10",
        "port": 5000,
        "poll_seconds": 3,
        # TESmart replies with the active input. Most units report it 0-based
        # (input 1 -> 0x00); tools/tesmart_probe.py tells you which yours uses.
        "response_zero_based": True,
        "buzzer": True,
        "auto_detect": None,        # what we last told the switch; None = never touched (it can't be read back)
    },
    "ports": [
        {
            "name": _DEFAULT_NAMES[i],
            "console": _DEFAULT_CONSOLES[i],
            "image": None,          # uploaded logo filename in data/uploads, overrides the badge
            "casing": None,         # id from consoles/casings.json; None = the console's usual color
            "color": None,          # light/glow color; None = console's default color
            "lights": [],           # Govee device ids lighting this cube
            "hidden": False,
            "notes": [],            # [{"title", "text"}]: pairing steps, button combos... (clean_notes)
            "direct": False,        # True = plugged into the upscaler, not the HDMI switch
            "tv_picture": None,     # the TV's picture mode, e.g. "game" (tv.PICTURES); None = leave it
            "scaler": {"morph": None, "retrotink": None},   # picture preset for each kind (scaler.py)
        }
        for i in range(NUM_PORTS)
    ],
    "lights": {
        "enabled": True,
        "mode": "spotlight",        # spotlight | solo | match | off
        "brightness": 100,          # selected cube
        "dim_brightness": 15,       # other cubes in spotlight mode
        "ambient": "#3a2a80",       # other cubes' color in spotlight mode
        "attract_minutes": 10,      # 0 = never
        "devices": {},              # id -> {"ip", "sku", "name"} from discovery
    },
    "alexa": {
        "enabled": True,
        "base_port": 52000,
        "extra_devices": True,      # "Game Lights" + "Attract Mode" switches
    },
    "tv": {                         # turned on and switched to our input when a console is picked (tv.py)
        "enabled": True,            # does nothing until a TV is connected in Settings
        "brand": "webos",
        "host": "",
        "name": "",
        "key": "",                  # from pairing; never sent to the screens
        "pictures": False,          # paired with permission to read and change its picture mode
        "macs": [],                 # for Wake-on-LAN
        "inputs": [],               # [{"id": "HDMI_1", "label", "app"}] as the TV lists them
        "input": None,              # the one Pixel Portal is plugged into
    },
    "scaler": {                     # external upscaler (scaler.py)
        "kind": "none",             # none | morph | retrotink
        "enabled": True,            # load each console's preset when it's picked
        "host": "morph4k.local",    # Morph: address, and the login of its web page
        "user": "morph4k",
        "password": "",             # never sent to the screens
        "serial": "",               # RetroTINK: its USB serial device
        "older": False,             # RetroTINK firmware before 1.75
    },
    "ui": {
        "theme": "pixel-portal",
        "sounds": True,
        "volume": 60,
        "screensaver_minutes": 5,   # 0 = never
        "columns": 4,
        "badge_style": "theme",     # theme | classic | <pixel style> | smooth | photo | modern-card | modern-glass | modern-minimal
        "performance": "auto",      # auto (lite on a Raspberry Pi / low-memory device) | lite | full
    },
    "games": {
        # A games list app: phones open it, the Pi's own screen shows a QR code. "" = no button
        "url": "https://pour-decisions-sepia.vercel.app/",
    },
    "done": {                       # what the Done button (and "Alexa, turn off Pixel Portal") turns off
        "tv": True,
        "lights": True,
        "screen": True,
    },
    "night": {                      # night.py
        "mode": "off",              # off | auto (from start to end) | on (now)
        "start": "22:00",
        "end": "07:00",
        "screen": 30,               # % of the Pi's screen brightness
        "lights": 40,               # % of the usual light brightness
        "quiet": True,              # no menu sounds, no beep from the switch
    },
    "system": {
        "update_remote": "origin",
        "update_branch": "main",
    },
    "power": {
        # Physical button on GPIO3 (see server/pixelportal/power.py and hardware/case/README.md)
        "button": True,             # False = ignore the button (it still turns a shut-down Pi on)
        "short_press": "screen",    # screen (backlight off/on) | none
        "hold_action": "shutdown",  # shutdown | reboot | none
        "hold_seconds": 3,
    },
}


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "devices":
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _migrate(cfg: dict) -> dict:
    ports = cfg.get("ports") or []
    fixed = []
    for i in range(NUM_PORTS):
        p = ports[i] if i < len(ports) and isinstance(ports[i], dict) else {}
        fixed.append(_deep_merge(DEFAULTS["ports"][i], p))
    cfg["ports"] = fixed
    if cfg["version"] < 2:      # Pour Decisions moved; an address someone typed in stays
        if cfg["games"]["url"] == OLD_GAMES_URL:
            cfg["games"]["url"] = DEFAULTS["games"]["url"]
        cfg["version"] = 2
    return cfg


MAX_NOTES, NOTE_TITLE, NOTE_TEXT = 20, 60, 240


def clean_notes(notes: Any) -> list[dict]:
    """A console's notes: short lines of text, with the empty ones left out."""
    out = []
    for n in notes if isinstance(notes, list) else []:
        if not isinstance(n, dict):
            continue
        title, text = (" ".join(str(n.get(k) or "").split())[:size] for k, size in (("title", NOTE_TITLE), ("text", NOTE_TEXT)))
        if title or text:
            out.append({"title": title, "text": text})
    return out[:MAX_NOTES]


class Config:
    """Thread-safe JSON config with defaults merged on load."""

    def __init__(self, path: Path = CONFIG_PATH):
        self.path = Path(path)
        self._lock = threading.Lock()
        self.data = self._load()

    def _load(self) -> dict:
        raw: dict = {}
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("config.json is not an object")
                return _migrate(_deep_merge(DEFAULTS, raw))
            except Exception:  # noqa: BLE001 - unreadable, half-written or nonsense: keep a copy, start fresh
                log.exception("data/config.json couldn't be loaded; saved as config.broken.json, using defaults")
                backup = self.path.with_suffix(".broken.json")
                try:
                    self.path.replace(backup)
                except OSError:
                    pass
        return _migrate(_deep_merge(DEFAULTS, {}))

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            tmp.replace(self.path)

    def update_section(self, section: str, values: dict) -> dict:
        if section not in DEFAULTS or not isinstance(DEFAULTS[section], dict):
            raise KeyError(section)
        allowed = DEFAULTS[section].keys()
        for k, v in values.items():
            if k in allowed:
                self.data[section][k] = v
        self.save()
        return self.data[section]

    def update_port(self, index: int, values: dict) -> dict:
        port = self.data["ports"][index]
        for k, v in values.items():
            if k in DEFAULTS["ports"][0]:
                port[k] = v
        self.save()
        return port

    def replace(self, data: dict) -> None:
        """Use a restored backup. The settings it replaces are kept next to it."""
        if self.path.exists():
            self.path.with_suffix(".before-restore.json").write_bytes(self.path.read_bytes())
        self.data = data
        self.save()

    def reset(self) -> None:
        self.data = copy.deepcopy(DEFAULTS)
        self.save()
