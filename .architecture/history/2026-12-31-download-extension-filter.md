<!-- AI-only. Terse facts. -->
# Download extension filter — 2026-12-31 (contract v11)

## Decisions
- Owner 2026-12-31, PR #5 (shlomki): `[download] include_extensions`, config only, no menu item (owner's simplicity rule, 2026-11-20-simplicity-scope). Use case: JPG only over the EOS R's slow 2.4 GHz Wi-Fi.
- A skipped file is acked unread (0x91F0 + 0x9177) so the camera's queue moves on. The camera then counts it as sent and never offers it again (auto-send offers only never-sent images); it stays on the card. Owner accepted this tradeoff explicitly.
- Owner: no README section; `defaults.toml`, which the README links, documents the setting.
- `config.Download.wants(name)` owns the filter rule (as `Download.folder` owns the folder rule); the worker only calls it. Entries: any case, leading dot optional.
- Wire: skipped image gets exactly an already-saved image's ops (0x9170, 0x91F0, 0x9177); no BEFORE_FIRST_READ; does not consume `read_ready`. Test `test_a_skipped_image_gets_exactly_what_an_already_saved_one_gets` asserts this exact op list.
- `Session.transfer` order: size ≤ 0 check first (such an image is never acked), then `Download.wants`, then the folder and free-space checks. No RECEIVING/SAVED is sent for a skipped image, and it does not count in FINISHED{count}.
- Real-camera check of the skip branch (rule wire-matches-golden), EOS 90D, 2026-12-31: filter `[".cr3"]`, nine RAW+JPEG shots. The camera offers each JPEG, then its CR3; each JPEG was skipped, each CR3 saved, and the session ended normally. Rerun with the filter off after an off/on: the camera offered only photos taken since, none of the nine JPEGs.
- 90D, same day: a RAW+JPEG pair is offered as two images, JPEG first. A JPEG saved and acked whose CR3 was cut off by a connection reset was offered again in the next session (provisional: the camera marks a pair sent only when both are acked).

## Traps (found in PR as submitted; fixed)
- A misspelled entry (e.g. `.JGP`) matched no image, so every image was silently skipped and acked. Fix: entries must be in `canon.MEDIA_EXTENSIONS`, else ConfigError listing the valid extensions.
- Alternate spellings (`.jpeg`/`.heif`/`.heic`/`.tiff`) missed Canon's `.JPG`/`.HIF`/`.TIF`. Fix: each entry widens to its type's spellings via `canon.SAME_TYPE`. Spellings have one owner, `canon.MEDIA_TYPES`; `SAME_TYPE` and `MEDIA_EXTENSIONS` derive from it. An earlier version listed the spellings in two places; editing only one brings back the silent skip.
- Fallback name `IMG_<handle>` (no media suffix) would have been skipped. Fix: `wants` returns True for a name without a media suffix, because its real type may be wanted and a skipped file is never re-sent.
- PR renamed rule ack-after-durable-save, breaking History citations. Fix: kept the rule's name and amended its text in place. Never rename a cited rule.

## Dead ends (do not retry)
- Filtering in the worker on the raw suffix: puts the rule outside config and has no typo check.

**Touches:** part config, part worker, part canon, interface supervisor→config, interface supervisor→worker, interface worker→canon, rule ack-after-durable-save, rule wire-matches-golden, `cannonball/config.py`, `cannonball/canon.py`, `cannonball/worker.py`, `cannonball/defaults.toml`, `tests/test_config.py`, `tests/test_worker.py`
