# Cannonball for a Linux server or NAS; packaging/docker/README.md explains how to run it.
# Build from the repository root: docker build -f packaging/docker/Dockerfile .
# The base image is pinned by digest (python:3.14.11-slim-trixie, every platform).
FROM python:3.14.11-slim-trixie@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0

# ping tells Cannonball the camera has come online. Debian's ping has no raw-socket
# capability of its own. With network_mode: host, the container gets the host's
# net.ipv4.ping_group_range, which often allows no unprivileged ping, so this step gives ping the capability.
RUN apt-get update \
    && apt-get install -y --no-install-recommends iputils-ping libcap2-bin \
    && setcap cap_net_raw+p /usr/bin/ping \
    && apt-get purge -y libcap2-bin \
    && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

COPY requirements/base.txt /app/requirements.txt
RUN pip install --no-cache-dir --require-hashes --only-binary :all: -r /app/requirements.txt
COPY cannonball /app/cannonball
COPY packaging/docker/entrypoint.sh /app/
# COPY keeps the checkout's file modes, which a strict umask makes unreadable to the
# non-root user.
RUN python -m compileall -f -q /app/cannonball && chmod -R a+rX,go-w /app

# HOME holds Cannonball's own files (~/.config/cannonball, ~/.local/state/cannonball)
# and the photos (~/Pictures), so one volume at /data keeps them.
# PYTHONNOUSERSITE: Python would otherwise run code from ~/.local/lib on that volume.
ENV HOME=/data PYTHONNOUSERSITE=1
RUN mkdir /data && chown 1000:1000 /data
WORKDIR /app
USER 1000:1000
ENTRYPOINT ["/app/entrypoint.sh"]
