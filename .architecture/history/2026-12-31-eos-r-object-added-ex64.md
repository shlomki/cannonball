<!-- AI-only. Terse facts. -->
# Shots announced with 0xC1A7 — 2026-12-31 (contract v12)

## Observations
- EOS R (shlomki, PR #6): a photo shot while a session is open comes as 0xC1A7 ObjectAddedEx64 only, never as a 0xC1AB offer; the camera shows "Sending... Please wait" until the host reads and acks it. The PR text says this was confirmed on the EOS R; its own History draft said device validation was still required.
- EOS 90D (owner's log, 2026-12-31): shots taken while sending come as 0xC1A7 notices for every new file, plus one for a new folder (101CANON: format 0x3001, protection 1, kind 0x10, size 256 KiB). The camera then offers them as 0xC1AB in turn, sometimes in the same table. In both sessions with such notices, the camera reset the connection 2–4 s later, mid-read; the next session offered everything again.
- 90D logs 2026-11-20 and 2026-12-31: 3 tables with notices, 27 notices, all mid-session; never a table without an offer while an announced file was still unoffered.
- Layout (90D-verified): u32 handle, storage, format, protection, kind (0x20 file, 0x10 folder), u64 size, u32 parent folder handle, u32, name. Names: libgphoto2 ptp.h `PTP_EC_CANON_EOS_ObjectAddedEx64`, `PTP_OFC_Association`.
- Real-camera check, 90D, 2026-12-31 (owner): five RAW+JPEG shots queued, three more shot while it sent; all saved once, no "announced but did not offer" line, no connection reset, normal end.

## Decisions
- `canon.objects` stays 0xC1AB-only (pairing_request depends on it); `canon.announced` parses 0xC1A7 and drops folders (format or kind). It drops a file over u32 (offers and 0x9174 offsets are u32; a read would truncate it) and blanks a name over `MAX_FILE_NAME`: a notice cannot make Cannonball read a larger file or keep a longer name than an offer can. Past `MAX_UNOFFERED`, notices are dropped with one warning per session.
- The worker keeps announced handles not yet handled this session (at most `MAX_UNOFFERED`) and fetches them, with an offer's per-image ops, only from a table without an offer once the camera has neither offered nor newly announced anything for min(`timing.offer_wait`, `idle_timeout`) (defaults 5 s, 10 s). A new notice counts as activity, like a transfer. The loop reads the clock once per pass and runs this check before the `idle_timeout` break: when both limits pass on the same reading, announced handles are fetched before the session ends. Cannonball sends a camera that offers what it announces (90D) the same ops as a run without notices as long as the offer comes within that time; tests pin an offer at once, two polls later, and two polls after a notice in a session quiet for longer than offer_wait.
- Owner 2026-12-31: `idle_timeout` default stays 10 s; EOS R users raise it (defaults.toml says when).

## Dead ends (do not retry)
- PR #6 as submitted (0xC1A7 parsed by `objects`, fetched at once): on the 90D it reads a shot before the camera offers it, handles the offered copy a second time, and downloads the folder notice as `IMG_<handle>`.
- Fetching announced files from the first table without an offer: a 90D that sends one table without an offer before offering would get a read of a file it had not yet offered.
- Measuring offer_wait from the last transfer instead of the last notice: a shot announced in a session quiet for longer than offer_wait is read before the 90D offers it.
- `idle_timeout` default 300 s: owner rejected.

## Open
- Real-camera check (rule wire-matches-golden), EOS R (shlomki): shoot during a session, expect the "announced but did not offer" log line and the photo saved.
- A camera that offers an announced file only after it has offered and announced nothing for min(`offer_wait`, `idle_timeout`) gets a read of a file it had not yet offered; the 90D logs above show no such case. A camera that announces a file its own send settings exclude would have it fetched.

**Touches:** part canon, part worker, part config, part tests, interface worker→canon, rule wire-matches-golden, `cannonball/canon.py`, `cannonball/worker.py`, `cannonball/config.py`, `cannonball/defaults.toml`, `tests/fakecam.py`, `tests/test_canon.py`, `tests/test_worker.py`, `tests/test_config.py`
