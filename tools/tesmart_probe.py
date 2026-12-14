"""Check that the TESmart switch answers over the network, and how it numbers inputs.

  python tools/tesmart_probe.py                 # uses 192.168.1.10:5000
  python tools/tesmart_probe.py 192.168.0.50    # another IP
  python tools/tesmart_probe.py 192.168.0.50 --cycle   # also step through every input

Watch the switch's front panel while this runs. It tells you what to set for
"Input numbers start at 0" in Settings → Switch.
"""
import argparse
import asyncio

import _path  # noqa: F401
from pixelportal.tesmart import TesmartSwitch, parse_status, query_frame


async def main(host: str, port: int, cycle: bool) -> None:
    sw = TesmartSwitch(host, port, zero_based=True, timeout=3)
    print(f"Connecting to {host}:{port} …")
    try:
        raw = await sw._send(query_frame(), expect_reply=True)
    except Exception as exc:  # noqa: BLE001
        print(f"✗ Could not talk to the switch: {exc!r}")
        print("  • Is the switch's LAN port plugged into the same network as this computer?")
        print("  • Default IP is 192.168.1.10 — the Pi needs an address in 192.168.1.x to reach it.")
        return
    print(f"✓ Connected. Raw reply: {raw.hex(' ') or '(nothing)'}")
    zero = parse_status(raw, True)
    if zero is None:
        print("  The switch didn't answer the status query. Switching may still work; try --cycle.")
    else:
        print(f"  If inputs are 0-based the switch is on input {zero}; if 1-based, input {zero - 1}.")
        print("  Look at the front panel: if it shows", zero, "keep 'Input numbers start at 0' ON, otherwise turn it OFF.")
    if cycle:
        for n in range(1, 9):
            print(f"→ switching to input {n}")
            await sw.switch(n)
            await asyncio.sleep(2.5)
            raw = await sw._send(query_frame(), expect_reply=True)
            print(f"   reply {raw.hex(' ')} → 0-based reading {parse_status(raw, True)}, 1-based {parse_status(raw, False)}")
    await sw.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("host", nargs="?", default="192.168.1.10")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--cycle", action="store_true", help="step through inputs 1-8")
    a = ap.parse_args()
    asyncio.run(main(a.host, a.port, a.cycle))
