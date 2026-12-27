# Tiivoo-2 Custom SDK

[**Download Tiivoo Studio for Windows x64**](https://github.com/eshomali/tiivoo-2-custom-sdk/releases/latest/download/Tiivoo-Studio-Windows-x64.zip) · [All release files and checksums](https://github.com/eshomali/tiivoo-2-custom-sdk/releases/latest) · [Automated checks](https://github.com/eshomali/tiivoo-2-custom-sdk/actions)

Build 128 × 128 apps on your computer and display them on a Divoom Tiivoo-2. This independent, community-built project uses temporary frames over Bluetooth LE. The speaker keeps its factory firmware. No jailbreak, developer mode, root access or firmware installation is involved.

![Tiivoo Studio preview with editable Resources, Music, Radio and Settings tiles](docs/studio.png)

## Start here

| Goal | First step |
| --- | --- |
| Use Studio on Windows | Extract the full Windows ZIP into a writable folder, launch **Tiivoo Studio.exe**, and wait for the one-time dependency download. Click **Show on Tiivoo** when ready. [Studio guide](docs/STUDIO.md) |
| Create a tile | Try the [focus timer](examples/focus.py) or feed Studio a live PNG from any language. [Developer guide and API](docs/DEVELOPERS.md) |
| Build a standalone desktop app | Install the SDK below and try a local preview first. The Python wheel is also available on [GitHub Releases](https://github.com/eshomali/tiivoo-2-custom-sdk/releases/latest). |
| Change Resources views with the original joystick | Connect a USB data cable, select USB audio and start Studio with [`--usb-tracks --connect`](docs/STUDIO.md#usb-joystick). Left and Right can also change the track in Windows. |
| Check real buttons with the speaker closed | Run the [USB media recorder or integrated Bluetooth trace](docs/PHYSICAL-INPUT.md) during a live stream. |
| Try the six proposed switch pairs | Start [Switch lab](docs/STUDIO.md#switch-lab) with `--switch-lab`. Simulate the joystick and Back in Studio or check USB media reports separately. The speaker can stay closed. |
| Investigate physical navigation | See the [teardown](adapter/WIRING.md), [illustrated switch map](adapter/CONTACTS.md), [adapter limits](adapter/README.md) and [technician worksheet](adapter/Tiivoo-2-switch-check.pdf). The controls share a board. The pinout remains unverified. |

**What works without extra hardware** — desktop navigation, temporary custom display frames, the PC monitor, an optional Codex and Claude dashboard, volume-based navigation and a live custom tile. The public build starts offline with agent monitoring disabled. It never needs the factory Scoreboard.

**Physical controls** — Left and Right worked on a sealed retail Tiivoo-2 during live Resources updates. We have no reliable signal for Up, Down, joystick click or the separate Back button. The optional Pico design remains unverified and requires electrically separable switches. Never copy Pico files to the speaker. Routing switches away from the speaker can prevent native pairing or FM control.

## Try the SDK

Use Python 3.11 or newer. Run from the repository in PowerShell.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m tiivoo2 --help
.\.venv\Scripts\python.exe -m tiivoo2 preview docs\focus.png preview.png
```

![Timer demo](docs/focus.png)

You can substitute any photo you own and a new output name. Preview works with Bluetooth off. For live output, close other display writers and disconnect the Divoom phone app. Enable Bluetooth on the PC. Use USB audio or Bluetooth audio on the speaker. Return to a clock face so the stock menus do not cover your image.

```powershell
.\.venv\Scripts\python.exe -m tiivoo2 scan
.\.venv\Scripts\python.exe -m tiivoo2 status
.\.venv\Scripts\python.exe -m tiivoo2 show preview.png
```

Use `--address` on status or show to select one device when several match. The image may remain visible after disconnecting. Back or a stock screen can clear it. The SDK never writes a gallery slot. A transport reply cannot guarantee what is visible behind a stock overlay.

## Developer example

```python
import asyncio
from PIL import Image, ImageDraw
from tiivoo2 import connect


async def main():
    frame = Image.new("RGB", (128, 128), "#09131b")
    ImageDraw.Draw(frame).text((16, 54), "Hello, Tiivoo!", fill="#65e7bd")
    async with connect() as screen:
        print(await screen.show(frame))


asyncio.run(main())
```

The target is the Tiivoo-2 advertising as `Divoom Tiivoo 2-Light`. Other Divoom models have different protocols. Only source and volume reads and temporary display transfers are implemented. FM, line in, card and unknown inputs pause display transfers. Windows is the primary development platform.

Run offline tests with `python -m unittest discover -s tests`. No device is required.

## License

[MIT](LICENSE) for this project's original code. Divoom does not sponsor or maintain this software.
