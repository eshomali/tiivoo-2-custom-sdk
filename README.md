# Tiivoo-2 Custom SDK

Build 128 × 128 apps on your computer and display them on a Divoom Tiivoo-2. This independent, community-built project uses temporary frames over Bluetooth LE. The speaker keeps its factory firmware. No jailbreak, developer mode, root access or firmware installation is involved.

![Tiivoo Studio preview with editable Resources, Music, Radio and Settings tiles](docs/studio.png)

- [Windows Studio setup, controls and privacy](docs/STUDIO.md)
- [Optional Pico controller and original-switch feasibility](adapter/README.md)

## Try the SDK

Use Python 3.11 or newer. Run from the repository in PowerShell.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m tiivoo2 --help
.\.venv\Scripts\python.exe -m tiivoo2 preview photo.jpg preview.png
```

Use any photo you own and a new output name. Preview works with Bluetooth off. For live output, close other display writers and disconnect the Divoom phone app. Enable Bluetooth on the PC. Use USB audio or Bluetooth audio on the speaker. Return to a clock face so the stock menus do not cover your image.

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
