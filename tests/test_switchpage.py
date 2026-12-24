import asyncio

from pixelportal import switchpage
from pixelportal.mocks import FakeSwitchPage


async def _get(port, raw):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    w.write(raw)
    out = await asyncio.wait_for(r.read(), 5)
    w.close()
    return out


async def _page():
    fake = await FakeSwitchPage().start()
    page = switchpage.SwitchPage(lambda: "127.0.0.1", 0)
    page.web_port = fake.port
    await page.start()
    page.port = page._server.sockets[0].getsockname()[1]
    return fake, page


def test_page_is_passed_through():
    async def go():
        fake, page = await _page()
        out = await _get(page.port, b"GET / HTTP/1.1\r\nHost: pi:8081\r\nConnection: keep-alive\r\n\r\n")
        assert out.startswith(b"HTTP/1.1 200") and b"Fake TESmart" in out and out.endswith(b"</p>")
        assert b"X-Frame-Options" not in out
        assert b"Host: 127.0.0.1\r\n" in fake.requests[0] and b"pi:8081" not in fake.requests[0]
        out = await _get(page.port, b"POST /save HTTP/1.1\r\nHost: pi:8081\r\nReferer: http://pi:8081/\r\n"
                                    b"Content-Length: 5\r\n\r\nip=ab")
        assert b"Location: /saved\r\n" in out          # stays on the Pi, not on the switch's own address
        assert fake.requests[1].endswith(b"\r\n\r\nip=ab") and b"Referer: http://127.0.0.1/" in fake.requests[1]
        many = await asyncio.gather(*[_get(page.port, b"GET /style.css HTTP/1.1\r\nHost: x\r\n\r\n") for _ in range(12)])
        assert all(b"background" in m for m in many)
        await fake.stop()
        assert (await _get(page.port, b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")).startswith(b"HTTP/1.1 502")
        await page.stop()
        assert not page.running
    asyncio.run(go())


def test_closes_itself_when_unused(monkeypatch):
    async def go():
        monkeypatch.setattr(switchpage, "IDLE_SECONDS", .1)
        fake, page = await _page()
        await asyncio.sleep(.3)
        assert not page.running
        await fake.stop()
    asyncio.run(go())


def test_explanations():
    def say(**k):
        return switchpage.explain("192.168.1.10", 5000, **{"link": "eth0", "pings": True, "control": "silent", "web": "silent", **k})
    assert "port 5000 is closed" in say(control="refused") and "network cable" in say(control="refused")
    assert "doesn't answer questions" in say(control="open")
    assert "right TCP port" in say(web="open")
    assert "Nothing answers" in say(pings=False)
    assert "switch-lan.sh" in say(link="wlan0") and "switch-lan.sh" not in say()


def test_nonsense_address():
    for host in ("", "-f", "a b"):
        assert "isn't an address" in asyncio.run(switchpage.diagnose(host, 5000))
