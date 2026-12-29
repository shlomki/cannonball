import ipaddress
import os
import sys
import threading
import uuid
from types import SimpleNamespace

import pytest
from conftest import GUID, make_config

from cannonball import consts, discovery, lan


def test_computer_txt():
    txt = discovery.computer_txt("0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d", "desk")
    assert txt[consts.COMPUTER_TXT_GUID] == "0A1B2C3D-4E5F-4A6B-8C7D-9E0F1A2B3C4D"
    assert txt[consts.COMPUTER_TXT_NAME] == "desk"
    assert txt["vever.canon.com"] == "0-1801-0101-01-00-00"


@pytest.fixture
def found(tmp_path):
    seen = []
    d = discovery.ZeroconfDiscovery(make_config(tmp_path), lambda address, txt: seen.append(address))  # not started
    d.lan = lan.Lan({4: "10.8.0.10"}, (ipaddress.IPv4Network("10.8.0.0/23"),))
    return d, seen


def test_only_cameras_paired_with_us(found):
    d, seen = found
    d.found("10.8.0.50", {consts.CAMERA_TXT_PAIRED_GUID: str(GUID).upper()})
    d.found("10.8.0.51", {consts.CAMERA_TXT_PAIRED_GUID: str(uuid.uuid4())})
    d.found("10.8.0.52", {consts.COMPUTER_TXT_GUID: str(GUID)})  # a computer, not a camera
    assert seen == ["10.8.0.50"]


def test_only_cameras_on_the_local_network(found):
    d, seen = found
    paired = {consts.CAMERA_TXT_PAIRED_GUID: str(GUID).lower()}
    d.found("198.51.100.25", paired)
    d.found("10.0.0.5", paired)  # private, but not this computer's network
    d.found("10.8.2.9", paired)  # just outside the /23
    d.found("10.8.1.9", paired)
    assert seen == ["10.8.1.9"]


def test_avahi_parsable_output():
    line = '=;eth0;IPv4;EOS90D_000001;_autosendimages._tcp;local;EOS90D.local;192.168.0.50;15740;"tid.canon.com=0A1B2C3D" "mn.canon.com=Canon EOS 90D"\n'
    assert discovery.AvahiDiscovery.parse(line) == ("192.168.0.50", {"tid.canon.com": "0A1B2C3D", "mn.canon.com": "Canon EOS 90D"})
    assert discovery.AvahiDiscovery.parse("+;eth0;IPv4;EOS90D_000001;_autosendimages._tcp;local\n") is None
    assert discovery.AvahiDiscovery.parse(line.replace("IPv4", "IPv6")) is None


@pytest.mark.skipif(sys.platform != "darwin", reason="mDNSResponder")
@pytest.mark.skipif(bool(os.environ.get("CI")), reason="needs mDNS on a private network; CI runners do not reliably have it")
def test_mac_round_trip(tmp_path):
    """Publish a camera-like record through mDNSResponder and find it again."""
    from cannonball import dnssd

    cfg = make_config(tmp_path)
    interfaces = sorted(lan.current().interfaces)
    if not interfaces:
        pytest.skip("no Wi-Fi or Ethernet network")
    seen = threading.Event()
    addresses = []

    def on_camera(address, txt):
        addresses.append(address)
        seen.set()

    finder = discovery.MacDiscovery(cfg, on_camera)
    finder.start(lan.current())
    service = dnssd.Service()
    camera = dnssd.Registration(service, f"cannonball-test-{uuid.uuid4().hex[:8]}", 15740,
                                {consts.CAMERA_TXT_PAIRED_GUID: str(GUID).upper()}, interfaces)
    camera.start()
    try:
        assert seen.wait(10), "record not found"
        assert all(a in finder.lan for a in addresses)
        assert finder.alive(lan.current())
    finally:
        camera.stop()
        service.close()
        finder.close()


class FakeDnssd:
    """dnssd for MacDiscovery without mDNSResponder; refuse() is a Local Network refusal of the current browse."""

    def __init__(self):
        self.services = []

    def Service(self, on_denied):
        service = SimpleNamespace(on_denied=on_denied, failed=threading.Event(), close=lambda: None)
        self.services.append(service)
        return service

    def Registration(self, *args):
        return SimpleNamespace(start=lambda: None, stop=lambda: None)

    def Browser(self, *args):
        return SimpleNamespace(start=lambda: None)

    def refuse(self):
        self.services[-1].on_denied()


def test_a_refusal_is_kept_while_the_browse_restarts(tmp_path, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(discovery.time, "monotonic", lambda: clock[0])
    finder = discovery.MacDiscovery(make_config(tmp_path), lambda address, txt: None)
    finder.dnssd = dnssd = FakeDnssd()
    local = lan.Lan({4: "10.8.0.61"}, (ipaddress.IPv4Network("10.8.0.0/24"),))
    finder.start(local)
    assert not finder.denied()
    dnssd.refuse()
    assert finder.denied() and finder.alive(local)
    clock[0] += consts.LOCAL_NETWORK_RECHECK
    assert finder.denied() and not finder.alive(local)  # time to ask again
    finder.restart(local)
    assert finder.denied() and finder.alive(local)  # the new browse has not answered yet
    clock[0] += 1
    dnssd.refuse()
    clock[0] += consts.LOCAL_NETWORK_RECHECK - 1
    assert finder.denied()
    finder.restart(local)
    clock[0] += consts.LOCAL_NETWORK_RECHECK  # the user allowed access: no refusal this time
    assert not finder.denied() and finder.alive(local)


class Recorder(discovery.Discovery):
    """A backend that only counts starts; healthy unless told otherwise."""

    RESPONDER = "the recorder"

    def __init__(self, cfg):
        super().__init__(cfg, lambda address, txt: None)
        self.calls, self.healthy = [], True

    def _start(self):
        self.calls.append("start")

    def _healthy(self):
        return self.healthy

    def announce(self):
        pass

    def close(self):
        self.calls.append("close")


def test_restarts_when_the_local_network_changes(tmp_path):
    d = Recorder(make_config(tmp_path))
    offline = lan.Lan({}, ())
    d.start(offline)  # before Wi-Fi is up
    assert d.alive(offline)
    joined = lan.Lan({4: "10.9.1.20"}, (ipaddress.IPv4Network("10.9.1.0/24"),))
    assert not d.alive(joined)
    d.restart(joined)
    assert d.alive(joined) and d.calls == ["start", "close", "start"] and d.lan == joined
    readdressed = lan.Lan({4: "10.9.1.21"}, joined.networks)  # a new address on the same interface
    assert not d.alive(readdressed)
    widened = lan.Lan(joined.interfaces, (ipaddress.IPv4Network("10.9.0.0/23"),))  # same address, wider subnet
    assert not d.alive(widened)
    d.restart(widened)
    assert "10.9.0.9" in d.lan
    d.healthy = False
    assert not d.alive(widened)


def test_start_logs_the_responder_and_interfaces(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(discovery.socket, "if_indextoname", lambda index: {7: "eth0"}[index])
    caplog.set_level("INFO", logger=discovery.__name__)
    Recorder(make_config(tmp_path)).start(lan.Lan({7: "10.8.0.61"}, (ipaddress.IPv4Network("10.8.0.0/24"),)))
    assert "mDNS through the recorder" in caplog.text
    assert "local network: 10.8.0.0/24, on eth0 10.8.0.61" in caplog.text


def test_start_without_an_interface_names_the_responder(tmp_path, caplog):
    caplog.set_level("INFO", logger=discovery.__name__)
    Recorder(make_config(tmp_path)).start(lan.Lan({}, ()))
    assert "mDNS through the recorder" in caplog.text and "no Wi-Fi or Ethernet network yet" in caplog.text


def test_interface_gone_is_logged_by_index(monkeypatch):
    def gone(index):
        raise OSError("no such device")

    monkeypatch.setattr(discovery.socket, "if_indextoname", gone)
    assert discovery._interface_name(7) == "7"


def test_every_record_is_logged(found, caplog):
    d, seen = found
    caplog.set_level("DEBUG", logger=discovery.__name__)
    d.found("10.8.0.60", {consts.CAMERA_TXT_PAIRED_GUID: "someone else", "vever.canon.com": "1-0000-0000-00-00-00"})
    assert seen == []
    assert "mDNS record from 10.8.0.60" in caplog.text and "1-0000-0000-00-00-00" in caplog.text


def test_zeroconf_waits_quietly_for_an_interface(tmp_path, caplog):
    cfg = make_config(tmp_path)
    offline = lan.Lan({}, ())
    d = discovery.ZeroconfDiscovery(cfg, lambda address, txt: None)
    d.start(offline)
    assert d.alive(offline)  # nothing to restart until an interface appears
    d.announce()
    assert caplog.text.count("no Wi-Fi or Ethernet network") == 1


@pytest.mark.skipif(sys.platform != "darwin", reason="mDNSResponder")
def test_dnssd_service_closes_after_its_thread_failed():
    from cannonball import dnssd

    service = dnssd.Service()
    wake = (service._wake_r, service._wake_w)
    released = []
    service.lib = SimpleNamespace(DNSServiceRefDeallocate=released.append)
    held_r, held_w = os.pipe()  # stands in for an operation's socket

    def fail():
        raise RuntimeError("boom")

    service.call(lambda: service._ops.__setitem__(held_r, dnssd._Op("ref", None)))
    service.call(fail)
    assert service.failed.wait(1)
    service._thread.join(1)
    service.close()  # must not touch closed or reused descriptors
    for fd in wake:
        with pytest.raises(OSError):
            os.fstat(fd)
    assert released == ["ref"]  # the operation the dead thread held
    os.close(held_r)
    os.close(held_w)
