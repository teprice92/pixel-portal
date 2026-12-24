import subprocess

from pixelportal import netinfo


def _pi(monkeypatch, wifi, cable):
    """A Pi on Wi-Fi with the HDMI switch (192.168.1.10) on a private cable."""
    monkeypatch.setattr(netinfo, "local_ip", lambda toward="": cable if toward == "192.168.1.10" else wifi)
    monkeypatch.setattr(netinfo.sys, "platform", "linux")
    out = " ".join(ip for ip in (cable, wifi) if not ip.startswith("127."))
    monkeypatch.setattr(netinfo.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, out, ""))


def test_switch_cable_address_is_not_offered_to_phones(monkeypatch):
    _pi(monkeypatch, "192.168.1.77", "192.168.1.20")
    assert netinfo.addresses("192.168.1.10") == ["192.168.1.77"]


def test_no_wifi_means_no_address(monkeypatch):
    _pi(monkeypatch, "127.0.0.1", "192.168.1.20")
    assert netinfo.addresses("192.168.1.10") == []


def test_switch_on_the_home_network(monkeypatch):
    _pi(monkeypatch, "192.168.1.77", "192.168.1.77")
    assert netinfo.addresses("192.168.1.10") == ["192.168.1.77"]
    assert netinfo.addresses("") == ["192.168.1.77"]
    assert netinfo.addresses("not an address") == ["192.168.1.77"]
