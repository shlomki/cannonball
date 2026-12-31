# Releasing Cannonball

A release is a notarized macOS disk image, a signed update feed for installed apps, a
PyPI package, a Homebrew cask update and a Docker image. Run every step on a Mac, from a
clean `main`.

## One-time setup on the release Mac

The login Keychain needs these three credentials:

1. **A Developer ID Application certificate with its private key.**
   `security find-identity -v -p codesigning` must list a `Developer ID Application`
   identity. If it does not, export the certificate and key as a `.p12` from a Mac that
   has them, and double-click it to import it.
2. **The Sparkle update key** under the account `cannonball` (`consts.UPDATE_KEY_ACCOUNT`).
   Installed apps accept an update only if it is signed with this key.
   `scripts/build-macos.sh` unpacks Sparkle's tools into `build/macos/sparkle/bin`; on
   a Mac where it has not run yet, run it once without `RELEASE=1`. Then
   `build/macos/sparkle/bin/generate_keys --account cannonball -p` must print the value
   of `UPDATE_PUBLIC_KEY` in `cannonball/consts.py`. If the key is lost, installed
   copies can never update themselves again, so keep a backup
   (`generate_keys --account cannonball -x <file>`, from the same folder). Restore it
   with `generate_keys --account cannonball -f <file>`.
3. **A notarytool profile named `cannonball`**, made from an App Store Connect team API
   key (Users and Access > Integrations > App Store Connect API):

   ```sh
   xcrun notarytool store-credentials cannonball --key AuthKey_<KEY_ID>.p8 --key-id <KEY_ID> --issuer <ISSUER_ID>
   ```

   `xcrun notarytool history --keychain-profile cannonball` must then succeed. To use
   a profile stored under another name, set `NOTARY_PROFILE` to that name. It must come
   from an API key of the same Apple Developer team as the certificate, such as a
   profile stored for releasing another app of that team.
   Instead of a profile, you can set `NOTARY_KEY_PATH`, `NOTARY_KEY_ID` and
   `NOTARY_ISSUER_ID`.

Also install the Xcode Command Line Tools (`xcode-select --install`), which provide
`xcrun` and `python3`, and `gh`, the GitHub CLI. Log `gh` in with `gh auth login`.
`gh repo view <repo> --json viewerPermission --jq .viewerPermission` must print
`WRITE`, `MAINTAIN` or `ADMIN` for both `thomergil/cannonball` and
`thomergil/homebrew-tap`. The build uses `uv` if it is on `PATH`; otherwise it
installs the version pinned in `requirements/build.txt`.

For the Docker image, install Docker Desktop and log it in to Docker Hub
(`docker login`) with an account that can push `thomergil/cannonball`.

Never commit any of these credentials, or anything that names where they are kept.
`.gitignore` excludes `*.p8`, `*.p12`, `*.pem`, `.env*` and `.release-signing*`; a key
saved under any other name is not excluded.

## Each release

1. Raise `__version__` in `cannonball/__init__.py`. Write the release notes in
   `docs/releases/<version>.md`. They are for users, so say what changed for them, and end with:

   > On an existing installation, choose **Check for updates…** from the menu bar.
   > For a new installation, open **Cannonball-<version>.dmg** and drag the app to
   > Applications.

2. Run the tests (README, Development), commit, and push to `main`. Wait until the tests
   on GitHub pass for that commit: `gh run list --workflow test.yml`.
3. `scripts/release.sh build`. This takes about 10 minutes; most of it is Apple's
   notarization. It writes the following to `dist/`:
   - `Cannonball-<version>.dmg` and `Cannonball.dmg`, the copy the README links to, each
     with a `.sha256` file;
   - `appcast.xml`, the update feed.
4. `scripts/release.sh publish`. This tags the version, publishes the GitHub release with
   those five files, and updates `Casks/cannonball.rb` in `thomergil/homebrew-tap`.
   Publishing the release also starts `.github/workflows/publish.yml`, which uploads the
   package to PyPI as `cannonball-eos`.
5. `scripts/release.sh docker`. This builds the Docker image from the tag for amd64 and
   arm64, pushes it to Docker Hub as `thomergil/cannonball:<version>` and `:latest`, and
   checks that each pushed image runs the new version. It refuses unless HEAD is the
   commit tagged `v<version>`, as it is right after `publish`.
6. Check the result:
   - `gh run list --workflow publish.yml` shows the PyPI upload succeeded.
   - `curl -sL https://github.com/thomergil/cannonball/releases/latest/download/appcast.xml`
     offers the new version.
   - **Check for updates…** in an installed older copy finds it.

Every release must include `appcast.xml`. Installed apps read the feed from the latest
release, so a release without one stops all Mac updates.

If a step fails, the scripts say why. Fix the cause and run the step again. `build`
and `publish` refuse once the tag `v<version>` exists; `docker` runs only when HEAD is the
commit tagged `v<version>`. To finish a partly published release,
run what is left, from the repository root:

```sh
git push origin v<version>
gh release create v<version> --verify-tag --title "Cannonball <version>" --notes-file docs/releases/<version>.md \
  dist/Cannonball-<version>.dmg dist/Cannonball-<version>.dmg.sha256 dist/Cannonball.dmg dist/Cannonball.dmg.sha256 dist/appcast.xml
```

Then, in `Casks/cannonball.rb` in `thomergil/homebrew-tap`, set `version` to
`<version>` and `sha256` to the first field of `dist/Cannonball-<version>.dmg.sha256`.
Then run `scripts/release.sh docker`.
