<!-- AI-only. Terse facts. -->
# Docker deployment — 2026-12-29
**Status:** planned (Intent); the Docker image is not part of main.

## Decisions
- Issue #1 (requested by shlomki, also the PR #3 reporter): run Cannonball in a Docker container. Owner amenable, as an advanced-user option: Docker users must configure host networking and volume mounts; there is no `networks` setting any more (2026-12-29-local-network-scope). Owner priority: Docker support changes no desktop default (2026-11-20-simplicity-scope).

## Constraints
- Linux, in a container or not, always uses `ZeroconfDiscovery` (2026-12-30-linux-zeroconf-responder).
- With `--network host` the container sees the host's interfaces; `lan` leaves out docker0 and veth (no device in sysfs), so their addresses are not announced. In a container's own network namespace every interface counts (sysfs shows no device).
- Expected not to work: the default bridge network, Docker Desktop on Mac or Windows (the container is not on the camera's LAN); unverified: rootless Docker. python-zeroconf running on a host that also runs avahi-daemon is the normal Linux setup (2026-12-30-linux-zeroconf-responder).
- Camera must hear the multicast announcement on the LAN; Docker's bridge network does not forward mDNS multicast → bridge networking cannot work; host networking required.

**Touches:** Intent Docker deployment, part discovery, interface supervisor→discovery, rule network-scope, `ZeroconfDiscovery`, `cannonball/discovery.py`, `cannonball/lan.py`
