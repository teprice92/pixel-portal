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
        assert "SetBinaryStateResponse" in resp and calls == [True]
        await hub.stop()
    asyncio.run(go())
