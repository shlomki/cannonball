<!-- AI-only. Terse facts. -->
# EOS R live-shot ObjectAddedEx64 — 2026-12-31

## Observation
- EOS R `GetEvent` reports existing card images as `0xC1AB` RequestObjectTransferFTP64 records, but a later live-shot queue appeared as `0xC1A7` ObjectAddedEx64 records containing handles, format, 64-bit size, and filenames.
- The worker polled `GetEvent` successfully but only parsed `0xC1AB`; it ignored the `0xC1A7` notifications, so it never issued ObjectInfo/Read or acknowledged those images. Camera remained on “Sending... Please wait”.

## Change
- `canon.objects` accepts the captured `0xC1A7` layout as well as existing `0xC1AB` records. The worker fetches ObjectInfo before issuing reads.
- Regression tests cover synthetic CR3/JPG records and a fake camera that offers a later shot as `0xC1A7`.
- Keep the idle event session alive for up to 300 seconds by default so delayed EOS R live-shot notifications can be observed.
- Device validation on the EOS R is still required; the fake-camera test validates parsing/transfer flow, not Canon firmware behavior.
