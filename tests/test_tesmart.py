import asyncio

import pytest

from pixelportal import tesmart
from pixelportal.mocks import FakeTesmartServer


def test_frames_are_exact_bytes():
    assert tesmart.switch_frame(1) == bytes.fromhex("AABB030101EE")
    assert tesmart.switch_frame(8) == bytes.fromhex("AABB030108EE")
    assert tesmart.query_frame() == bytes.fromhex("AABB031000EE")
    assert tesmart.buzzer_frame(False) == bytes.fromhex("AABB030200EE")
    assert tesmart.auto_detect_frame(True) == bytes.fromhex("AABB038101EE")
    assert tesmart.auto_detect_frame(False) == bytes.fromhex("AABB038100EE")
    assert tesmart.led_timeout_frame(30) == bytes.fromhex("AABB03031EEE")


def test_bad_values_rejected():
    with pytest.raises(ValueError):
        tesmart.switch_frame(0)
    with pytest.raises(ValueError):
        tesmart.led_timeout_frame(5)


def test_parse_status_zero_and_one_based():
    reply = bytes.fromhex("AABB031102EE")
    assert tesmart.parse_status(reply, zero_based=True) == 3
    assert tesmart.parse_status(reply, zero_based=False) == 2
    # Noise before and two replies: last one wins
    assert tesmart.parse_status(b"\x00\x01" + reply + bytes.fromhex("AABB031105EE")) == 6
    assert tesmart.parse_status(b"garbage") is None


def test_parse_status_ignores_the_last_byte():
    """Real switches end replies with 0x16 + input, not the documented EE."""
    assert tesmart.parse_status(bytes.fromhex("AABB03110016")) == 1
    assert tesmart.parse_status(bytes.fromhex("AABB0311071D")) == 8
    assert tesmart.parse_status(bytes.fromhex("AABB0311")) is None      # only the first piece so far


def test_stays_connected_when_the_reply_is_odd():
    async def go():
        fake = await FakeTesmartServer().start()
        fake.status_frame = lambda: b"OK;"
        sw = tesmart.TesmartSwitch("127.0.0.1", fake.port, timeout=.3)
        assert await sw.query() is None
        assert sw.connected and sw.odd_reply == b"OK;"
        await sw.close()
        await fake.stop()
    asyncio.run(go())


def test_switch_and_query_round_trip():
    async def go():
        fake = await FakeTesmartServer().start()
        sw = tesmart.TesmartSwitch("127.0.0.1", fake.port)
        await sw.switch(5)
        assert await sw.query() == 5
        assert fake.received[0] == tesmart.switch_frame(5)
        await sw.close()
        await fake.stop()
    asyncio.run(go())


def test_reconnects_after_switch_restarts():
    async def go():
        fake = await FakeTesmartServer().start()
        port = fake.port
        sw = tesmart.TesmartSwitch("127.0.0.1", port)
        await sw.switch(2)
        await fake.stop()
        await asyncio.sleep(0.05)
        fake2 = await FakeTesmartServer(port=port).start()
        fake2.active = 7
        assert await sw.query() == 7
        await sw.close()
        await fake2.stop()
    asyncio.run(go())


def test_reset_opens_a_new_connection():
    async def go():
        fake = await FakeTesmartServer().start()
        sw = tesmart.TesmartSwitch("127.0.0.1", fake.port)
        await sw.switch(3)
        old = sw._writer
        assert await sw.reset() == 3
        assert old.is_closing() and sw._writer is not old and sw.connected
        await sw.close()
        await fake.stop()
    asyncio.run(go())


def test_unreachable_switch_raises():
    async def go():
        sw = tesmart.TesmartSwitch("127.0.0.1", 1, timeout=0.5)
        with pytest.raises((OSError, asyncio.TimeoutError)):
            await sw.query()
        assert not sw.connected and sw.last_error
    asyncio.run(go())


def test_unreachable_or_blank_switch_raises_cleanly():
    """Callers (the poll loop, the select API) catch these; they must be ordinary errors."""
    import asyncio

    from pixelportal.tesmart import TesmartSwitch

    async def go():
        for host in ("127.0.0.1", "", None):
            sw = TesmartSwitch(host, 1, timeout=0.3)
            try:
                await sw.query()
            except (OSError, ConnectionError, asyncio.TimeoutError, ValueError, TypeError):
                pass
            assert not sw.connected and sw.last_error
    asyncio.run(go())
