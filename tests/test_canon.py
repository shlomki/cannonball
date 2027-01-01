import struct

import pytest

from cannonball import canon


def c1ab(handle, size, path, fmt=0x3801):
    body = struct.pack("<6I", handle, fmt, 0x20, size, 0, handle - 2) + path.encode() + b"\0"
    return struct.pack("<II", 8 + len(body), 0xC1AB) + body


def test_object_record_from_protocol_md():
    # The example in epsimatic's PROTOCOL.md section 5.2.
    data = struct.pack("<IIII", 16, 0xC189, 0xD1A6, 1) + c1ab(0x91903B82, 3832873, "B:/DCIM/100CANON/IMG_0952.JPG") + struct.pack("<II", 8, 0)
    assert canon.objects(data) == [canon.ObjectRecord(0x91903B82, 3832873, "B:/DCIM/100CANON/IMG_0952.JPG", 0x3801)]


def c1a7(handle, size, name, fmt=0x3801, protection=0, kind=0x20):
    """A 0xC1A7 record laid out as an EOS 90D sends it; synthetic values."""
    body = struct.pack("<5IQ2I", handle, 0x20001, fmt, protection, kind, size, 0x91900000, 0x91900010)
    body += name.encode("ascii") + b"\0" + bytes(4)
    return struct.pack("<II", 8 + len(body), 0xC1A7) + body


def test_announced_files_leave_out_folders_and_are_no_offers():
    data = c1a7(0x91900000, 0x40000, "101CANON", fmt=0x3001, protection=1, kind=0x10)
    data += c1a7(0x91900100, 0x40000, "ODDDIR", fmt=0x3000, kind=0x10)  # a folder by its kind alone
    data += c1a7(0x91900011, 2000001, "IMG_0001.CR3", fmt=0xB108) + c1a7(0x91900012, 1000001, "IMG_0001.JPG") + END
    assert canon.announced(data) == [
        canon.ObjectRecord(0x91900011, 2000001, "IMG_0001.CR3", 0xB108),
        canon.ObjectRecord(0x91900012, 1000001, "IMG_0001.JPG", 0x3801),
    ]
    assert canon.objects(data) == []
    assert canon.announced(c1ab(0x91903B82, 3832873, "B:/DCIM/100CANON/IMG_0952.JPG") + END) == []


def test_an_announced_file_too_large_to_read_or_name_too_long_is_left_out():
    data = c1a7(1, 2**32, "IMG_0001.MP4", fmt=0xB982) + c1a7(2, 2**32 - 1, "A" * 124 + ".JPG") + c1a7(3, 4, "A" * 125 + ".JPG")
    assert [(r.size, r.path) for r in canon.announced(data)] == [(2**32 - 1, "A" * 124 + ".JPG"), (4, "")]


def test_events_stop_at_garbage():
    good = c1ab(0x91900010, 2, "a")
    assert len(list(canon.events(good + struct.pack("<II", 4, 0) + good))) == 1  # length < 8
    assert len(list(canon.events(good + struct.pack("<II", 999, 0)))) == 1  # runs past the end
    assert list(canon.events(b"")) == [] and list(canon.events(b"\0" * 7)) == []


def c1b1(state):
    return struct.pack("<III", 12, 0xC1B1, state)


END = struct.pack("<II", 8, 0)


@pytest.mark.parametrize("data, expected", [
    (c1b1(0) + END, 0),
    (c1b1(1) + END, 1),
    (c1b1(2) + END, None),  # the EOS 90D while it sends
    (c1b1(3) + END, None),  # the EOS 90D once it has sent its last image
    (c1b1(3) + c1b1(0) + END, 0),  # the last state counts
    (c1b1(0) + c1b1(3) + END, None),
    (c1b1(0) + c1ab(0x91900010, 2, "a") + END, None),  # an image to send
    (struct.pack("<II", 10, 0xC1B1) + b"\0\0" + END, None),  # a state too short to read
    (struct.pack("<II", 4, 0) + c1b1(0) + END, None),  # garbage first: the parse stops
    (END, None),
    (b"", None),
])
def test_pairing_request(data, expected):
    assert canon.pairing_request(data) == expected


def test_short_object_record_is_skipped():
    body = struct.pack("<5I", 1, 2, 3, 4, 5)
    assert canon.objects(struct.pack("<II", 8 + len(body), 0xC1AB) + body) == []
    body = c1a7(1, 4, "IMG_0001.JPG")[8 : 8 + 35]  # one byte short of the fields before the name
    assert canon.announced(struct.pack("<II", 8 + len(body), 0xC1A7) + body) == []


def info(name="IMG_0952.JPG", t1="20260126T214631.0", t2="20260126T214630.0", size=3832873):
    def p16(s):
        return bytes([len(s) + 1]) + (s + "\0").encode("utf-16le")

    return struct.pack("<3I", 0x20001, 0x3801, size).ljust(0x38, b"\0") + p16(name) + p16(t1) + p16(t2)


def test_object_info():
    assert canon.object_info(info().ljust(158, b"\0")) == canon.ObjectInfo("IMG_0952.JPG", 3832873, 0x3801, "20260126T214631.0", "20260126T214630.0")


def test_object_info_without_timestamps():
    data = info()
    cut = 0x38 + 1 + 2 * len("IMG_0952.JPG\0")
    assert canon.object_info(data[:cut]) == canon.ObjectInfo("IMG_0952.JPG", 3832873, 0x3801, "", "")


def test_object_info_truncated():
    assert canon.object_info(b"") is None
    assert canon.object_info(info()[:0x38]) is None
    assert canon.object_info(info()[: 0x38 + 5]) is None  # name cut short
    assert canon.object_info(info()[:-3]) is None  # second timestamp cut short


def test_overlong_file_name_is_replaced():
    assert canon.file_name(0x2A, "x" * 129 + ".JPG") == "IMG_0000002A"
    assert canon.file_name(0x2A, "x" * 124 + ".JPG") == "x" * 124 + ".JPG"
