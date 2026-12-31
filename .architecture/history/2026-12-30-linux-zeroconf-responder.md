<!-- AI-only. Terse facts. -->
# Linux responder: python-zeroconf, one instance per interface — 2026-12-30 (contract v8)
**Supersedes:** Linux Avahi backend (`AvahiDiscovery`, removed), dead end "python-zeroconf worse than Avahi on Linux" in 2026-11-19-discovery-bonjour.

## Canon answer rules (proven 2026-12-30, EOS 90D)
- Method: hand-built responder, one variable changed at a time; pass = camera picks the computer within 10-20 s.
- Camera accepts an answer to its PTR query for `_autosendimages._tcp` only if:
  - SRV, TXT and address records are in the additional section (ignored in the answer section);
  - first address record is IPv4 (IPv6 first → rejected; IPv6 after IPv4 → fine).
- Ruled out as causes: TXT/SRV order, NSEC, 10 s republish, VPN records.
- avahi-daemon puts every record in the answer section, AAAA first; no setting changes that → avahi can never announce to a Canon camera.
- python-zeroconf's answer to the query puts SRV, TXT and address records in the additional section, IPv4 first. Its unsolicited announcements put everything in the answer section; the camera ignores them and relies on the query answer.
- Checked by `test_answer_the_camera_accepts`, which calls python-zeroconf's private answer code (`QueryHandler`, `construct_outgoing_multicast_answers`). Any python-zeroconf upgrade: that test must pass and a real camera must still find the computer (rule camera-answer-shape).

## Decisions
- Linux always uses `ZeroconfDiscovery`, even where avahi-daemon runs. Cannonball never asks users to stop avahi, never detects avahi, and never exits over it (rule linux-mdns-via-zeroconf). macOS stays on mDNSResponder (camera ignores a second responder on the same Mac; rule mac-mdns-via-mdnsresponder).
- One python-zeroconf `Zeroconf` per `lan` interface (`_Responder`), each publishing a record with only its own interface's address (RFC 6762 §6.2). Reason: python-zeroconf 0.154.0 multicasts every ServiceInfo address on every interface an instance is bound to.
- Naming: the first instance (the lead) probes (`claim`: `register_service(allow_name_change=True)`); the others publish the name it ended with, without probing (`join`: `cooperating_responders=True`). Reason: on Linux the instances hear one another (IP_MULTICAST_ALL on by default); independently probing instances renamed each other (seen live: `desk` became `desk-2`). `announce()` withdraws every record before the lead probes, else the lead hears the other instances' records and renames.
- SRV host = `discovery.host_name(cfg.name)`: `cfg.name` with each run of characters other than letters, digits and hyphens replaced by a hyphen, plus `-cannonball` (e.g. `desk-cannonball.local.`), never the computer's own host name. Reason: avahi-daemon owns that name; python-zeroconf's IPv4-only A record, its NSEC (no AAAA) and the goodbye on every withdraw would contradict avahi's records. Camera-verified 2026-12-30 (connected 1.7 s after the camera joined the network).
- Announce failure: `ZeroconfDiscovery.announce()` closes itself, then re-raises → `alive()` False. `Supervisor.announce` logs a warning and sets `next_restart = now + DISCOVERY_RETRY` (counted from the failure, not from the start of the announce, because announcing can take seconds); pings and sessions for known hosts continue (rule discovery-failure-never-stops-sessions).

## python-zeroconf 0.154.0 facts the code depends on
- `Zeroconf.close()` does not cancel a `ServiceBrowser` created directly → `_Responder.close` cancels it, then closes the instance (in `finally`).
- `ServiceBrowser.run` does not catch handler exceptions; a crafted PTR whose name is not of the browsed type raises `BadTypeInNameException` from `ServiceInfo()` → `_changed` catches resolve errors, logs DEBUG.
- The browser can call the handler with cached records before `ServiceBrowser()` returns, while `self.browser` is still None → `_resolve` then reads the cache only.
- `cancel()` waits for the browser thread, which first runs every queued event → `ZeroconfDiscovery.close` sets every responder's `closing` Event first; `_changed` returns at once while closing.
- Resolve asks the network only when no other record waits in the browser queue (else cache only): a never-resolving record delays the next one (maybe the camera's) by one `RESOLVE_TIMEOUT` at most. Accepted tradeoff: while other records wait in the browser queue, a record incomplete in the cache is skipped until more of it arrives.

## Limits (accepted)
- A QU or legacy-unicast question gets a unicast reply that can carry another interface's address (every instance hears every interface). The EOS 90D asks QM from port 5353 → answered by multicast.
- Only the lead probes → a name clash on a non-lead network is not detected.

## Dead ends (do not retry)
- Announcing through avahi-daemon (`avahi-publish-service`; `AvahiDiscovery` until 2026-12-30): camera never accepts its answer (rules above).
- One python-zeroconf instance on all interfaces: every interface answers with every address.
- Every per-interface instance probing for the name: instances rename each other.
- Computer's own host name in the SRV record: contradicts avahi-daemon's records.

**Touches:** part discovery, part supervisor, interface supervisor→discovery, rule linux-mdns-via-zeroconf, rule camera-answer-shape, rule discovery-failure-never-stops-sessions, rule network-scope, `cannonball/discovery.py`, `cannonball/__main__.py`, `ZeroconfDiscovery`, `_Responder`, `discovery.host_name`, `Supervisor.announce`, `tests/test_discovery.py`, `requirements/base.txt` zeroconf pin
