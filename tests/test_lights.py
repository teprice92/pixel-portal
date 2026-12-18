import asyncio
import copy

from pixelportal.config import DEFAULTS
from pixelportal.govee import command, hex_to_rgb
from pixelportal.lights import LightEngine, plan
from pixelportal.mocks import MockGovee


def cfg_with_strips(mode="spotlight"):
    cfg = copy.deepcopy(DEFAULTS)
    cfg["lights"]["mode"] = mode
    for i, port in enumerate(cfg["ports"]):
        port["lights"] = [f"d{i + 1}"]
        cfg["lights"]["devices"][f"d{i + 1}"] = {"ip": f"10.0.0.{i + 1}"}
    return cfg


def color(i):
    return "#ff0000" if i == 3 else "#00ff00"


def test_spotlight_plan():
    p = plan(cfg_with_strips(), 3, color)
    assert p["d3"] == {"on": True, "color": "#ff0000", "brightness": 100}
    assert p["d1"]["brightness"] == DEFAULTS["lights"]["dim_brightness"]
    assert p["d1"]["color"] == DEFAULTS["lights"]["ambient"]


def test_solo_match_off():
    assert plan(cfg_with_strips("solo"), 3, color)["d1"] == {"on": False}
    assert plan(cfg_with_strips("match"), 3, color)["d8"]["color"] == "#ff0000"
    assert all(v == {"on": False} for v in plan(cfg_with_strips("off"), 3, color).values())


def test_disabled_means_off():
    cfg = cfg_with_strips()
    cfg["lights"]["enabled"] = False
    assert all(v == {"on": False} for v in plan(cfg, 1, color).values())


def test_engine_sends_only_changes():
    async def go():
        gov = MockGovee()
        cfg = cfg_with_strips()
        eng = LightEngine(gov, lambda: cfg, color)
        await eng.apply(3)
        first = len(gov.log)
        assert first >= 16
        await eng.apply(3)
        assert len(gov.log) == first          # nothing changed, nothing sent
        await eng.apply(4)
        assert gov.state["10.0.0.4"]["color"] == "#00ff00"
        assert gov.state["10.0.0.3"]["brightness"] == DEFAULTS["lights"]["dim_brightness"]
    asyncio.run(go())


def test_govee_wire_format():
    assert hex_to_rgb("#0a14ff") == {"r": 10, "g": 20, "b": 255}
    assert command("turn", {"value": 1}) == b'{"msg": {"cmd": "turn", "data": {"value": 1}}}'


# ---- segmented strips ----------------------------------------------------
from pixelportal.govee import decode_segment_packet, segment_color_packet  # noqa: E402
from pixelportal.lights import device_commands, parse_target  # noqa: E402


def test_segment_packet_layout():
    p = segment_color_packet("#ff8000", [1, 3, 16])
    assert len(p) == 20
    assert p[:7] == bytes([0x33, 0x05, 0x15, 0x01, 0xFF, 0x80, 0x00])
    assert p[12] == 0b00000101 and p[13] == 0b10000000
    x = 0
    for b in p[:19]:
        x ^= b
    assert p[19] == x


def test_segment_packet_round_trip():
    import base64
    b64 = base64.b64encode(segment_color_packet("#123456", [2, 9, 40])).decode()
    assert decode_segment_packet(b64) == ("#123456", [2, 9, 40])


def test_parse_target():
    assert parse_target("AA:BB:CC") == ("AA:BB:CC", None)
    assert parse_target("AA:BB:CC#12") == ("AA:BB:CC", 12)


def segmented_cfg(mode="spotlight"):
    cfg = copy.deepcopy(DEFAULTS)
    cfg["lights"]["mode"] = mode
    cfg["lights"]["devices"]["S"] = {"ip": "10.0.0.9", "segments": 16}
    for i, port in enumerate(cfg["ports"]):
        port["lights"] = [f"S#{2 * i + 1}", f"S#{2 * i + 2}"]
    return cfg


def test_device_commands_dim_by_color():
    cfg = segmented_cfg()
    cmds = device_commands(plan(cfg, 3, color), cfg["lights"]["brightness"])
    segs = cmds["S"]["segments"]
    assert segs[5] == segs[6] == "#ff0000"              # input 3 -> segments 5,6 full red
    assert segs[1] != DEFAULTS["lights"]["ambient"]     # others dimmed by scaling
    assert len(segs) == 16


def test_engine_drives_one_strip_for_all_cubes():
    async def go():
        gov = MockGovee()
        cfg = segmented_cfg()
        eng = LightEngine(gov, lambda: cfg, color)
        await eng.apply(3)
        segs = gov.state["10.0.0.9"]["segments"]
        assert segs[5] == "#ff0000" and segs[6] == "#ff0000"
        sent = len(gov.log)
        await eng.apply(3)
        assert len(gov.log) == sent                     # no change, nothing sent
        await eng.apply(4)
        assert gov.state["10.0.0.9"]["segments"][7] == "#00ff00"
        assert gov.state["10.0.0.9"]["segments"][5] != "#ff0000"
        # only the changed segments were sent: one ptReal with 2 color groups
        last = [entry for entry in gov.log[sent:] if entry[1] == "ptReal"]
        assert len(last) == 1 and len(last[0][2]["command"]) == 2

        cfg["lights"]["mode"] = "solo"
        await eng.apply(4)
        assert gov.state["10.0.0.9"]["segments"][1] == "#000000"
        cfg["lights"]["mode"] = "off"
        await eng.apply(4)
        assert gov.state["10.0.0.9"]["on"] is False
    asyncio.run(go())


def test_bad_light_config_never_raises():
    """A typo in a color or an unreachable strip must not break switching consoles."""
    async def go():
        cfg = cfg_with_strips()
        cfg["lights"]["ambient"] = "not-a-color"
        cfg["lights"]["devices"]["d2"]["ip"] = None
        eng = LightEngine(MockGovee(), lambda: cfg, lambda i: "zzz")
        await eng.apply(3)
        await eng.apply(None)
    asyncio.run(go())


def test_govee_send_survives_bad_ip():
    from pixelportal.govee import GoveeLan

    async def go():
        g = GoveeLan()
        await g.send("not an ip", "turn", {"value": 1})
        await g.send(None, "turn", {"value": 1})
        await g.close()
    asyncio.run(go())
