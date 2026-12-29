"""Settings backup: one JSON file with data/config.json and the uploaded logos in use.

Left out: the TV's pairing key and the upscaler's password (the file can be downloaded by anyone on the
home network), and where updates come from (so a file from someone else can't point the Pi at other code).
Restoring keeps what this Pi has for those.
"""
from __future__ import annotations

import base64
import binascii
import copy
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import DEFAULTS, _deep_merge, _migrate, clean_notes

APP = "pixel-portal"
FORMAT = 1
SECRETS = [("tv", "key"), ("tv", "pictures"), ("scaler", "password")]
SKIP = {"system"}
MAX_IMAGE = 4 * 1024 * 1024
IMAGE_NAME = re.compile(r"[0-9a-f]{12}\.(png|jpg|jpeg|webp|gif|svg)")


class BackupError(ValueError):
    pass


def make(cfg: dict, uploads: Path) -> dict:
    data = {k: copy.deepcopy(v) for k, v in cfg.items() if k in DEFAULTS and k not in SKIP}
    for section, key in SECRETS:
        data[section].pop(key, None)
    images = {}
    for port in data["ports"]:
        name = port.get("image")
        if name and IMAGE_NAME.fullmatch(str(name)) and (uploads / name).is_file():
            images[name] = base64.b64encode((uploads / name).read_bytes()).decode()
    return {"app": APP, "format": FORMAT, "saved": datetime.now().isoformat(timespec="seconds"),
            "config": data, "images": images}


def _fits(value: Any, default: Any) -> bool:
    if default is None:
        return value is None or isinstance(value, (str, int, float))
    if isinstance(default, bool) or isinstance(value, bool):
        return isinstance(value, bool) and isinstance(default, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float))
    return isinstance(value, type(default))


def _clean(raw: dict, defaults: dict) -> dict:
    """Only fields this version knows, and only values of the right type."""
    out = {}
    for key, default in defaults.items():
        if key not in raw or not _fits(raw[key], default):
            continue
        value = raw[key]
        if key == "devices":
            value = {str(i): d for i, d in value.items() if isinstance(d, dict)}
        elif key == "inputs":
            value = [i for i in value if isinstance(i, dict) and "id" in i]
        elif key == "notes":
            value = clean_notes(value)
        elif isinstance(default, list):
            value = [v for v in value if isinstance(v, str)]
        elif isinstance(default, dict):
            value = _clean(value, default)
        out[key] = value
    return out


def read(backup: Any, current: dict) -> tuple[dict, dict[str, bytes]]:
    """The full config to use and the logos to write. Raises BackupError and changes nothing itself."""
    if not isinstance(backup, dict) or backup.get("app") != APP or not isinstance(backup.get("config"), dict):
        raise BackupError("That isn't a Pixel Portal backup file.")
    if not isinstance(backup.get("format"), int) or backup["format"] > FORMAT:
        raise BackupError("This backup is from a newer Pixel Portal. Update this one first.")
    raw = backup["config"]
    ports = raw.get("ports")
    if not isinstance(ports, list) or not all(isinstance(p, dict) for p in ports):
        raise BackupError("This backup file is damaged.")

    images: dict[str, bytes] = {}
    stored = backup.get("images") if isinstance(backup.get("images"), dict) else {}
    for name, text in stored.items():
        if not IMAGE_NAME.fullmatch(name):
            continue
        try:
            blob = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError, TypeError):
            raise BackupError("This backup file is damaged.") from None
        if len(blob) <= MAX_IMAGE:
            images[name] = blob

    sections = {k: v for k, v in DEFAULTS.items() if k not in SKIP and k != "ports"}
    clean = _clean(raw, sections)
    clean.setdefault("version", 1)      # _migrate brings older settings up to date
    clean["ports"] = [_clean(p, DEFAULTS["ports"][0]) for p in ports]
    for port in clean["ports"]:
        if port.get("image") not in images:
            port["image"] = None
    new = _migrate(_deep_merge(DEFAULTS, clean))
    new["system"] = copy.deepcopy(current["system"])
    for section, key in SECRETS:
        # only for the same device: never hand a password or key to an address out of a file
        if new[section]["host"] == current[section]["host"]:
            new[section][key] = current[section][key]
    return new, images
