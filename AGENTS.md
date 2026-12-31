# Instructions for coding agents

## Never commit private values

Nothing taken from the owner's or a user's machine goes into the repository:
not in code, tests, golden recordings, docs, architecture memory, commit
messages, pull request text or issue comments. That covers:

- pairing GUIDs (config `guid`, `state_dir/guid`, Canon ITU2's `ITU-initiatorGUID`);
- IP and MAC addresses, hostnames, Wi-Fi network names;
- camera names and serial numbers (a name such as `EOS90D_xxxxxx` ends in part of the camera's MAC address);
- user names, home directory paths, file names of someone's photos;
- logs or log excerpts.

Use values that are obviously made up instead: `uuid.UUID(int=1)` or a GUID
such as `00000000-0000-4000-8000-00000000c0de`, the documentation address
ranges `192.0.2.0/24`, `198.51.100.0/24` and `203.0.113.0/24` (or a private
placeholder such as `192.168.0.50`), and names such as `desk` or
`EOS90D_000001`.

Before every commit, search the staged diff (`git diff --cached`) for each
value you saw in a log, a config file or a command's output during the session,
and remove any that appear.

## Releasing

Follow `docs/RELEASING.md`. The signing and notarization credentials live in the
release Mac's login Keychain, so a release runs on that Mac. Check what it
has with the commands in docs/RELEASING.md, One-time setup. If a check fails,
tell the owner which item is missing and how to add it. Never
ask for a key's contents, and never write a key, profile name or path from
that Mac into the repository.
