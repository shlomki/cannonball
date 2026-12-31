<!-- AI-only. Terse facts. -->
# Canon auto-send session protocol — 2026-11-19..12-29

Facts verified on a real EOS 90D (firmware 1.1.1). Protocol source: epsimatic/canon-wifi-downloader PROTOCOL.md @85b60cd (https://github.com/epsimatic/canon-wifi-downloader/blob/85b60cd/PROTOCOL.md; clean-room, from captures of ITU2 with an EOS 250D, not Canon documentation; §3.5 pairing, §6.1/6.2 sessions, §7.1 Wi-Fi lifecycle, §7.4 timeouts; silent on 0xC1A7, 0xC1B1 states, session length, ITU2 idle behavior); op and event names from libgphoto2 `ptp.h`; session ID 0x41 from libgphoto2 issue #333.

## Decisions
- Follow ITU2's flow exactly: OpenSession 0x1002[0x41] + ITU2 setup ops (`canon.SETUP`); images come as 0xC1AB records in 0x9116 GetEvent data; read with 0x9174 chunks (1 MiB default `download.chunk_size_mb`); ack 0x91F0 + 0x9177; end with `canon.FINISH`. Reason: only flow that transferred on the 90D.
- All setup ops are sent before any response code is checked, and all FINISH ops are sent regardless of response codes, as ITU2 does; golden files pin both.
- Ack only after the file is fsynced and renamed into place. Interrupted image stays on the camera's list and is re-offered next session. Owner: robustness over optimization; re-sending a whole file is acceptable.
- Every image download restarts at offset 0. Owner: "super robustness, even if that means starting interrupted files from scratch."
- Session runs in a killable child process with a heartbeat; supervisor kills after `stall_timeout` (60 s) without a heartbeat update. Reason: camera hangs leave reads blocked; only a process kill is reliable.
- Camera reachability by ICMP ping, `ping_misses` (3) misses before "gone": 90D Wi-Fi drops single pings.
- Size ≤ 0 from the camera: fail session, never save/ack (would mark an image sent with no data).
- Already-saved identical-size file: ack without download (re-offered after a lost ack).

## Dead ends (do not retry)
- libgphoto2's standard flow (session ID 1, GetObject 0x1009 / object listing): hangs or empty listings on the 90D in auto-send mode.
- Resuming a file in a new session at a non-zero 0x9174 offset: 90D never answers, then cancels the transfer and turns Wi-Fi OFF. Within one session the camera answers only a first read at offset 0, then sequential reads.
- Throwaway TCP connects to port 15740 (reachability checks): disturb the camera (owner-verified; exact effect not recorded). Only the worker's real session connects.
- Reading a send-queue count from a card listing: the "216" seen 2026-11-19 was the total on the card, not the send queue.

## Open
- Camera offers one image at a time, next only after 0x9177; no queue size seen. 0xC1B1 is a send state, not a count (below). Worker logs non-property records at DEBUG to look for a count. Blocks "Transferring X/Y" (Intent).

## Pairing request (0xC1B1) — 2026-12-29
- 0xC1B1 = PTP_EC_CANON_EOS_RequestAutoSendImages (libgphoto2 `ptp.h`:1363); body u32 state. 90D (owner's log, `~/Library/Logs/cannonball.log`, 2026-11-20): in every session; `02000000` (AUTO_SENDING) in the first table together with 0xC1AB; `03000000` (AUTO_SEND_DONE), often twice, in the GetEvent right after the last 0x9177, no image.
- Decision (issue #2, PR #3 revised): first GetEvent table with no image and last 0xC1B1 state ∉ {2, 3} → camera is pairing: log INFO state, `finish(0)`, return OK, no polling. Source: epsimatic PROTOCOL.md §6.1 (ITU2 pairing session = SETUP, then 0x916D, 0x9115[0], 0x9114[0], CloseSession). Pinned by `tests/test_worker.py::test_pairing_request_is_finished_at_once` (rule wire-matches-golden, new-branch clause).
- Dead end: PR #3's test (any 0xC1B1 and no image): 0xC1B1 is in every 90D session, so the state is what tells pairing from sending.
- Pending: EOS R state value unknown; reporter (shlomki) to send a DEBUG log → restrict `pairing_request` to that state. Real-camera check: owner on 90D; EOS R not yet.
- Accepted risk (deliberate): a camera whose first table has no image, a state ∉ {2, 3}, and images only from a later GetEvent ends its session early.

## Camera Wi-Fi lifecycle — 2026-12-31
- Session end turns camera Wi-Fi off until power cycle (PROTOCOL.md §7.1; owner's 90D log 2026-12-29: 0xC1B1 `03000000` → `idle_timeout` 10 s → FINISH → left network ~6 s later). Same after pairing (EOS R, issue #4, closed as Canon behavior). Consequence: a shot taken after a session ends arrives only after off/on. Not fixable by reconnecting: camera is off the network.
- Auto-send offers only never-sent images: Canon design, not a bug.
- 0xC1A7 = ObjectAddedEx64. EOS R announces shots taken mid-session as 0xC1A7 only; PR #6 (shlomki, open) parses it as an offer and sets `idle_timeout` 300 s. 90D (2026-11-20): mid-session table carried 0xC1A7 for queued images; the same handles later came as 0xC1AB records, and the worker downloaded them from those records. So on the 90D 0xC1A7 is a notice; treating it as an offer reads and acks an image before the camera offers it (camera's reaction unknown), and the later 0xC1AB offer takes the already-saved path (ack without download).
- Open: does a longer `idle_timeout` let the 90D send shots taken mid-session? Owner test pending: `[timing] idle_timeout = 300`, off/on, shoot after queue empties. Decides `idle_timeout` default and whether 0xC1A7 parsing is needed.


## First read after power-on — 2026-11-20
- The 90D may send nothing for ~50 s (observed 0.5–49.6 s) on the first `0x9174` after it switches on; later reads, and new images in the same session, start in < 1 s. Giving up (10 s `op_timeout`, or the old 60 s supervisor stall) drops the session and the camera turns Wi-Fi off: owner saw "always fails the first time, works the second". Fix: reads use `timing.read_timeout` (120 s; epsimatic PROTOCOL.md §7.4 says ≥ 120 s); `stall_timeout` 180 s must exceed it.
- The camera may miss pings meanwhile; the supervisor only logs "left the network" and does not stop the session.
- Dead end: polling GetEvent until it answers fast before the first read. Slow GetEvent replies (1.7–3.4 s) did accompany some long first reads, but a fast one (43 ms) still preceded a 49.6 s read; it also breaks the golden byte match with ITU2.

**Touches:** part worker, part canon, part ptpip, interface worker→ptpip, interface worker→canon, interface supervisor→worker, rule ack-after-durable-save, rule restart-image-from-zero, rule worker-isolation, rule no-camera-port-probes, rule wire-matches-golden, `cannonball/worker.py`, `cannonball/canon.py`, `tests/fakecam.py`, `tests/test_worker.py`, `canon.pairing_request`, `Session.finish`, `timing.idle_timeout`, Intent other EOS models, Intent send-queue size
