# Cannonball in Docker

For a Linux server or NAS, such as a Synology, on the same network as the
camera. The steps below download the image,
[`thomergil/cannonball`](https://hub.docker.com/r/thomergil/cannonball), from
Docker Hub. Docker on a Mac does not work; install the
[app](https://github.com/thomergil/cannonball#install) instead.

## Set up on Linux

1. Make a user for Cannonball, and two folders it owns:

   ```sh
   sudo useradd --system --no-create-home --shell /usr/sbin/nologin cannonball
   sudo mkdir -p /srv/cannonball /srv/photos
   sudo chown cannonball:cannonball /srv/cannonball /srv/photos
   sudo chmod 700 /srv/cannonball
   id cannonball   # prints its uid and gid
   ```

2. Download [compose.yaml](compose.yaml) into a folder of its own:

   ```sh
   mkdir cannonball && cd cannonball
   curl -fsSLO https://raw.githubusercontent.com/thomergil/cannonball/main/packaging/docker/compose.yaml
   ```

3. In `compose.yaml`, set `user:` to the uid and gid from step 1, such as
   `"999:999"`. If you made folders other than `/srv/cannonball` and
   `/srv/photos`, change the other two lines marked "change this" to them.

4. Start it: `docker compose up -d`. It starts again after a reboot.

5. Pair the camera as in the
   [README](https://github.com/thomergil/cannonball#pair-the-camera). The camera
   lists Cannonball under the server's name.

To update: `docker compose pull && docker compose up -d`.

## Set up on a Synology

This needs DSM 7.2 or later with Container Manager, from Package Center.

1. In **Control Panel > User & Group**, create a user named `cannonball`, in
   the `users` group only. Leave its shared-folder permissions unticked and
   allow it no applications; steps 2 and 3 give it its two folders.

2. In **Control Panel > Shared Folder**, create a shared folder named
   `cannonball`. Under its **Permissions**, give `cannonball` Read/Write.

3. In **File Station**, create the folder for the photos, such as
   `photo/Cannonball`. Under its **Properties > Permission**, choose **Create**
   and allow `cannonball` Read & Write, for this folder, its subfolders and
   files.

4. Find the uid of `cannonball`: turn on SSH in **Control Panel > Terminal &
   SNMP**, log in with an administrator account and run `id cannonball`. Its
   gid is `100`.

5. In **Container Manager > Project**, choose **Create**. Name it `cannonball`,
   set its path to a new, empty folder such as `docker/cannonball`, choose
   **Create docker-compose.yml** and paste [compose.yaml](compose.yaml). Then
   change the three lines marked "change this":
   - `user:` to the uid from step 4 and `100`, such as `"1035:100"`;
   - the first folder to `/volume1/cannonball`;
   - the second folder to the photos folder, such as `/volume1/photo/Cannonball`.

   Choose **Next**, then **Done**. Container Manager downloads Cannonball and
   starts it. It starts again after a reboot.

6. Pair the camera as in the
   [README](https://github.com/thomergil/cannonball#pair-the-camera). The camera
   lists Cannonball under the Synology's name.

To update, log in over SSH, go to the project's folder from step 5, such as
`cd /volume1/docker/cannonball`, and run
`sudo docker compose pull && sudo docker compose up -d`.

## Settings and logs

The first folder in `compose.yaml` holds Cannonball's settings, its pairing
with the camera and its log:

- `.config/cannonball/config.toml`: optional settings, as in the
  [README](https://github.com/thomergil/cannonball#configure-optional), except
  `destination`: leave it out, since `compose.yaml` sets where the photos go.
  After a change, run `docker compose restart` in the folder with
  `compose.yaml` (on a Synology, over SSH with `sudo`).
- `.local/state/cannonball/cannonball.log`: the log.

Keep that folder when you update or recreate Cannonball. With a new or empty
folder, the camera has to be paired again.

To report a problem, follow the
[README](https://github.com/thomergil/cannonball#notes), and attach
`cannonball.log`.
