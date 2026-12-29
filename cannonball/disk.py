"""Writes that survive a crash or power loss."""

import errno
import fcntl
import functools
import logging
import os
import sys
from pathlib import Path

from . import consts

log = logging.getLogger(__name__)

# errno values with which fcntl(F_FULLFSYNC) or fsync() reports that the file system does not support the call.
UNSUPPORTED = {errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOTTY, errno.EINVAL}


def flush_to_disk(fd: int) -> None:
    """Make a file's (or folder's) data survive a power loss. On macOS, fsync()
    leaves it in the drive's cache and F_FULLFSYNC does not (fsync(2)); network
    file systems refuse F_FULLFSYNC, and some refuse to sync a folder at all."""
    if sys.platform == "darwin":
        try:
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
            return
        except OSError as e:
            if e.errno not in UNSUPPORTED:
                raise
    try:
        os.fsync(fd)
    except OSError as e:
        if e.errno not in UNSUPPORTED:
            raise
        _warn_unflushed(e.strerror)  # once per reason per process


@functools.cache
def _warn_unflushed(reason: str) -> None:
    log.warning("the file system cannot flush to disk (%s); saving without a flush", reason)


def flush_folder(folder: Path) -> None:
    """Make the renames in *folder* survive a power loss."""
    fd = os.open(folder, os.O_RDONLY)
    try:
        flush_to_disk(fd)
    finally:
        os.close(fd)


def replace_text(path: Path, text: str) -> None:
    """Replace *path*'s contents with *text*; after a crash or power loss, *path* holds either the old text or all of the new text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(consts.PARTIAL_NAME.format(name=path.name))
    try:
        with part.open("w") as f:
            f.write(text)
            f.flush()
            flush_to_disk(f.fileno())
        part.replace(path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    flush_folder(path.parent)
