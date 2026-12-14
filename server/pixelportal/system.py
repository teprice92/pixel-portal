"""Self-update, restart and reboot.

* Update = ``git fetch`` + ``git pull --ff-only`` from the configured remote/branch,
  then ``pip install -r requirements.txt``, then restart the app.
* Restart = the process exits; systemd (``Restart=always``) starts it again
  and the kiosk page reconnects on its own.
* Reboot = ``sudo -n systemctl reboot`` (install.sh adds a narrow sudoers rule).
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys

from .config import ROOT

log = logging.getLogger("pixelportal.system")

IS_LINUX = sys.platform.startswith("linux")


async def run(*cmd: str, timeout: float = 120) -> tuple[int, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, cwd=str(ROOT), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    except FileNotFoundError:
        return 127, f"{cmd[0]} not found"
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, "timed out"
    return proc.returncode or 0, out.decode(errors="replace").strip()


async def version() -> dict:
    code, sha = await run("git", "rev-parse", "--short", "HEAD")
    if code != 0:
        return {"git": False, "commit": None, "date": None, "branch": None}
    _, date = await run("git", "log", "-1", "--format=%cd", "--date=format:%Y-%m-%d %H:%M")
    _, branch = await run("git", "rev-parse", "--abbrev-ref", "HEAD")
    _, dirty = await run("git", "status", "--porcelain", "--untracked-files=no")
    return {"git": True, "commit": sha, "date": date, "branch": branch, "dirty": bool(dirty)}


async def check(remote: str, branch: str) -> dict:
    v = await version()
    if not v["git"]:
        return {"ok": False, "message": "This copy wasn't installed with git, so it can't self-update."}
    code, out = await run("git", "remote", "get-url", remote)
    if code != 0:
        return {"ok": False, "message": f"No '{remote}' remote set. Push the project to GitHub and clone it on the Pi."}
    code, out = await run("git", "fetch", "--quiet", remote, branch, timeout=60)
    if code != 0:
        return {"ok": False, "message": "Couldn't reach GitHub — check the internet connection.", "detail": out}
    _, behind = await run("git", "rev-list", "--count", f"HEAD..{remote}/{branch}")
    _, log_lines = await run("git", "log", "--format=%h %s", "-n", "10", f"HEAD..{remote}/{branch}")
    n = int(behind or 0)
    return {
        "ok": True,
        "available": n > 0,
        "behind": n,
        "changes": [line for line in log_lines.splitlines() if line],
        "message": f"{n} update{'s' if n != 1 else ''} available" if n else "You're up to date.",
    }


async def apply_update(remote: str, branch: str) -> dict:
    info = await check(remote, branch)
    if not info.get("ok") or not info.get("available"):
        return info
    code, out = await run("git", "pull", "--ff-only", remote, branch, timeout=120)
    if code != 0:
        return {"ok": False, "message": "Update failed — local files were changed on the Pi.", "detail": out}
    code, pip_out = await run(sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt", timeout=600)
    if code != 0:
        return {"ok": False, "message": "Downloaded the update but installing packages failed.", "detail": pip_out}
    return {"ok": True, "updated": True, "message": "Updated! Restarting…", "detail": out}


def schedule_restart(delay: float = 1.0) -> None:
    """Exit so systemd restarts us. In dev (no systemd) the app just stops."""
    loop = asyncio.get_running_loop()
    log.warning("restarting Pixel Portal")
    loop.call_later(delay, os._exit, 0 if os.environ.get("INVOCATION_ID") else 3)


async def reboot() -> dict:
    if not IS_LINUX:
        return {"ok": False, "message": "Reboot only works on the Raspberry Pi."}
    code, out = await run("sudo", "-n", "systemctl", "reboot", timeout=15)
    if code != 0:
        return {"ok": False, "message": "Not allowed to reboot — rerun deploy/install.sh.", "detail": out}
    return {"ok": True, "message": "Rebooting…"}


async def shutdown() -> dict:
    if not IS_LINUX:
        return {"ok": False, "message": "Shutdown only works on the Raspberry Pi."}
    code, out = await run("sudo", "-n", "systemctl", "poweroff", timeout=15)
    if code != 0:
        return {"ok": False, "message": "Not allowed to shut down — rerun deploy/install.sh.", "detail": out}
    return {"ok": True, "message": "Shutting down…"}
