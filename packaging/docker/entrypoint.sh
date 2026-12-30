#!/bin/sh
# As root, Cannonball would have root's rights on the host network. Root's group gets
# it the files granted to that group.
if [ "$(id -u)" = 0 ] || [ "$(id -g)" = 0 ] || id -G | tr ' ' '\n' | grep -qx 0; then
    echo "Cannonball does not run as root, or with root's group, in Docker: set CANNONBALL_UID and CANNONBALL_GID to the uid and gid of the user that owns CANNONBALL_DATA and CANNONBALL_PHOTOS (packaging/docker/README.md)." >&2
    exit 1
fi
# -s: no code from ~/.local on the /data volume, whatever PYTHONNOUSERSITE is set to.
exec python -s -m cannonball "$@"
