<!-- AI-only. Terse facts. -->
# Docker deployment (Linux host) — 2026-12-29, 2026-12-30
**Status:** on the `docker` branch, not merged into main. Verified 2026-12-30 (local build): image builds, starts, logs `mDNS through python-zeroconf` and `local network: ...`, has no avahi tools, pings as non-root. Untested: camera discovery from a container on a Linux host.

## Product
- Issue #1: run Cannonball in Docker on a Linux server/NAS. Owner, verbatim: "for the average user, this tool works out of the box without any tweaking or complexity. Someone that wants to run in a docker container is a more advanced user and should be willing to spend more configuration effort." → Docker never adds steps, settings or code paths to the regular install.
- Files: `packaging/docker/{Dockerfile, Dockerfile.dockerignore (allowlist), compose.yaml, entrypoint.sh, ci-wait.sh, README.md}`; CI `.github/workflows/docker.yml`.
- `network_mode: host` required: camera finds Cannonball through multicast on the LAN. Not expected to work: bridge networking; Docker Desktop on macOS/Windows (containers on the VM's 192.168.65.0/24, not the LAN); rootless Docker.
- `lan` under host networking: sysfs shows the host's devices → normal hardware test. In its own container netns (no device-backed sysfs entry) → every interface counts as LAN (2026-12-29-local-network-scope).
- The Docker README's install step checks out the latest tag → `packaging/docker` must be in a release before the README's steps work.
- Testing: Docker Desktop on a Mac cannot test camera discovery; needs a Linux host or a bridged Linux VM.

## Image and compose decisions
- Base `python:<ver>-slim-trixie` pinned by digest. Debian packages `iputils-ping`, `libcap2-bin` (purged after `setcap`) unpinned (exception to rule pinned-wheels-only; see ARCHITECTURE.md and 2026-11-20-dependencies-supply-chain); no avahi tools.
- `setcap cap_net_raw+p /usr/bin/ping`: host networking shares the host's `net.ipv4.ping_group_range`, which often forbids unprivileged ping. Compose `cap_drop: [ALL]`, `cap_add: [NET_RAW]`; omits `no-new-privileges` on purpose (it stops ping from using its file capability).
- `entrypoint.sh` refuses uid 0, gid 0 and supplementary group 0: without a user namespace, container uid 0 is host uid 0, on the host's network namespace; gid 0 gets every host file granted to group 0.
- `HOME=/data` (settings, state, `Pictures` on one volume), `PYTHONNOUSERSITE=1` and `python -s`: the writable volume must not inject code via `~/.local`.
- `chmod -R a+rX,go-w /app` after COPY: COPY keeps checkout modes; a strict build-host umask left `/app` unreadable to the non-root user.
- `/etc/localtime` mounted read-only: camera capture times are naive local time; a UTC container shifted every saved mtime.
- Long-syntax binds with `create_host_path: false`: a missing/unmounted folder stops the start instead of Docker creating an empty root-owned one.
- json-file log rotation (`max-size: 10m`, `max-file: 3`).
- Compose `name: cannonball`: default project name from the folder ("docker") collides on a NAS.
- Compose `user:` from `.env` (`CANNONBALL_UID/GID`, `:?` errors when unset). README asks for a dedicated system user, not the user's own login account: with host networking the container can reach the desktop session's sockets (abstract ones too), whose services accept any peer running as that uid.
- User-specific settings go in `.env`, never in tracked `compose.yaml`: `git checkout <tag>` refuses to switch when the tag changes a locally edited tracked file.

## Discovery
- No Docker-specific discovery code: the container, like any Linux host, announces through `ZeroconfDiscovery`, only on `lan` interfaces (rules linux-mdns-via-zeroconf, network-scope). The host's avahi-daemon can keep running; no need to stop it (README step 4).

## CI (`.github/workflows/docker.yml`)
- Separate workflow: a Docker Hub/Debian outage never gates a release (`scripts/release.sh` waits for `test.yml` only).
- Runs `compose.yaml` as uid 4321 (not the image's 1000). Asserts: host network mode, running, not restarted; `mDNS through python-zeroconf` in the logs; photos mount writable; ping works with the runner's `ping_group_range` set to `1 0` (the runner's default range allows unprivileged ping, so without `1 0` ping passes even if `setcap` is missing); GUID survives `--force-recreate` (matches `GUID <guid>,` with the comma so `pairing GUID changed from` cannot match); root user/group refusal under `timeout`; exit 0 on stop.
- Log lines it matches carry source comments (`__main__.py` GUID line; one comment in `discovery.py` above the `mDNS through` and `local network: ` lines): changing one of these log lines → update the matching pattern in `docker.yml`.

## Dead ends / rejected
- Stripping setuid bits from the image: no reachable path to euid 0; defense in depth only.
- Announcing through the host's avahi-daemon over a mounted D-Bus socket (opt-in `compose.override.yaml`, `avahi-utils` in the image; removed 2026-12-30): Canon cameras accept only answers with the records in the additional section, IPv4 first, which avahi never sends, so it can never work (2026-12-30-linux-zeroconf-responder).
- Rejecting the host's own address as a camera: changes camera handling for every user; anyone on the LAN can already pose as the camera.
- Image `USER 65532`: compose always sets `user`.
- Debian snapshot pinning (snapshot.debian.org): brittle, every security fix needs a manual snapshot-date bump; users refresh with `docker compose build --no-cache`.
- Dependabot: not added; left for the owner to decide.
- Container registry: deferred. Plan: requester tests the `docker` branch first; then on release publish multi-arch (amd64, arm64, armv7) to Docker Hub (owner has an account; needs a `DOCKERHUB_TOKEN` secret) and ghcr.io.

**Touches:** part packaging, part discovery, part lan, interface supervisor→discovery, interface build→release, rule pinned-wheels-only, rule network-scope, rule linux-mdns-via-zeroconf, `packaging/docker/`, `.github/workflows/docker.yml`, `cannonball/discovery.py`, `cannonball/__main__.py`
