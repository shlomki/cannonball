"""A camera session end to end against the fake camera, including failures.

The rule under test throughout: an image is acknowledged to the camera only
after it is completely on disk (or, unread, when download.include_extensions
leaves it out), and anything that goes wrong before that leaves it on the
camera's list and no partial file under its name.
"""

import dataclasses
import os
import stat
import threading
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import CHUNK, GUID, images, make_config
from fakecam import FakeCamera, Image

from cannonball import canon, consts, disk, ptpip, worker
from cannonball.ptpip import ProtocolError
from cannonball.status import Event, Progress
from cannonball.worker import Session


def run(cfg):
    events = []
    code = Session(cfg, "127.0.0.1", lambda: None, events.append).run()
    return code, events


def saved(cfg):
    return sorted(p for p in cfg.download.destination.rglob("*") if p.is_file())


def partial(path: Path) -> Path:
    return path.with_name(consts.PARTIAL_NAME.format(name=path.name))


def expected_path(cfg, img: Image):
    return cfg.download.destination / datetime.strptime(img.time1[:15], "%Y%m%dT%H%M%S").strftime("%Y_%m_%d") / img.name


def acks_only_when_saved(cam, cfg):
    """Check, at the moment of each acknowledgement, that the file is complete."""

    def check(img):
        path = expected_path(cfg, img)
        if not path.exists() or path.read_bytes() != img.data:
            cam.errors.append(f"{img.name} acknowledged before it was saved")
        if partial(path).exists():
            cam.errors.append(f"{img.name} acknowledged with a partial file around")

    cam.on_ack = check


SIZES = [1, CHUNK - 1, CHUNK, CHUNK + 1, 5 * CHUNK + 123]


def test_full_session(cfg_for):
    imgs = images(*SIZES)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        acks_only_when_saved(cam, cfg)
        code, events = run(cfg)
    assert code == worker.OK
    assert cam.errors == []
    assert cam.acked == [img.handle for img in imgs]
    for img in imgs:
        path = expected_path(cfg, img)
        assert path.read_bytes() == img.data
        when = datetime.strptime(img.time1[:15], "%Y%m%dT%H%M%S").timestamp()
        assert os.stat(path).st_mtime == when
    assert not list(cfg.download.destination.rglob(consts.PARTIAL_NAME.format(name="*")))
    # Canon's sequence: session setup, then per image, then the finish.
    codes = [code for code, _ in cam.ops]
    assert cam.ops[0] == (canon.OPEN_SESSION, (canon.SESSION_ID,))
    assert cam.ops[1 : 1 + len(canon.SETUP)] == canon.SETUP
    assert cam.ops[-len(canon.FINISH) :] == canon.FINISH
    assert codes.count(0x913F) == 1  # only before the first read
    assert [p.event for p in events].count(Event.SAVED) == len(imgs)
    assert events[-1] == Progress(Event.FINISHED, count=len(imgs))


def test_reads_are_sequential_chunks(cfg_for):
    imgs = images(3 * CHUNK + 10)
    with FakeCamera(GUID, imgs) as cam:
        run(cfg_for(cam.port))
    reads = [p for code, p in cam.ops if code == canon.READ]
    assert reads == [(imgs[0].handle, off, min(CHUNK, len(imgs[0].data) - off), 0, 0) for off in range(0, len(imgs[0].data), CHUNK)]


def test_no_images(cfg_for):
    with FakeCamera(GUID, []) as cam:
        code, _ = run(cfg_for(cam.port))
    assert code == worker.OK
    assert cam.ops[-len(canon.FINISH) :] == canon.FINISH
    assert not any(code == canon.READ for code, _ in cam.ops)


def test_extension_filter_downloads_raw_only_and_acknowledges_jpeg(cfg_for):
    jpeg = Image("B:/DCIM/100CANON/IMG_0001.JPG", b"jpeg")
    raw = Image("B:/DCIM/100CANON/IMG_0001.CR3", b"raw")
    with FakeCamera(GUID, [jpeg, raw]) as cam:
        cfg = cfg_for(cam.port, **{"download.include_extensions": [".CR3"]})
        code, events = run(cfg)
    assert code == worker.OK
    assert cam.acked == [jpeg.handle, raw.handle]
    assert [path.name for path in saved(cfg)] == [raw.name]
    reads = [params[0] for op, params in cam.ops if op == canon.READ]
    assert reads == [raw.handle]
    # BEFORE_FIRST_READ is sent right before the first READ; the skipped first image does not trigger it.
    first_read = next(i for i, (op, _) in enumerate(cam.ops) if op == canon.READ)
    assert cam.ops[first_read - len(canon.BEFORE_FIRST_READ) : first_read] == canon.BEFORE_FIRST_READ
    assert [p for p in events if p.event in (Event.RECEIVING, Event.SAVED)] == [Progress(Event.RECEIVING, file=raw.name), Progress(Event.SAVED)]
    assert events[-1] == Progress(Event.FINISHED, count=1)


def test_a_skip_between_downloads_keeps_the_session_going(cfg_for):
    first, jpeg, last = (Image(f"B:/DCIM/100CANON/IMG_000{i}.{ext}", bytes([i]) * 100) for i, ext in ((1, "CR3"), (2, "JPG"), (3, "CR3")))
    with FakeCamera(GUID, [first, jpeg, last]) as cam:
        code, events = run(cfg_for(cam.port, **{"download.include_extensions": [".cr3"]}))
    assert code == worker.OK
    assert cam.acked == [first.handle, jpeg.handle, last.handle]
    assert [params[0] for op, params in cam.ops if op == canon.READ] == [first.handle, last.handle]
    assert cam.ops.count(canon.BEFORE_FIRST_READ[0]) == 1  # the first-read setup, once
    assert events[-1] == Progress(Event.FINISHED, count=2)


def test_a_session_that_skips_every_image_reports_none(cfg_for):
    with FakeCamera(GUID, images(100, 200)) as cam:
        code, events = run(cfg_for(cam.port, **{"download.include_extensions": [".cr3"]}))
    assert code == worker.OK
    assert events == [Progress(Event.CONNECTED), Progress(Event.FINISHED, count=0)]


def test_a_skipped_image_of_size_zero_is_still_never_acknowledged(cfg_for):
    img = Image("B:/DCIM/100CANON/IMG_0001.CR3", b"", size=0)
    with FakeCamera(GUID, [img]) as cam:
        with pytest.raises(worker.SessionError, match="size 0"):
            run(cfg_for(cam.port, **{"download.include_extensions": [".jpg"]}))
    assert cam.acked == []


def test_a_skipped_image_needs_no_disk_space_or_folder(cfg_for, monkeypatch):
    img = images(5000)[0]
    monkeypatch.setattr(worker.shutil, "disk_usage", lambda path: SimpleNamespace(free=0))
    with FakeCamera(GUID, [img]) as cam:
        cfg = cfg_for(cam.port, **{"download.include_extensions": [".cr3"]})
        assert run(cfg)[0] == worker.OK
    assert cam.acked == [img.handle]
    assert not cfg.download.destination.exists()


def test_a_skipped_image_gets_exactly_what_an_already_saved_one_gets(cfg_for):
    img = images(5000)[0]
    with FakeCamera(GUID, [img]) as cam:
        cfg = cfg_for(cam.port, **{"download.include_extensions": [".cr3"]})
        assert run(cfg)[0] == worker.OK
    skipped = cam.ops
    assert saved(cfg) == []
    h = img.handle
    assert skipped == [(canon.OPEN_SESSION, (canon.SESSION_ID,)), *canon.SETUP, (canon.OBJECT_INFO, (h,)),
                       (canon.TRANSFER_COMPLETE, (h,)), (canon.SAVE_COMPLETE, (h, 0)), (canon.GET_EVENT, ()), *canon.FINISH]

    path = expected_path(cfg, img)
    path.parent.mkdir(parents=True)
    path.write_bytes(img.data)
    with FakeCamera(GUID, [img]) as cam:
        assert run(cfg_for(cam.port))[0] == worker.OK
    assert skipped == cam.ops
    assert not any(op == canon.READ for op, _ in skipped)


def test_an_image_without_a_known_type_is_downloaded_despite_the_filter(cfg_for):
    img = Image("B:/DCIM/100CANON/IMG_0001.XYZ", b"unknown")
    with FakeCamera(GUID, [img]) as cam:
        cfg = cfg_for(cam.port, **{"download.include_extensions": [".jpg"]})
        assert run(cfg)[0] == worker.OK
    assert [path.read_bytes() for path in saved(cfg)] == [img.data]
    assert [path.name for path in saved(cfg)] == [canon.FALLBACK_NAME.format(handle=img.handle)]


def polls_once(ops):
    """The ops with each sequence of consecutive GetEvents kept as one: the number
    of idle polls depends on timing."""
    return [op for i, op in enumerate(ops) if op[0] != canon.GET_EVENT or i == 0 or ops[i - 1][0] != canon.GET_EVENT]


SHOT_TIMING = {"timing.idle_timeout": 1.0, "timing.event_poll": 0.01, "timing.offer_wait": 0.2}


@pytest.mark.parametrize("new_folder", [False, True])
def test_a_shot_that_is_announced_gets_exactly_the_ops_of_an_offered_one(tmp_path, new_folder):
    """A photo shot during a session: offered as usual (no notice); announced and
    offered at once or two polls later (90D), also when the notice comes after the
    session was quiet for longer than offer_wait (table 30: over 30 polls of 10 ms)
    and the offer two polls after it; or only announced (EOS R). Cannonball sends the
    same ops for each, and never asks for a folder."""
    runs = []
    late = {"timing.idle_timeout": 3.0}  # 30 polls must fit in it on a slow machine
    cameras = [({"first_offer": 2}, None, {}), ({}, 2, {}), ({"first_offer": 4}, 2, {}),
               ({"first_offer": 32}, 30, late), ({"offer_shots": False}, 2, {})]
    for i, (camera, table, timing) in enumerate(cameras):
        shot = images(300)
        offered, camera["shots"] = (shot, {}) if table is None else ([], {table: shot})
        with FakeCamera(GUID, offered, new_folder=new_folder, **camera) as cam:
            cfg = make_config(tmp_path / str(i), cam.port, **{**SHOT_TIMING, **timing})
            code, events = run(cfg)
        assert code == worker.OK
        assert cam.acked == [shot[0].handle]
        assert expected_path(cfg, shot[0]).read_bytes() == shot[0].data
        assert events[-1] == Progress(Event.FINISHED, count=1)
        runs.append(polls_once(cam.ops))
    h = shot[0].handle
    assert runs[0] == [(canon.OPEN_SESSION, (canon.SESSION_ID,)), *canon.SETUP, (canon.GET_EVENT, ()),
                       (canon.OBJECT_INFO, (h,)), *canon.BEFORE_FIRST_READ, (canon.READ, (h, 0, 300, 0, 0)),
                       (canon.STATUS, (canon.STORAGE,)), (canon.PROGRESS, (h, canon.PROGRESS_DONE)),
                       (canon.TRANSFER_COMPLETE, (h,)), (canon.SAVE_COMPLETE, (h, 0)), (canon.GET_EVENT, ()), *canon.FINISH]
    assert all(r == runs[0] for r in runs)


def test_a_shot_announced_while_another_image_is_offered_waits_its_turn(tmp_path):
    """The 90D announces a shot while it is still sending; Cannonball takes the
    images in the order the camera offers them, as if there were no notice."""
    runs = []
    for i, announce in enumerate((True, False)):
        first, shot = images(100, 200)
        with FakeCamera(GUID, [first] if announce else [first, shot], shots={1: [shot]} if announce else {}) as cam:
            assert run(make_config(tmp_path / str(i), cam.port, **SHOT_TIMING))[0] == worker.OK
        assert cam.acked == [first.handle, shot.handle]
        runs.append(polls_once(cam.ops))
    assert runs[0] == runs[1]


def test_a_notice_for_an_image_already_received_is_ignored(tmp_path):
    runs = []
    for i, late_notice in enumerate((True, False)):
        img = images(100)[0]
        with FakeCamera(GUID, [img], shots={3: [img]} if late_notice else {}, offer_shots=False) as cam:
            assert run(make_config(tmp_path / str(i), cam.port, **SHOT_TIMING))[0] == worker.OK
        assert cam.acked == [img.handle]
        runs.append(polls_once(cam.ops))
    assert runs[0] == runs[1]


@pytest.mark.parametrize("table", [1, 2])
def test_a_shot_the_camera_only_announces_is_downloaded_after_the_offered_images(cfg_for, table):
    """Announced in the table that offers the first image, or in a later one."""
    first, shot = images(100, 200)
    with FakeCamera(GUID, [first], shots={table: [shot]}, offer_shots=False) as cam:
        cfg = cfg_for(cam.port, **SHOT_TIMING)
        acks_only_when_saved(cam, cfg)
        code, events = run(cfg)
    assert code == worker.OK
    assert cam.errors == []
    assert cam.acked == [first.handle, shot.handle]
    assert events[-1] == Progress(Event.FINISHED, count=2)


def test_an_announced_shot_is_fetched_before_the_session_ends_even_if_offer_wait_is_longer(cfg_for):
    shot = images(100)
    with FakeCamera(GUID, [], shots={2: shot}, offer_shots=False) as cam:
        code, events = run(cfg_for(cam.port, **{**SHOT_TIMING, "timing.offer_wait": 60}))
    assert code == worker.OK
    assert cam.acked == [shot[0].handle]
    assert events[-1] == Progress(Event.FINISHED, count=1)


def test_an_announced_shot_is_fetched_after_offer_wait_not_idle_timeout(cfg_for):
    shot = images(100)
    acked_at = []
    with FakeCamera(GUID, [], shots={2: shot}, offer_shots=False) as cam:
        cam.on_ack = lambda img: acked_at.append(time.monotonic())
        start = time.monotonic()
        assert run(cfg_for(cam.port, **{"timing.event_poll": 0.05, "timing.offer_wait": 0.2, "timing.idle_timeout": 4.0}))[0] == worker.OK
    assert len(acked_at) == 1 and acked_at[0] - start < 2.0


def test_an_offer_past_offer_wait_is_taken_before_an_announced_shot(cfg_for):
    first, shot = images(100, 200)
    timing = {"timing.event_poll": 0.3, "timing.offer_wait": 0.2, "timing.idle_timeout": 1.0}
    with FakeCamera(GUID, [first], shots={1: [shot]}, offer_shots=False, first_offer=2) as cam:
        assert run(cfg_for(cam.port, **timing))[0] == worker.OK
    assert cam.acked == [first.handle, shot.handle]


def test_a_repeated_notice_does_not_keep_the_session_waiting(cfg_for):
    shot = images(100)
    with FakeCamera(GUID, [], shots={2: shot}, offer_shots=False, repeat_notices=True) as cam:
        result = []
        session = threading.Thread(target=lambda: result.append(run(cfg_for(cam.port, **SHOT_TIMING))[0]), daemon=True)
        session.start()
        session.join(timeout=10)
    assert result == [worker.OK]
    assert cam.acked == [shot[0].handle]


def test_a_session_keeps_at_most_max_unoffered_announced_shots(cfg_for, monkeypatch, caplog):
    monkeypatch.setattr(worker, "MAX_UNOFFERED", 2)
    shots = images(100, 200, 300, 400)
    with FakeCamera(GUID, [], shots={2: shots}, offer_shots=False) as cam:
        assert run(cfg_for(cam.port, **SHOT_TIMING))[0] == worker.OK
    assert cam.acked == [shots[0].handle, shots[1].handle]
    assert [r.levelname for r in caplog.records if "ignoring the rest" in r.getMessage()] == ["WARNING"]


def test_pairing_request_is_finished_at_once(cfg_for):
    """A first GetEvent table with 0xC1B1 in a state a sending camera does not use and no image,
    as reported for an EOS R being paired: the setup, then the finish, as ITU2 pairs
    (epsimatic PROTOCOL.md section 6.1)."""
    with FakeCamera(GUID, [], request_auto_send=0) as cam:
        code, events = run(cfg_for(cam.port, **{"timing.idle_timeout": 1}))
    assert code == worker.OK
    assert cam.ops == [(canon.OPEN_SESSION, (canon.SESSION_ID,)), *canon.SETUP, *canon.FINISH]
    assert events[-1] == Progress(Event.FINISHED, count=0)


@pytest.mark.parametrize("state", [None, 2, 3])  # no 0xC1B1; the EOS 90D's: sending, and sent its last image
@pytest.mark.parametrize("first_offer", [1, 2])  # the first image in the first table, or in the next
def test_auto_send_states_of_a_sending_camera_are_a_transfer(cfg_for, state, first_offer):
    imgs = images(10, CHUNK + 1)
    with FakeCamera(GUID, imgs, request_auto_send=state, first_offer=first_offer) as cam:
        code, _ = run(cfg_for(cam.port, **{"timing.idle_timeout": 2}))
    assert code == worker.OK
    assert cam.acked == [img.handle for img in imgs]
    first_read = next(i for i, (op, _) in enumerate(cam.ops) if op == canon.READ)
    assert [op for op, _ in cam.ops[:first_read]].count(canon.GET_EVENT) == first_offer


@pytest.mark.parametrize("drop_after", [0, 1, CHUNK - 1, CHUNK, 2 * CHUNK + 5])
def test_dropped_mid_file_then_resent_from_scratch(cfg_for, drop_after):
    imgs = images(3 * CHUNK + 7, 1000)
    with FakeCamera(GUID, imgs, drop_after=drop_after) as cam:
        cfg = cfg_for(cam.port)
        acks_only_when_saved(cam, cfg)
        with pytest.raises((OSError, ProtocolError, worker.SessionError)):
            run(cfg)
        assert cam.acked == []
        assert not expected_path(cfg, imgs[0]).exists()

        first_read_of_session_two = len(cam.ops)
        code, _ = run(cfg)
    assert code == worker.OK
    assert cam.errors == []
    assert cam.acked == [img.handle for img in imgs]
    reads = [p for code, p in cam.ops[first_read_of_session_two:] if code == canon.READ]
    assert reads[0][:2] == (imgs[0].handle, 0)  # restarted from the beginning
    assert expected_path(cfg, imgs[0]).read_bytes() == imgs[0].data
    assert not list(cfg.download.destination.rglob(consts.PARTIAL_NAME.format(name="*")))


@pytest.mark.parametrize("op", [canon.OBJECT_INFO, canon.READ, canon.TRANSFER_COMPLETE, canon.GET_EVENT])
def test_camera_stops_answering(cfg_for, op):
    imgs = images(2 * CHUNK)
    nth = 2 if op == canon.GET_EVENT else 1  # the first GetEvent is part of setup
    with FakeCamera(GUID, imgs, hang_on=(op, nth)) as cam:
        cfg = cfg_for(cam.port, **{"timing.op_timeout": 0.5, "timing.read_timeout": 0.5})
        started = time.monotonic()
        with pytest.raises(OSError):  # socket timeout
            run(cfg)
        assert time.monotonic() - started < 5
        acked_first = list(cam.acked)
        code, _ = run(cfg)
    assert code == worker.OK
    if op in (canon.OBJECT_INFO, canon.READ, canon.TRANSFER_COMPLETE):
        assert acked_first == []
    assert cam.acked == [imgs[0].handle]
    assert expected_path(cfg, imgs[0]).read_bytes() == imgs[0].data


def test_first_read_may_outlast_op_timeout(cfg_for):
    """The 90D prepares the first image of a session for over 10 s before sending a byte."""
    imgs = images(2 * CHUNK, CHUNK)
    with FakeCamera(GUID, imgs, first_read_wait=1.0) as cam:
        cfg = cfg_for(cam.port, **{"timing.op_timeout": 0.5, "timing.read_timeout": 2})
        code, _ = run(cfg)
    assert code == worker.OK
    assert cam.acked == [img.handle for img in imgs]


@pytest.mark.parametrize("op", [canon.OBJECT_INFO, canon.READ, canon.TRANSFER_COMPLETE, canon.SAVE_COMPLETE, 0x9114, 0x913D])
def test_error_response_ends_the_session(cfg_for, op):
    imgs = images(1000)
    with FakeCamera(GUID, imgs, fail_on={op: 0x2002}) as cam:
        with pytest.raises(worker.SessionError):
            run(cfg_for(cam.port))
    assert cam.acked == []


def test_zero_size_is_never_saved_or_acknowledged(cfg_for):
    imgs = [Image("B:/DCIM/100CANON/IMG_0001.JPG", b"", size=0)]
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        with pytest.raises(worker.SessionError):
            run(cfg)
    assert cam.acked == []
    assert saved(cfg) == []


def test_camera_has_fewer_bytes_than_it_reported(cfg_for):
    img = images(1000)[0]
    img.size = 1500
    with FakeCamera(GUID, [img]) as cam:
        cfg = cfg_for(cam.port)
        with pytest.raises(worker.SessionError):
            run(cfg)
    assert cam.acked == []
    assert saved(cfg) == []  # nor a partial file


def test_short_reads(cfg_for):
    imgs = images(3 * CHUNK + 1)
    with FakeCamera(GUID, imgs, short_reads=True) as cam:
        cfg = cfg_for(cam.port)
        code, _ = run(cfg)
    assert code == worker.OK
    assert expected_path(cfg, imgs[0]).read_bytes() == imgs[0].data


def test_already_saved_is_acknowledged_without_download(cfg_for):
    imgs = images(5000)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        path = expected_path(cfg, imgs[0])
        path.parent.mkdir(parents=True)
        path.write_bytes(imgs[0].data)
        code, _ = run(cfg)
    assert code == worker.OK
    assert cam.acked == [imgs[0].handle]
    assert not any(code == canon.READ for code, _ in cam.ops)


def test_name_collision_gets_a_suffix(cfg_for):
    imgs = images(5000)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        path = expected_path(cfg, imgs[0])
        path.parent.mkdir(parents=True)
        path.write_bytes(b"another photo")
        run(cfg)
    assert path.read_bytes() == b"another photo"
    assert path.with_name(path.stem + "_1" + path.suffix).read_bytes() == imgs[0].data


def age(path: Path, seconds: float) -> None:
    then = time.time() - seconds
    os.utime(path, (then, then))


def test_abandoned_partial_file_is_replaced(cfg_for):
    imgs = images(5000)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        path = expected_path(cfg, imgs[0])
        path.parent.mkdir(parents=True)
        partial(path).write_bytes(b"x" * 99999)
        age(partial(path), cfg.timing.stall_timeout + 1)
        run(cfg)
    assert path.read_bytes() == imgs[0].data
    assert not partial(path).exists()


def test_partial_file_being_written_is_left_alone(cfg_for):
    imgs = images(5000)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        path = expected_path(cfg, imgs[0])
        path.parent.mkdir(parents=True)
        partial(path).write_bytes(b"another Cannonball's")
        with pytest.raises(worker.SessionError, match="another Cannonball"):
            run(cfg)
    assert cam.acked == [] and not path.exists()
    assert partial(path).read_bytes() == b"another Cannonball's"


@pytest.mark.parametrize("where, removed", [("orphan", True), ("not_ours", False), ("outside", False)])
def test_partial_file_of_a_killed_session_is_removed(cfg_for, tmp_path, where, removed):
    imgs = images(5000)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        target = {
            "orphan": partial(cfg.download.destination / "2020_01_01" / "IMG_0001.JPG"),  # its photo is gone from the camera
            "not_ours": cfg.download.destination / "2020_01_01" / ".IMG_0001.JPG.part",
            "outside": partial(tmp_path / "elsewhere" / "IMG_0001.JPG"),
        }[where]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"x")
        cfg.state_dir.mkdir(parents=True, exist_ok=True)
        (cfg.state_dir / consts.STATE_PARTIAL).write_text(str(target))
        run(cfg)
    assert target.exists() != removed
    assert not (cfg.state_dir / consts.STATE_PARTIAL).exists()


def test_killed_download_is_recorded(cfg_for, monkeypatch):
    imgs = images(5000)
    recorded = []

    def killed(self, handle, size, part, name):
        recorded.append((self.cfg.state_dir / consts.STATE_PARTIAL).read_text())
        raise KeyboardInterrupt  # stands in for a kill: nothing after this line runs in a real one

    monkeypatch.setattr(Session, "receive", killed)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        with pytest.raises(KeyboardInterrupt):
            run(cfg)
    assert recorded == [str(partial(expected_path(cfg, imgs[0])))]


def test_camera_names_cannot_collide_with_partial_files(cfg_for):
    first = NamedImage("B:/DCIM/100CANON/IMG_0001.JPG", b"a" * 100, consts.PARTIAL_NAME.format(name="IMG_0002.JPG"))
    second = NamedImage("B:/DCIM/100CANON/IMG_0002.JPG", b"b" * 200, "IMG_0002.JPG")
    with FakeCamera(GUID, [first, second]) as cam:
        cfg = cfg_for(cam.port)
        code, _ = run(cfg)
    assert code == worker.OK
    assert {p.name: p.read_bytes() for p in saved(cfg)} == {"IMG_0001.JPG": first.data, "IMG_0002.JPG": second.data}



def test_wrong_guid_is_no_camera(cfg_for):
    with FakeCamera(GUID.__class__(int=GUID.int + 1), images(10)) as cam:
        cfg = cfg_for(cam.port, **{"timing.connect_window": 1})
        code, _ = run(cfg)
    assert code == worker.NO_CAMERA
    assert cam.ops == []


def test_nothing_listening_is_no_camera(cfg_for):
    with FakeCamera(GUID, []) as cam:
        port = cam.port
    cfg = cfg_for(port, **{"timing.connect_window": 1})
    started = time.monotonic()
    code, _ = run(cfg)
    assert code == worker.NO_CAMERA
    assert time.monotonic() - started < 3


@pytest.mark.parametrize("fault", ["fragment", "interleave_events", "probe"])
def test_transport_noise(cfg_for, fault):
    imgs = images(CHUNK + 3, 77)
    with FakeCamera(GUID, imgs, packet_size=1000, **{fault: True}) as cam:
        cfg = cfg_for(cam.port)
        acks_only_when_saved(cam, cfg)
        code, _ = run(cfg)
    assert code == worker.OK
    assert cam.errors == []
    assert cam.acked == [img.handle for img in imgs]
    if fault == "probe":
        assert cam.probes_answered == 2  # one on each channel


class NamedImage(Image):
    """An image whose object info reports `name` as its file name."""

    def __init__(self, path, data, reported):
        super().__init__(path, data)
        self.reported = reported

    @property
    def name(self):
        return self.reported


@pytest.mark.parametrize(
    "reported, expected",
    [
        ("../../escaped.JPG", "escaped.JPG"),
        ("../../../../../escaped.JPG", "escaped.JPG"),
        ("{outside}/owned.JPG", "owned.JPG"),
        ("..\\..\\escaped.JPG", "escaped.JPG"),
        ("C:\\escaped.JPG", "escaped.JPG"),
        ("B:escaped.JPG", "escaped.JPG"),
        ("IMG\0.JPG", "IMG_0001.JPG"),
        (".zshenv", "IMG_0001.JPG"),
        ("-rf.JPG", "IMG_0001.JPG"),
        ("IMG_0001.terminal", "IMG_0001.JPG"),
        ("", "IMG_0001.JPG"),
        ("..", "IMG_0001.JPG"),
        ("x" * 200, "IMG_0001.JPG"),
    ],
)
def test_camera_file_names_stay_inside_the_download_folder(cfg_for, tmp_path, reported, expected):
    """A camera's file name never writes outside the download folder."""
    outside = tmp_path / "outside"
    img = NamedImage("B:/DCIM/100CANON/IMG_0001.JPG", b"x" * 100, reported.format(outside=outside))
    destination = tmp_path / "a" / "b" / "c" / "Pictures"  # room to climb out, still inside tmp_path
    with FakeCamera(GUID, [img]) as cam:
        cfg = cfg_for(cam.port, **{"download.destination": str(destination)})
        before = set(tmp_path.rglob("*"))
        code, _ = run(cfg)
    assert code == worker.OK
    new = {p for p in set(tmp_path.rglob("*")) - before if p.is_file() and not p.is_relative_to(cfg.state_dir)}
    assert [p.name for p in new] == [expected]
    assert all(p.resolve().is_relative_to(destination.resolve()) for p in new), new
    assert not outside.exists()


def test_unusable_name_falls_back_to_the_record_path(cfg_for):
    img = NamedImage("B:/DCIM/100CANON/IMG_0042.CR3", b"x" * 100, "../..")
    with FakeCamera(GUID, [img]) as cam:
        cfg = cfg_for(cam.port)
        run(cfg)
    assert [p.name for p in saved(cfg)] == ["IMG_0042.CR3"]


def test_subfolder_cannot_leave_the_download_folder(cfg_for):
    imgs = images(100)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)
        escaping = dataclasses.replace(cfg.download, subfolder="../{date:%Y}")  # config.load refuses this; the worker too
        cfg = dataclasses.replace(cfg, download=escaping)
        with pytest.raises(worker.SessionError, match="inside"):
            run(cfg)
    assert cam.acked == []


def test_file_and_folder_are_flushed_before_the_ack(cfg_for, monkeypatch):
    flushed = {}  # (device, inode) -> what was on disk: a file's size or a folder's names
    real = disk.flush_to_disk

    def recording(fd):
        st = os.fstat(fd)
        flushed[st.st_dev, st.st_ino] = set(os.listdir(fd)) if stat.S_ISDIR(st.st_mode) else st.st_size
        real(fd)

    monkeypatch.setattr(disk, "flush_to_disk", recording)
    imgs = images(5000)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port)

        def check(img):
            path = expected_path(cfg, img)
            file, folder = path.stat(), path.parent.stat()
            if flushed.get((file.st_dev, file.st_ino)) != len(img.data):
                cam.errors.append(f"{path} not flushed whole before the ack")
            if path.name not in flushed.get((folder.st_dev, folder.st_ino), ()):
                cam.errors.append(f"{path.parent} not flushed after the rename")

        cam.on_ack = check
        run(cfg)
    assert cam.errors == []
    assert cam.acked == [imgs[0].handle]


@pytest.mark.parametrize("spare", [-1, 0])
def test_download_keeps_the_reserve_free(cfg_for, monkeypatch, spare):
    imgs = images(5000)
    with FakeCamera(GUID, imgs) as cam:
        cfg = cfg_for(cam.port, **{"download.reserve_mb": 1.0})
        free = cfg.download.reserve + len(imgs[0].data) + spare
        monkeypatch.setattr(worker.shutil, "disk_usage", lambda path: SimpleNamespace(free=free))
        if spare < 0:
            with pytest.raises(worker.SessionError, match="free space"):
                run(cfg)
        else:
            assert run(cfg)[0] == worker.OK
    assert cam.acked == ([] if spare < 0 else [imgs[0].handle])
    assert len(saved(cfg)) == (0 if spare < 0 else 1)


def test_session_uses_the_configured_keepalive(cfg_for, monkeypatch):
    used = []

    class Recording(ptpip.Client):
        def __init__(self, *a, keepalive, **kw):
            used.append(keepalive)
            super().__init__(*a, keepalive=keepalive, **kw)

    monkeypatch.setattr(Session, "client_class", Recording)
    with FakeCamera(GUID, []) as cam:
        run(cfg_for(cam.port, keepalive_misses=4, **{"timing.keepalive_idle": 7, "timing.keepalive_interval": 2}))
    assert used and set(used) == {ptpip.Keepalive(idle=7, interval=2, misses=4)}
