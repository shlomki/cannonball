<!-- AI-only. Terse facts. -->
# Pairing GUID: source, persistence, private values — 2026-12-29

## Bug (2026-12-29)
- `config.load` chose config `guid` > ITU2 plist GUID > `state_dir/guid` on every start; never stored ITU2's GUID. ITU2 preferences plist disappeared → Cannonball silently switched to its own generated, never-paired GUID → camera ignored the announcement, refused PTP/IP ("connection refused" on 15740).
- Wrong belief: "the ITU2 plist is a stable source". It is another app's file; it can vanish.
- Fix: whichever non-config GUID is announced is stored in `state_dir/guid`; pairing survives removing ITU2.
- Diagnosis hint: other users' "connection refused" reports may have the same cause; compare the GUID in their log with the GUID their camera was paired with.

## Current design
- `config.load` only reads. Precedence unchanged: config `guid` > ITU2's 16-byte `ITU-initiatorGUID` > `state_dir/guid` > new uuid4.
- `config.store_guid(cfg) -> replaced: UUID | None` writes the chosen GUID to `state_dir/guid`; skips config GUIDs (`Config.guid_configured`) and unchanged values. Write via `disk.replace_text`.
- `__main__.keep_guid` runs in `supervisor()` after logging is set up: warns "pairing GUID changed from X to Canon Image Transfer Utility 2's; ... must be paired again"; OSError → `ConfigError` `<state_dir>/guid: cannot read or keep the pairing GUID: <reason>`.
- Stored GUID unreadable → ConfigError, never replaced. Damaged (empty/non-UUID) → replaced.
- `_itu2_guid`: any error or non-16-byte value = no GUID (another app's file; plistlib raises many error types).

## Decisions
- Stored-GUID-first rejected: current users with ITU2 already announce ITU2's GUID and would be switched to the GUID in `state_dir/guid`, which their camera never paired with. ITU2 keeps precedence; a replaced stored GUID is logged.
- Writing the GUID inside `config.load` rejected: a later startup failure (log_level typo, unusable log_file) would store the new GUID before the warning could be logged, losing the old one for good.
- No locking (one Cannonball per state_dir). No 0600 perms (GUID is broadcast over Bonjour anyway). state_dir must be writable.
- New part `disk` (`cannonball/disk.py`): `flush_to_disk` moved from worker so config and worker use the same durable-write code.

## Private values (owner, 2026-12-29, binding)
- Never commit private values anywhere: code, tests, golden recordings, docs, memory, commit messages, PR text. Covers pairing GUIDs, IP/MAC addresses, hostnames, Wi-Fi names, camera names/serials, user names, home paths, photo file names, logs. Tests use synthetic values; `AGENTS.md` has the full list and placeholder values.
- Test GUID in `tests/conftest.py` and golden recordings: `00000000-0000-4000-8000-00000000c0de` (opaque bytes in Init_Command; recordings byte-substituted, wire behavior unchanged). Earlier test literals that matched the owner's real values were replaced.

**Touches:** part config, part disk, part supervisor, interface supervisor→config, rule ack-after-durable-save, rule no-private-values, `cannonball/config.py`, `cannonball/disk.py`, `cannonball/__main__.py`, `tests/conftest.py`, `tests/golden/`, `AGENTS.md`
