# Cannonball in Docker

For a Linux server or NAS on the same Wi-Fi or Ethernet network as the camera.
It needs Docker with Compose on Linux. Docker Desktop on macOS or Windows does
not work: its containers are not on your local network, so the camera never
hears Cannonball.

## Set up

1. Get the latest release:

   ```sh
   git clone https://github.com/thomergil/cannonball.git
   cd cannonball
   git checkout "$(git describe --tags --abbrev=0)"
   cd packaging/docker
   ```

2. Make a user for Cannonball whose only group is its own, and two folders it owns:

   ```sh
   sudo useradd --system --no-create-home --shell /usr/sbin/nologin cannonball
   sudo mkdir -p /srv/cannonball /srv/photos
   sudo chown cannonball:cannonball /srv/cannonball /srv/photos
   sudo chmod 700 /srv/cannonball
   id cannonball   # prints the uid and gid for the next step
   ```

   On a NAS without `useradd`, use an existing user that is not an
   administrator. Do not run Cannonball as root, which it refuses, or as your
   own login account: with the host's network, the container can reach your
   desktop session's sockets, which trust that account.

3. Create a file named `.env` in `packaging/docker`:

   ```sh
   CANNONBALL_DATA=/srv/cannonball   # Cannonball's settings, pairing and log
   CANNONBALL_PHOTOS=/srv/photos     # where the photos go
   CANNONBALL_UID=999                # from id cannonball
   CANNONBALL_GID=999
   ```

4. Start it: `docker compose up -d --build`. It starts again after a reboot.
   Cannonball answers the camera itself, on the local network only. If the host
   runs avahi-daemon, leave it running: Canon cameras ignore its answers, and
   Cannonball works alongside it.

5. Pair the camera as in the
   [README](https://github.com/thomergil/cannonball#pair-the-camera). The camera
   lists Cannonball under the host's name.

## Files

Inside the container, Cannonball's home folder is `/data`, which is `CANNONBALL_DATA`:

- `/data/Pictures` (`CANNONBALL_PHOTOS`): the photos, in a folder per capture date.
- `/data/.local/state/cannonball`: the pairing GUID, the cameras seen so far and
  the log (`cannonball.log`).
- `/data/.config/cannonball/config.toml`: optional settings, as described in the
  [README](https://github.com/thomergil/cannonball#configure). Run
  `docker compose restart` after a change.

Keep `CANNONBALL_DATA` when you update or recreate the container. With a new
or empty `CANNONBALL_DATA` folder, Cannonball makes a new pairing GUID, and the
camera has to be paired again. Only the Cannonball user should be able to write
to that folder, since it holds the pairing GUID.

## Update

```sh
cd cannonball
git fetch --tags
git checkout "$(git describe --tags --abbrev=0 origin/main)"
cd packaging/docker
docker compose up -d --build
```

The base image and Python change only with a Cannonball release. The Debian
packages on top come from the day the image was first built; to get their
security updates, run `docker compose build --no-cache` and then
`docker compose up -d`.

## Logs

`docker compose logs` shows the log, and `cannonball.log` keeps it. To report
a problem, add `log_level = "DEBUG"` to `config.toml`, above any `[section]` line, and run
`docker compose restart`. Then switch the camera off and on. Before you attach
`cannonball.log`, replace the pairing GUID with `<GUID>`, and remove anything
else you would rather not share, such as host names and addresses.

## Security

- With `network_mode: host`, the container shares the host's network: it can
  reach services that listen only on the host's 127.0.0.1, and the host's
  abstract sockets, such as a desktop session's. Keep Docker up to
  date: a flaw in Docker's isolation could let code in the container reach the
  rest of the host.
- Anyone on the network can see the pairing GUID, pose as the camera and put
  files in the photos folder. Keep photo indexers and thumbnailers on the host
  up to date.

## Setups that are not expected to work

- A network mode other than `network_mode: host`. The camera finds Cannonball
  through multicast on the local network, which Docker's bridge networks do not
  pass on.
- Docker Desktop on macOS or Windows, and rootless Docker: in both, the host
  network is a separate one, not the network the camera is on.
- A host with only a self-assigned address (169.254.x.x), which it gets when
  the network gives it none. Cannonball does not work there outside Docker
  either.
