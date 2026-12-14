"""List Govee lights that answer on the local network (LAN API).

  python tools/govee_discover.py
  python tools/govee_discover.py --blink 192.168.1.42

If nothing shows up: in the Govee Home app open each light → settings (gear) →
turn on "LAN Control", and make sure the Pi is on the same Wi-Fi/LAN.
"""
import argparse
import asyncio

import _path  # noqa: F401
from pixelportal.govee import GoveeLan


async def main(blink: str | None) -> None:
    g = GoveeLan()
    if blink:
        for _ in range(3):
            await g.send(blink, "turn", {"value": 1})
            await g.send(blink, "colorwc", {"color": {"r": 255, "g": 0, "b": 255}, "colorTemInKelvin": 0})
            await asyncio.sleep(0.5)
            await g.send(blink, "turn", {"value": 0})
            await asyncio.sleep(0.4)
        print("blinked", blink)
        return
    print("Searching for Govee lights (3 s)…")
    found = await g.discover(3)
    if not found:
        print("None found. Turn on LAN Control in the Govee Home app for each light.")
    for d in found:
        print(f"  {d['sku']:<8} {d['ip']:<15} {d['id']}")
    await g.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--blink", metavar="IP")
    asyncio.run(main(ap.parse_args().blink))
