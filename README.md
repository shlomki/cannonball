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

## Pair the camera

On the camera: **Wireless settings > Wi-Fi function > Auto send images to
computer > Auto send: Enable**, then pick your network and this computer.
Switch the camera off and on. A pairing made with Canon's utility keeps working.

## Configure

Optional, in `~/.config/cannonball/config.toml`; every setting is in
[defaults.toml](https://github.com/thomergil/cannonball/blob/main/cannonball/defaults.toml):

```toml
hosts = ["192.168.1.50"]  # the camera's address, if fixed

[download]
destination = "~/Pictures"
```

Logs: `~/Library/Logs/cannonball.log` (macOS), `~/.local/state/cannonball/cannonball.log` (Linux).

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
