"""How to reach this hub from a phone: its addresses, ready-made URLs and a QR code.

The QR code is made on the Pi (``segno``, pure Python) so it works with no internet.
If segno isn't installed yet (code updated without re-running install.sh) there's simply
no QR code; the URL is still shown.
"""
from __future__ import annotations

import ipaddress
import socket
import subprocess
import sys

from .alexa import local_ip


def addresses(switch_host: str = "") -> list[str]:
    """IPv4 addresses a phone on the same network could use, best guess first.

    Leaves out the Pi's end of a cable straight to the HDMI switch: no phone can reach that one."""
    found: list[str] = []
    primary = local_ip()
    private = None
    try:
        ipaddress.ip_address(switch_host)   # only a plain address: a name would need a (slow) lookup
        private = local_ip(switch_host)
    except ValueError:
        pass
    if not primary.startswith("127."):
        found.append(primary)
    if sys.platform.startswith("linux"):   # every interface (Wi-Fi and Ethernet, even with no router)
        try:
            out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            out = ""
        for word in out.split():
            try:
                ip = ipaddress.ip_address(word)
            except ValueError:
                continue
            if ip.version == 4 and not ip.is_loopback and not ip.is_link_local \
                    and word not in found and word != private:
                found.append(word)
    return found


def qr_svg(text: str) -> str | None:
    try:
        import segno
    except ImportError:
        return None
    try:
        return segno.make(text, error="m").svg_inline(scale=1, border=2, dark="#000", light="#fff",
                                                     omitsize=True)
    except Exception:  # noqa: BLE001
        return None


def info(port: int, switch_host: str = "") -> dict:
    ips = addresses(switch_host)
    suffix = "" if port == 80 else f":{port}"
    urls = [f"http://{ip}{suffix}/" for ip in ips]
    host = socket.gethostname()
    local_name = f"http://{host}.local{suffix}/" if host and host != "localhost" else None
    best = urls[0] if urls else local_name
    return {
        "urls": urls,
        "local_name": local_name,   # works on most phones too (mDNS); changes less often than the IP
        "url": best,
        "qr": qr_svg(best) if best else None,
        "app_url": f"{best}#get-app" if best else None,      # opens the page with the install steps
        "app_qr": qr_svg(f"{best}#get-app") if best else None,
        "qr_missing": best is not None and qr_svg("x") is None,
    }
