<p align="center"><img src="https://raw.githubusercontent.com/thomergil/cannonball/main/packaging/macos/icon.png" width="96" alt=""></p>

# Cannonball

Saves the photos a Canon EOS camera sends with **Auto send images to computer**.
Replaces Canon Image Transfer Utility 2 on macOS and Linux.

<a href="https://www.buymeacoffee.com/thomer"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy me a coffee" width="170"></a>

## Install

**macOS 13+, Apple Silicon:** download
[Cannonball.dmg](https://github.com/thomergil/cannonball/releases/latest/download/Cannonball.dmg),
drag it to Applications, open it and allow local network access. Or:

```sh
brew tap thomergil/tap
brew trust --cask thomergil/tap/cannonball
brew install --cask thomergil/tap/cannonball
```

**Linux** (Python 3.11+, systemd):

```sh
uv tool install cannonball-eos   # or: pipx install cannonball-eos
cannonball --install-service
```

## Network

The camera finds the computer by Bonjour (mDNS, UDP port 5353), so both must be
on the same local network: mDNS does not cross routers or VLANs, and Wi-Fi
client isolation blocks it. Cannonball then connects to the camera, on TCP port
15740 by default (`port`). Its announcement names port 15741 (`announce_port`),
but nothing listens there, so no firewall needs to open it.

A Linux firewall must let mDNS in. UFW and Fedora Workstation allow it by
default. If firewalld blocks it, as on Fedora Server, allow it in the zone of
the interface on the camera's network (Cannonball's log names the interface):

```sh
firewall-cmd --get-zone-of-interface=<interface>   # "no zone": use firewall-cmd --get-default-zone
sudo firewall-cmd --permanent --zone=<zone> --add-service=mdns
sudo firewall-cmd --reload
```

## Pair the camera

On the camera: **Wireless settings > Wi-Fi function > Auto send images to
computer > Auto send: Enable**, then pick your network and this computer.
Switch the camera off and on. A pairing made with Canon's utility keeps working.

## Configure

Optional, in `~/.config/cannonball/config.toml`; every setting is in
[defaults.toml](https://github.com/thomergil/cannonball/blob/main/cannonball/defaults.toml):

```toml
[download]
destination = "~/Pictures"
```

Logs: `~/Library/Logs/cannonball.log` (macOS), `~/.local/state/cannonball/cannonball.log` (Linux).

To report a problem, add `log_level = "DEBUG"` at the top of `config.toml`
(above any `[section]`), restart Cannonball, repeat what went wrong, and attach
the log. The log names your folders and the devices on your network, and holds
your pairing ID (the GUID). Anyone on your network who knows the GUID can have
your camera send its photos to them, so replace it with `<GUID>` before you
post the log anywhere public.

## Notes

- If a transfer stalls, switch the camera off and on, then wait 30 seconds.
- The camera and the computer must be on the same network; a VPN does not work.
- Cannonball announces your pairing GUID on every network the computer joins,
  so any device there can pose as the camera.

## Development

```sh
python3 -m venv env
env/bin/pip install --require-hashes --only-binary :all: -r requirements.txt -r requirements-dev.txt
env/bin/python -m pytest
```

Releases: [RELEASING.md](https://github.com/thomergil/cannonball/blob/main/RELEASING.md).

## Credits

Protocol from [epsimatic/canon-wifi-downloader](https://github.com/epsimatic/canon-wifi-downloader/blob/85b60cd468af20db3940dec9d1ba7d2a7a229afe/PROTOCOL.md)
and [libgphoto2](https://github.com/gphoto/libgphoto2). Uses
[python-zeroconf](https://github.com/python-zeroconf/python-zeroconf) (LGPL-2.1),
[ifaddr](https://github.com/ifaddr/ifaddr) and [PyObjC](https://github.com/ronaldoussoren/pyobjc).

MIT. Not affiliated with Canon. Canon and EOS are trademarks of Canon Inc.
