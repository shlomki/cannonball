#!/bin/sh
# Release the version in cannonball/__init__.py. docs/RELEASING.md has the steps around it.
#
#   scripts/release.sh build     check main, build the notarized image and the update
#                                feed (RELEASE=1 scripts/build-macos.sh), add the
#                                unversioned copy the README links to
#   scripts/release.sh publish   tag, publish the GitHub release (which uploads the
#                                package to PyPI), update the Homebrew cask
#   scripts/release.sh docker    after publish: build the Docker image from the tag for
#                                amd64 and arm64, and push it to Docker Hub as <version>
#                                and latest
#
# build and publish refuse to run unless HEAD is a clean main, equal to origin/main,
# whose tests passed on GitHub, and docs/releases/<version>.md holds the release notes.
# docker refuses to run unless HEAD is the release's tag.
# build-macos.sh's NOTARY_* and SIGNING_IDENTITY settings pass through.
set -eu
cd "$(dirname "$0")/.." >/dev/null

TAP=thomergil/homebrew-tap
CASK=Casks/cannonball.rb

fail() { echo "$*" >&2; exit 1; }

[ "$(uname -s)" = Darwin ] || fail "Release on a Mac: the image is built and notarized there."
read_consts() { python3 -c "import sys; sys.path.insert(0, '.'); from cannonball import __version__, consts; print($1)"; }
VERSION=$(read_consts __version__)
APP_NAME=$(read_consts consts.APP_NAME)
REPO=$(read_consts 'consts.HOMEPAGE.removeprefix("https://github.com/")')
TAG=v$VERSION
NOTES=docs/releases/$VERSION.md
DMG=dist/$APP_NAME-$VERSION.dmg
LATEST=dist/$APP_NAME.dmg
COMPOSE=packaging/docker/compose.yaml
IMAGE=$(sed -n 's/^ *image: *\([^: ]*\):latest$/\1/p' "$COMPOSE")  # what users pull
PLATFORMS=linux/amd64,linux/arm64

check_source() {
  [ "$(git rev-parse --abbrev-ref HEAD)" = main ] || fail "Check out main."
  [ -z "$(git status --porcelain)" ] || fail "Commit or stash every change first."
  git fetch -q origin main --tags
  [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || fail "HEAD is not origin/main: push or pull first."
  ! git rev-parse -q --verify "refs/tags/$TAG" >/dev/null || fail "$TAG exists already: raise __version__ in cannonball/__init__.py."
  [ -s "$NOTES" ] || fail "Write the release notes in $NOTES."
  TESTS=$(gh run list --repo "$REPO" --workflow test.yml --commit "$(git rev-parse HEAD)" \
    --json conclusion --jq '.[0].conclusion // ""')
  [ "$TESTS" = success ] || fail "The tests on GitHub have not passed for this commit (${TESTS:-not run yet})."
}

build() {
  check_source
  RELEASE=1 scripts/build-macos.sh
  cp "$DMG" "$LATEST"
  (cd dist && shasum -a 256 "$(basename "$LATEST")" > "$(basename "$LATEST").sha256")
  grep -q "$VERSION" dist/appcast.xml || fail "dist/appcast.xml does not offer $VERSION."
  echo "Built $DMG, $LATEST and dist/appcast.xml. Next: scripts/release.sh publish"
}

publish() {
  check_source
  for f in "$DMG" "$DMG.sha256" "$LATEST" "$LATEST.sha256" dist/appcast.xml; do
    [ -s "$f" ] || fail "$f is missing: run scripts/release.sh build."
  done
  (cd dist && shasum -a 256 -c "$(basename "$DMG").sha256" "$(basename "$LATEST").sha256" >/dev/null) \
    || fail "The images in dist/ do not match their .sha256 files: build again."
  xcrun stapler validate "$DMG" >/dev/null || fail "$DMG is not notarized: build again."
  grep -q "$VERSION" dist/appcast.xml || fail "dist/appcast.xml does not offer $VERSION: build again."

  git tag -a "$TAG" -m "$APP_NAME $VERSION"
  git push -q origin "$TAG"
  # Publishing runs .github/workflows/publish.yml, which uploads the package to PyPI.
  gh release create "$TAG" --repo "$REPO" --verify-tag --title "$APP_NAME $VERSION" --notes-file "$NOTES" \
    "$DMG" "$DMG.sha256" "$LATEST" "$LATEST.sha256" dist/appcast.xml

  SHA=$(cut -d' ' -f1 "$DMG.sha256")
  CURRENT=$(gh api "repos/$TAP/contents/$CASK")
  BLOB=$(printf '%s' "$CURRENT" | python3 -c 'import json, sys; print(json.load(sys.stdin)["sha"])')
  printf '%s' "$CURRENT" | python3 -c '
import base64, json, re, sys
cask = base64.b64decode(json.load(sys.stdin)["content"]).decode()
cask, n = re.subn(r"version \"[^\"]+\"", "version \"" + sys.argv[1] + "\"", cask, count=1)
cask, m = re.subn(r"sha256 \"[0-9a-f]+\"", "sha256 \"" + sys.argv[2] + "\"", cask, count=1)
if n != 1 or m != 1:
    sys.exit("The cask has no version or sha256 line to update.")
sys.stdout.write(base64.b64encode(cask.encode()).decode())
' "$VERSION" "$SHA" > dist/cask.b64
  gh api -X PUT "repos/$TAP/contents/$CASK" -f message="Update $APP_NAME to $VERSION" \
    -f sha="$BLOB" -F content=@dist/cask.b64 >/dev/null
  rm -f dist/cask.b64
  echo "Published $TAG. Check that the PyPI upload finished: gh run list --repo $REPO --workflow publish.yml"
}

docker_image() {
  [ -n "$IMAGE" ] || fail "$COMPOSE names no image ending in :latest."
  command -v docker >/dev/null || fail "Install Docker Desktop: it builds the image."
  docker buildx version >/dev/null 2>&1 || fail "docker buildx is missing: update Docker Desktop."
  docker info >/dev/null 2>&1 || fail "Start Docker Desktop."
  [ -z "$(git status --porcelain)" ] || fail "Commit or stash every change first."
  git fetch -q origin --tags
  [ "$(git rev-parse HEAD)" = "$(git rev-parse -q --verify "$TAG^{commit}")" ] \
    || fail "HEAD is not $TAG: run scripts/release.sh publish first, or check out $TAG."
  # --no-cache: each release installs Debian's packages as they are that day.
  docker buildx build --no-cache --platform "$PLATFORMS" -f packaging/docker/Dockerfile \
    -t "$IMAGE:$VERSION" -t "$IMAGE:latest" --push .
  for platform in $(echo "$PLATFORMS" | tr , ' '); do
    GOT=$(docker run --rm --pull always --platform "$platform" --entrypoint python "$IMAGE:$VERSION" \
      -c 'import cannonball; print(cannonball.__version__)')
    [ "$GOT" = "$VERSION" ] || fail "$IMAGE:$VERSION for $platform runs Cannonball ${GOT:-(nothing)}, not $VERSION."
  done
  echo "Pushed $IMAGE:$VERSION and $IMAGE:latest for $PLATFORMS."
}

case "${1:-}" in
  build) build ;;
  publish) publish ;;
  docker) docker_image ;;
  *) fail "Usage: scripts/release.sh build|publish|docker" ;;
esac
