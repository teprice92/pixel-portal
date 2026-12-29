"""Night mode: is it night right now? (What it changes is in app.py ``Hub.apply_night``.)"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

MODES = ("off", "auto", "on")       # never | between start and end | now, until it's changed


def minutes(clock: Any) -> int | None:
    """"22:30" -> 1350, or None if it isn't a time."""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", clock) if isinstance(clock, str) else None
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        return None
    return int(m[1]) * 60 + int(m[2])


def is_night(cfg: dict, now: datetime | None = None) -> bool:
    if cfg.get("mode") != "auto":
        return cfg.get("mode") == "on"
    start, end = minutes(cfg.get("start")), minutes(cfg.get("end"))
    if start is None or end is None or start == end:
        return False
    now = now or datetime.now()
    t = now.hour * 60 + now.minute
    return start <= t < end if start < end else t >= start or t < end
