"""Canon EOS auto-send: the operation sequence and records ITU2 uses.

The sequence was documented by epsimatic/canon-wifi-downloader, from captures
of Canon Image Transfer Utility 2 talking to an EOS 250D:
https://github.com/epsimatic/canon-wifi-downloader/blob/85b60cd468af20db3940dec9d1ba7d2a7a229afe/PROTOCOL.md
"""

import re
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import PureWindowsPath

RC_OK = 0x2001

OPEN_SESSION = 0x1002
SESSION_ID = 0x41
STORAGE = 0x00020001
ROOT = 0x91900000

GET_EVENT = 0x9116
OBJECT_INFO = 0x9170  # [handle]
READ = 0x9174  # [handle, offset, length, 0, 0]
STATUS = 0x9102  # [STORAGE]
PROGRESS = 0x91E9  # [handle, percent]
PROGRESS_DONE = 100
TRANSFER_COMPLETE = 0x91F0  # [handle]
SAVE_COMPLETE = 0x9177  # [handle, 0]

# After OpenSession. The data of the GetEvent in here lists pending images.
SETUP = [
    (0x9114, (SESSION_ID,)),
    (0x9115, (1,)),
    (GET_EVENT, ()),
    (OBJECT_INFO, (ROOT,)),
    (OBJECT_INFO, (ROOT,)),
    (STATUS, (STORAGE,)),
    (0x913D, (0xFFF,)),
    (0x9101, ()),
    (STATUS, (STORAGE,)),
]
# Once, before the first read of a session.
BEFORE_FIRST_READ = [
    (0x913F, (0x01000000, 0x110, 0x31000000)),
    (0x9101, ()),
]
# CompleteAutoSendImages, event mode off, remote mode off, CloseSession.
FINISH = [
    (0x916D, (0,)),
    (0x9115, (0,)),
    (0x9114, (0,)),
    (0x1003, ()),
]

OBJECT_RECORD = 0xC1AB  # an image the camera wants to send
# ObjectAddedEx64 (libgphoto2 ptp.h): a file or folder the camera just wrote to its card.
# An EOS 90D then offers each new image in turn; an EOS R announces a photo shot during
# a session and never offers it.
OBJECT_ADDED = 0xC1A7
FOLDER = 0x3001  # object format PTP_OFC_Association (libgphoto2 ptp.h)
FOLDER_KIND = 0x10  # kind field of a folder's 0xC1A7 record; a file's is 0x20
MAX_OFFER_SIZE = 0xFFFF_FFFF  # 0xC1AB sizes and 0x9174 offsets are u32
# RequestAutoSendImages (libgphoto2 ptp.h). Its body is a u32 state; an EOS 90D sends
# AUTO_SENDING with the images it offers and AUTO_SEND_DONE once it has sent its last one.
REQUEST_AUTO_SEND = 0xC1B1
AUTO_SENDING, AUTO_SEND_DONE = 2, 3
PROPERTY_RECORDS = {0xC189, 0xC18A}  # property values and their allowed values
RECORD_LOG_BYTES = 64

# A camera-supplied file name is used only if it is a plain name like IMG_0001.CR3
# with an extension of a file type Canon cameras make: never one a double-click runs.
MAX_FILE_NAME = 128
FILE_NAME = re.compile(rf"[A-Za-z0-9_][A-Za-z0-9._-]{{0,{MAX_FILE_NAME - 1}}}")
# The file types Canon cameras make, each as the extensions it is spelled with.
MEDIA_TYPES = tuple(map(frozenset, [{".jpg", ".jpeg"}, {".tif", ".tiff"}, {".hif", ".heif", ".heic"}, {".cr2"}, {".cr3"},
                                     {".crw"}, {".mp4"}, {".mov"}, {".avi"}, {".crm"}, {".wav"}, {".thm"}]))
SAME_TYPE = {extension: spellings for spellings in MEDIA_TYPES for extension in spellings}
MEDIA_EXTENSIONS = frozenset(SAME_TYPE)
FALLBACK_NAME = "IMG_{handle:08X}"  # when the camera offers no usable name

TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S"  # object info timestamps, e.g. 20260708T091035.0
TIMESTAMP_LENGTH = len("20260708T091035")


@dataclass(frozen=True)
class ObjectRecord:
    handle: int
    size: int
    path: str  # on the camera, e.g. B:/DCIM/100CANON/IMG_0952.JPG; from announced(), the bare name
    format: int = 0


@dataclass(frozen=True)
class ObjectInfo:
    filename: str
    size: int
    format: int
    time1: str = ""  # e.g. 20260708T091035.0
    time2: str = ""


def events(data: bytes) -> Iterator[tuple[int, bytes]]:
    """Split GetEvent data into (kind, body) records: [u32 length][u32 kind][body].

    A generator, so a reply of many tiny records costs no more memory than the reply.
    """
    pos = 0
    while pos + 8 <= len(data):
        length, kind = struct.unpack_from("<II", data, pos)
        if length < 8 or pos + length > len(data):
            return
        yield kind, data[pos + 8 : pos + length]
        pos += length


def objects(data: bytes) -> list[ObjectRecord]:
    """Images offered in GetEvent data.

    Body: u32 handle, u32 format, u32 (0x20), u32 size, u32 (0),
    u32 thumbnail handle, NUL-terminated path.
    """
    out = []
    for kind, body in events(data):
        if kind != OBJECT_RECORD or len(body) < 24:
            continue
        handle, fmt, _, size = struct.unpack_from("<4I", body)
        path = body[24:].split(b"\0")[0].decode("latin-1")
        out.append(ObjectRecord(handle, size, path, fmt))
    return out


def announced(data: bytes) -> list[ObjectRecord]:
    """Files announced in GetEvent data; path is the bare file name. Folders and files
    over MAX_OFFER_SIZE (no read can reach past it) are left out; a file whose name is
    longer than MAX_FILE_NAME gets path "".

    Body: u32 handle, u32 storage, u32 format, u32 protection, u32 (0x20 file, 0x10
    folder), u64 size, u32 parent folder handle, u32, NUL-terminated name.
    """
    out = []
    for kind, body in events(data):
        if kind != OBJECT_ADDED or len(body) < 36:
            continue
        handle, _, fmt, _, object_kind = struct.unpack_from("<5I", body)
        if fmt == FOLDER or object_kind == FOLDER_KIND:
            continue
        (size,) = struct.unpack_from("<Q", body, 20)
        if size > MAX_OFFER_SIZE:
            continue
        name = body[36 : 36 + MAX_FILE_NAME + 1].split(b"\0")[0]
        out.append(ObjectRecord(handle, size, name.decode("latin-1") if len(name) <= MAX_FILE_NAME else "", fmt))
    return out


def pairing_request(data: bytes) -> int | None:
    """The 0xC1B1 state with which a session's first GetEvent data asks to pair, or None.

    It asks when it offers no image and its last 0xC1B1 state is neither of the two
    a sending camera uses. An EOS R being paired was reported to send 0xC1B1 and no
    image (thomergil/cannonball#3); which state it sends is not known.
    """
    if objects(data):
        return None
    states = [struct.unpack_from("<I", body)[0] for kind, body in events(data) if kind == REQUEST_AUTO_SEND and len(body) >= 4]
    if not states or states[-1] in (AUTO_SENDING, AUTO_SEND_DONE):
        return None
    return states[-1]


def _string(data: bytes, pos: int) -> tuple[str, int]:
    """A u8 length (in UTF-16 code units) followed by UTF-16LE text."""
    if pos >= len(data):
        raise ValueError("truncated")
    end = pos + 1 + 2 * data[pos]
    if end > len(data):
        raise ValueError("truncated")
    return data[pos + 1 : end].decode("utf-16le", "replace").rstrip("\0"), end


def object_info(data: bytes) -> ObjectInfo | None:
    """Decode OBJECT_INFO data: u32 storage, u32 format, u32 size, ..., strings from 0x38."""
    if len(data) < 0x39:
        return None
    _, fmt, size = struct.unpack_from("<3I", data)
    try:
        name, pos = _string(data, 0x38)
        times = []
        for _ in range(2):
            if pos < len(data):
                text, pos = _string(data, pos)
                times.append(text)
    except ValueError:
        return None
    times += [""] * (2 - len(times))
    return ObjectInfo(name, size, fmt, times[0], times[1])


def capture_time(stamp: str) -> datetime | None:
    """The camera's timestamp, without its fraction."""
    try:
        return datetime.strptime(stamp[:TIMESTAMP_LENGTH], TIMESTAMP_FORMAT)
    except ValueError:
        return None


def file_name(handle: int, *candidates: str | None) -> str:
    """A safe local file name for an image: the last component of the first
    candidate that is a plain file name, else one made from the handle.

    The candidates come from the camera, which is untrusted: a name with a
    directory part, a leading dot or dash, characters other than letters,
    digits, '.', '_' and '-', or an extension outside MEDIA_EXTENSIONS is never used.
    """
    for raw in candidates:
        name = PureWindowsPath(raw or "").name  # splits on / and \, and drops a B: drive
        if FILE_NAME.fullmatch(name) and PureWindowsPath(name).suffix.lower() in MEDIA_EXTENSIONS:
            return name
    return FALLBACK_NAME.format(handle=handle)
