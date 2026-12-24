import asyncio

from pixelportal import switchcheck


def test_explanations():
    def say(**k):
        return switchcheck.explain("192.168.1.10", 5000, **{"link": "eth0", "pings": True, "control": "silent", **k})
    assert "port 5000 is closed" in say(control="refused") and "network cable" in say(control="refused")
    assert "doesn't answer questions" in say(control="open")
    assert "Nothing answers" in say(pings=False)
    assert "switch-lan.sh" in say(link="wlan0") and "switch-lan.sh" not in say()


def test_nonsense_address():
    for host in ("", "-f", "a b"):
        assert "isn't an address" in asyncio.run(switchcheck.diagnose(host, 5000))
