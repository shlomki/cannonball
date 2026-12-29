<!-- AI-only. Terse facts. -->
# Discovery and announcement (Bonjour) — 2026-11-19..12-29

## Decisions
- Computer publishes `_autosendimages._tcp` with ITU2's TXT (`sid.canon.com` = pairing GUID upper-case, `mn.canon.com` = name, plus `consts.COMPUTER_TXT`). Port in record = `announce_port` (15741); nothing listens on it; Cannonball always connects out.
- Verified (90D): camera opens PTP/IP only after hearing this computer's record announced while the camera is awake, and turns Wi-Fi OFF within seconds otherwise. Hence re-announce when a known host turns reachable, and every `announce_interval` while idle (rule announce-on-wake).
- Camera's own record (`tid.canon.com` = pairing GUID) is not always published after it has found the computer. So camera addresses come from three sources: config `hosts`, discovery, `state_dir/hosts.json` (remembered). Detection speed target: seconds, not 30 s (owner) — ping every `poll_interval` (1 s); a discovery result wakes the supervisor loop.
- GUID reuse: if the camera was paired with Canon ITU2 on this Mac, use ITU2's `ITU-initiatorGUID` from its plist so no re-pairing is needed; the announced non-config GUID is stored so the pairing survives ITU2's removal (2026-12-29-pairing-guid).
- Observed (90D, 2026-12-29): with nothing left to send, the camera does not join Wi-Fi at all; "camera not on the network" after a full sync is normal.
- Backends: macOS → mDNSResponder via ctypes `dnssd.py` (opens no sockets of its own); Linux → Avahi CLI tools when avahi-daemon runs; else python-zeroconf bound to the local network's interfaces.
- Scope: the local network found by `lan`, no setting (2026-12-29-local-network-scope; replaced the private-ranges `networks` default).
- Logging for remote problem reports (2026-12-29): every start logs INFO the responder and the local network with its interfaces; DEBUG logs every mDNS record with full TXT before filtering. README tells reporters to set `log_level = "DEBUG"` and warns the log holds the pairing GUID.
- python-zeroconf 0.154.0 `_handlers/query_handler.py` `_add_address_answers` answers with every ServiceInfo address on every interface; `ZeroconfDiscovery` puts every local-network interface IP in one ServiceInfo → with two hardware interfaces on different subnets, each answers with the other's address too. VPN and Docker addresses are no longer included (2026-12-29-local-network-scope). Contract GAP.
- Linux firewall facts (verified 2026-12-29): firewalld FedoraWorkstation zone allows UDP 1025-65535 (mDNS passes); FedoraServer and stock public zones do not open that range; UFW `before.rules` accepts 224.0.0.251:5353 by default; firewalld allows outbound connections by default (Cannonball only connects out).

## Dead ends (do not retry)
- python-zeroconf's own responder on macOS: camera ignores records answered by a second responder; must go through mDNSResponder.
- Forcing python-zeroconf on Linux instead of Avahi (PR #3, 2026-12): avahi-daemon.conf(5) already skips point-to-point (VPN) interfaces (`allow-point-to-point=no`) and avahi-core `iface.c`:76 publishes each address only on its own interface; python-zeroconf answers all addresses everywhere (above), so it is worse, not better.

**Touches:** part discovery, part dnssd, part supervisor, interface supervisor→discovery, interface discovery(Mac)→dnssd, rule network-scope, rule mac-mdns-via-mdnsresponder, rule announce-on-wake, `cannonball/discovery.py`, `cannonball/dnssd.py`, `cannonball/__main__.py`, `Discovery.RESPONDER`, `ZeroconfDiscovery`, `AvahiDiscovery`
