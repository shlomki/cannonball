# Cannonball Unraid integration-test template

This template is for testing the `unraid-integration` branch. Its Docker image is **not published**; build it locally on Unraid before adding the template. This keeps the installed code aligned with the branch instead of accidentally pulling the upstream release.

## Build the branch image

From an Unraid terminal:

```sh
git clone --depth 1 --branch unraid-integration --single-branch \
  https://github.com/shlomki/cannonball.git /mnt/user/appdata/cannonball-src
cd /mnt/user/appdata/cannonball-src
docker build -f packaging/docker/Dockerfile -t cannonball:unraid-integration .
```

The build is local to the Unraid Docker host and does not publish an image.

## Add the template

Copy `my-cannonball.xml` to Unraid's user-template directory:

```sh
mkdir -p /boot/config/plugins/dockerMan/templates-user
curl -fsSL \
  https://raw.githubusercontent.com/shlomki/cannonball/unraid-integration/packaging/unraid/my-cannonball.xml \
  -o /boot/config/plugins/dockerMan/templates-user/my-cannonball.xml
```

Then open **Docker → Add Container**, choose `cannonball-integration` from the template list, and review the settings before applying.

- The template defaults to Unraid's common `nobody:users` UID:GID (`99:100`). Ensure both host directories are writable by that identity; if yours differs, change `--user=99:100` in **Extra Parameters** to the matching UID:GID.
- Change the two host paths if your appdata or photo share uses different locations. The container requires write access to both.
- Host networking and `NET_RAW` are needed for camera discovery. Do not enable privileged mode.
- Keep the data directory to preserve the camera pairing, config, and log across container recreation.

To test a newer branch commit, update the checkout and rebuild the same local tag, then recreate the container. The template's local image tag is not available from Docker Hub.
