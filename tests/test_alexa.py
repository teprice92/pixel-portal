import asyncio

from pixelportal.alexa import AlexaHub, VirtualDevice, ssdp_reply, wants_reply


def test_ssdp_matching():
    assert wants_reply('M-SEARCH * HTTP/1.1\r\nST: urn:Belkin:device:**\r\n')
    assert wants_reply('M-SEARCH * HTTP/1.1\r\nST: ssdp:all\r\n')
    assert not wants_reply('NOTIFY * HTTP/1.1\r\n')


def test_device_http_round_trip():
    async def go():
        calls = []

        async def change(on):
            calls.append(on)

        hub = AlexaHub(ip="127.0.0.1")
        dev = VirtualDevice("port3", "N64", 0, change, lambda: False)
        # bind an ephemeral port
        import socket
        s = socket.socket(); s.bind(("127.0.0.1", 0)); dev.port = s.getsockname()[1]; s.close()
        await hub.sync([dev])
        reply = ssdp_reply("127.0.0.1", dev).decode()
        assert f"LOCATION: http://127.0.0.1:{dev.port}/setup.xml" in reply

        async def http(req):
            r, w = await asyncio.open_connection("127.0.0.1", dev.port)
            w.write(req.encode()); await w.drain()
            data = await r.read()
            w.close()
            return data.decode()

        setup = await http("GET /setup.xml HTTP/1.1\r\nHost: x\r\n\r\n")
        assert "<friendlyName>N64</friendlyName>" in setup
        body = ('<?xml version="1.0"?><s:Envelope><s:Body><u:SetBinaryState>'
                '<BinaryState>1</BinaryState></u:SetBinaryState></s:Body></s:Envelope>')
        resp = await http("POST /upnp/control/basicevent1 HTTP/1.1\r\n"
                          'SOAPACTION: "urn:Belkin:service:basicevent:1#SetBinaryState"\r\n'
                          f"Content-Length: {len(body)}\r\n\r\n{body}")
        assert "SetBinaryStateResponse" in resp
        await asyncio.sleep(0.05)   # the change runs in the background
        assert calls == [True]
        await hub.stop()
    asyncio.run(go())


def test_waits_for_the_network(monkeypatch):
    """At boot the app can start before Wi-Fi: Alexa must wait (and be retried), not give up."""
    from pixelportal import alexa

    async def go():
        monkeypatch.setattr(alexa, "local_ip", lambda: "127.0.0.1")
        hub = AlexaHub()
        await hub.start()
        assert not hub.running and "network" in hub.last_error
        monkeypatch.setattr(alexa, "local_ip", lambda: "192.168.1.50")
        hub2_ip = None
        try:
            await hub.start()          # binding UDP 1900 may fail here; the IP must be fresh either way
        finally:
            hub2_ip = hub.ip
            await hub.stop()
        assert hub2_ip == "192.168.1.50"
    asyncio.run(go())



def test_alexa_gets_an_answer_even_if_switching_fails():
    """No HDMI switch (or a slow one) must not make Alexa say the device isn't responding."""
    async def go():
        async def broken(on):
            await asyncio.sleep(3)
            raise ConnectionError("switch unreachable")

        hub = AlexaHub(ip="127.0.0.1")
        dev = VirtualDevice("port1", "NES", 0, broken, lambda: False)
        import socket
        s = socket.socket(); s.bind(("127.0.0.1", 0)); dev.port = s.getsockname()[1]; s.close()
        await hub.sync([dev])
        body = ('<?xml version="1.0"?><s:Envelope><s:Body><u:SetBinaryState>'
                '<BinaryState>1</BinaryState></u:SetBinaryState></s:Body></s:Envelope>')
        r, w = await asyncio.open_connection("127.0.0.1", dev.port)
        w.write(("POST /upnp/control/basicevent1 HTTP/1.1\r\n"
                 f"Content-Length: {len(body)}\r\n\r\n{body}").encode())
        await w.drain()
        resp = (await asyncio.wait_for(r.read(), 1.0)).decode()   # well before the 3 s switch delay
        w.close()
        assert "200 OK" in resp and "SetBinaryStateResponse" in resp
        await hub.stop()
    asyncio.run(go())
