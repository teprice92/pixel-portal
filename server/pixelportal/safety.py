"""Crash-loop protection.

systemd restarts Pixel Portal whenever it exits. If something makes it die during start-up
(a bad config value, a hardware quirk, ...), that would repeat forever. So every start is
counted in ``data/startup.json``, and the count is reset once the app has stayed up for
``HEALTHY_AFTER`` seconds, or when it shuts down cleanly (``systemctl stop/restart``, a reboot,
an update), so only real crashes count. After ``SAFE_AFTER`` failed starts in a row the app starts in
**safe mode**: the optional extras (power button, Alexa) are skipped so the
touch screen and the HDMI switch keep working, and the UI says so.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path

from .config import DATA_DIR

log = logging.getLogger("pixelportal.safety")

STARTUP_FILE = DATA_DIR / "startup.json"
SAFE_AFTER = 3          # failed starts in a row before safe mode
HEALTHY_AFTER = 60.0    # seconds up before a start counts as good


def _read(path: Path) -> int:
    try:
        return max(0, int(json.loads(path.read_text(encoding="utf-8")).get("failed_starts", 0)))
    except (OSError, ValueError, AttributeError, TypeError):
        return 0


def _write(path: Path, n: int) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"failed_starts": n}), encoding="utf-8")
    except OSError as exc:
        log.warning("can't write %s: %s", path, exc)


def begin(path: Path = STARTUP_FILE) -> bool:
    """Count this start. Returns True if the app should start in safe mode."""
    previous = _read(path)
    _write(path, previous + 1)
    if os.environ.get("PIXELPORTAL_SAFE") == "1":
        return True
    if previous >= SAFE_AFTER:
        log.warning("Pixel Portal failed to start %d times in a row: starting in SAFE MODE "
                    "(power button and Alexa skipped). Check: journalctl -u pixelportal -b", previous)
        return True
    return False


def clean_exit(path: Path = STARTUP_FILE) -> None:
    """The app is shutting down normally: that wasn't a failed start."""
    _write(path, 0)


async def mark_healthy(path: Path = STARTUP_FILE, after: float = HEALTHY_AFTER) -> None:
    """Reset the failed-start count once the app has been running for a while."""
    await asyncio.sleep(after)
    _write(path, 0)
