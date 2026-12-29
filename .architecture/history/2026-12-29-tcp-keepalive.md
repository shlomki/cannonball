<!-- AI-only. Terse facts. -->
# TCP keepalive on PTP/IP connections — 2026-12-29 (contract v6)

Problem: a camera that drops off Wi-Fi sends no TCP reset. Worker blocked up to `read_timeout` (120 s) on the command socket; the event socket waited with no timeout. SO_KEEPALIVE was on from the first commit, but OS defaults (~2 h idle on macOS) never fire within a session.

## Decisions
- `ptpip.Keepalive(idle, interval, misses)`, `deadline = idle + misses*interval`; `Client._open` sets SO_KEEPALIVE, `KEEPALIVE_IDLE_OPTION` (macOS TCP_KEEPALIVE / Linux TCP_KEEPIDLE), TCP_KEEPINTVL, TCP_KEEPCNT, and `UNACKED_TIMEOUT_OPTION` = deadline (Linux TCP_USER_TIMEOUT in ms; macOS TCP_RXT_CONNDROPTIME `0x80` in s, not exported by Python), clamped to `SOCKOPT_MAX` (C int). Any option fails → socket closed, error raised (no silent fallback to OS defaults).
- Reason for the unacked timeout: Linux sends no keepalive probes while sent data is unacknowledged (`tcp_keepalive_timer`), so if a camera vanishes right after a request, the worker waits the full op timeout. macOS keepalive already covers that case; `0x80` also drops the connection if sent data stays unacknowledged past `deadline`.
- Linux limits: idle/interval ≤ 32767 (`KEEPALIVE_MAX`), count ≤ 127 (`KEEPALIVE_MAX_MISSES`); `config.RANGES` uses them.
- Errors: `Client.connect`/`op` wrap `_connect`/`_op` in `_lost_connection(during)`: `TimeoutError` with errno (system ETIMEDOUT) → `ConnectionError(errno, "the camera stopped answering during …")`; socket timeouts and op's own deadline (errno None) stay `TimeoutError`. Other drop errnos (EPIPE, EHOSTUNREACH soft errors) stay plain `OSError` (known limitation, accepted).
- Config: top-level `keepalive_misses = 5` (beside `ping_misses`, same reason: the camera's Wi-Fi drops single packets, and ending a healthy session makes the camera turn Wi-Fi off); `timing.keepalive_idle = 5`, `timing.keepalive_interval = 3`, ints (whole seconds; config rejects fractions instead of rounding). Detects a vanished camera in ~20 s; tolerates ~15–17 s Wi-Fi blackouts.
- Keepalive does not end the 90D's slow first read (see 2026-11-19-canon-session-protocol): the camera answers probes while preparing an image; a live 90D session with idle 5 / interval 2 / misses 3 (the rejected setting below) survived a ~50 s silent first read.
- Worker's "no PTP/IP session within Ns" INFO line includes the last connect error (`Session.connect_error` holds the exception), so a refused socket option is visible.

## Dead ends (do not retry)
- misses 3, interval 2: too aggressive for single-packet Wi-Fi drops.
- misses 9 (~32 s), suggested in review: refused by owner (2026-12-29), who wants fast recovery ("It should recover much more quickly").
- Testing a vanished peer on loopback: the kernel answers probes. Check is a getsockopt readback on both sockets (`tests/test_ptpip.py`).

**Touches:** part ptpip, part worker, part config, interface worker→ptpip, interface supervisor→config, `cannonball/ptpip.py`, `cannonball/worker.py`, `cannonball/config.py`, `cannonball/defaults.toml`, `tests/test_ptpip.py`
