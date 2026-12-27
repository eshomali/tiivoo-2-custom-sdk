# Build your own Tiivoo-2 app

You can start without the speaker. The rendering contract is one Pillow image, 128 × 128 pixels. Use the bundled SDK from the root of the Windows release or install the Python package in an isolated environment. No device firmware, signing key or custom gallery slot is required.

## Run a real example

![Focus timer preview](focus.png)

After launching the Windows ZIP once, open PowerShell in the folder containing **Tiivoo Studio.exe**. Close Studio before changing startup flags. Start a one-minute tile producer in the first terminal.

~~~powershell
.\.runtime\env\Scripts\python.exe -m examples.focus --seconds 60 --tile focus.png
~~~

Open another PowerShell in the same folder. Start Studio with the tile selected.

~~~powershell
& '.\Tiivoo Studio.exe' --tile focus.png
~~~

**Custom** takes the Radio position under a separate layout profile. If you previously chose another opening screen in that profile, open Custom from Home. Click **Show on Tiivoo** for live output. Press Esc or click Home to browse other tiles. The timer can keep running. Stopping the producer leaves its last picture. Start Studio without the option to restore Radio. Studio can read [horizontal track commands](PHYSICAL-INPUT.md) in USB audio. The PNG producer receives no automatic input events.

For a source checkout, install the SDK using the steps in the [README](../README.md), run the commands below from the project root, and use [Studio's source instructions](STUDIO.md) for its extra dependencies. Only the last command contacts a speaker. Close Studio first.

~~~powershell
.\.venv\Scripts\python.exe -m examples.focus --preview timer.png
.\.venv\Scripts\python.exe -m examples.focus --seconds 30 --live
~~~

## A custom tile from your own data

Save as **my_tile.py**. This example takes a percentage from the command line. Change the number and rerun to update the same tile. The producer has no Bluetooth connection.

~~~python
import sys
from PIL import Image, ImageDraw
from tiivoo2.apps import publish

percent = max(0, min(100, int(sys.argv[1])))
frame = Image.new("RGB", (128, 128), "#09131b")
draw = ImageDraw.Draw(frame)
draw.text((14, 32), "BUILD", fill="#9fbcca")
draw.text((14, 48), f"{percent}% complete", fill="white")
draw.rounded_rectangle((14, 76, 114, 84), 4, fill="#213543")
if percent:
    draw.rectangle((14, 76, 13 + percent, 84), fill="#65e7bd")
publish("build.png", frame)
~~~

With the SDK interpreter run `python my_tile.py 65`, then launch Studio with `--tile build.png`. The reader accepts a single local 128 × 128 PNG up to 128 KiB. It displays a waiting card for missing or invalid files. Replace the file atomically with `publish` to avoid showing half-written data. For other languages, save a PNG to a temporary file in the same directory, close it and atomically replace the target. No app code is loaded from the image. Use a dedicated path since the producer replaces the destination.

## API reference

| Call | Contract |
| --- | --- |
| `fit(image, colors=16, background="#09131b")` | Return centered RGB with aspect ratio preserved, alpha flattened and a limited palette. Valid color count is 2–256. |
| `encode(image)` | Validate dimensions and return the compressed frame payload. Use its size to compare designs offline. |
| `await discover(timeout=5)` | Scan for exact Tiivoo-2 name matches and return Bleak devices. Addresses are machine-specific. |
| `async with connect(address=None, timeout=5) as display` | Select one matching device, validate its BLE service, subscribe, yield a display session, then close. The timeout controls scanning. |
| `await display.status(volume=True)` | Return a Status with source ID, name, writable flag and raw volume. Volume defaults to omitted. |
| `await display.show(image)` | Read source, send a temporary frame and wait for a status. Receipt contains status, encoded size, chunk count and resend count. |
| `tiivoo2.apps.publish(path, image)` | Write a local tile via atomic replacement. Requires an existing parent directory. |
| `await tiivoo2.apps.run(draw, fps=4, duration=None, address=None)` | Call a synchronous renderer with elapsed seconds and await one frame at a time. Target 0.1–10 fps. Returns an acknowledged frame count. |
| `tiivoo2.controls.DirectControls()` | Optional HID adapter reader. Install the controls extra first. Call start(), drain pending() frequently and call stop() in a finally block. |
| `tiivoo2.controls.UsbTrackControls(trace=None)` | Read the speaker's USB Previous and Next Track events as `left` and `right`. Same lifecycle as DirectControls. See [live input](PHYSICAL-INPUT.md#read-horizontal-input-in-an-sdk-app) for the source and freshness checks your app must apply. |
| `tiivoo2.input_trace.InputTrace(folder)` | Optional local observer for an existing directory. Pass the same instance to `UsbTrackControls(trace)` and `connect(input_trace=trace)`. See [trace contents and limits](PHYSICAL-INPUT.md#trace-both-connections). |
| `tiivoo2.key_board.contact_mask(closed_pairs)` | Convert a complete set of [candidate closures](../adapter/CONTACTS.md#run-the-proposed-map-in-software) into a Studio adapter mask. No input devices or extra packages required. |
| `tiivoo2.speaker_usb.MediaMonitor()` | Optional read-only Windows [USB observation](STUDIO.md#switch-lab). With the controls extra installed, call `start()` once, read `latest`, then `stop()` and `join()`. Ends after 30 seconds. Never sends navigation actions. |

For an app with its own Bluetooth session, keep one connection open and reuse it. The following example reads the current source and displays a supported input. A paused source causes no frame write.

~~~python
import asyncio
from PIL import Image, ImageDraw
from tiivoo2 import SourcePaused, connect


async def main():
    async with connect() as display:
        status = await display.status(volume=True)
        if not status.writable:
            print("Paused for", status.name)
            return
        frame = Image.new("RGB", (128, 128), "#101f26")
        ImageDraw.Draw(frame).text((16, 56), status.name, fill="#65e7bd")
        try:
            receipt = await display.show(frame)
        except SourcePaused as pause:
            print("Source changed to", pause.status.name)
        else:
            print("Acknowledged bytes", receipt.size)


asyncio.run(main())
~~~

`SourcePaused` is a subclass of `DisplayError`. Treat a timeout, Bluetooth disconnect, missing acknowledgement or other transport error as a failed transfer. Close and reconnect after a short delay. Avoid competing display writers. Public Studio and the SDK share a Windows per-user lock. The lock cannot prevent unrelated programs from using Bluetooth.

## Protocol and boundaries

- The working device advertises **Divoom Tiivoo 2-Light**. The service and TX/RX characteristic UUIDs are in [codec.py](../tiivoo2/codec.py). Studio uses the same [display session](../tiivoo2/display.py) as the SDK.
- Source and volume are queried independently. Only Bluetooth audio (0) and USB audio (7) allow temporary images. The transport compresses 128 × 128 RGB with Zstandard, splits the payload into 256-byte chunks, honors the write characteristic limit and handles bounded retry requests. The final status is correlated with an observed transfer. It cannot prove the device is showing the pixels.
- Prefer flat colors and high contrast. A typical short frame transfers more quickly than a noisy photo. The Studio worker keeps the newest picture and refreshes an unchanged view periodically. Neither the SDK nor the speaker guarantees a frame rate.
- The examined unit had one USB configuration, storage, audio interfaces and a Consumer Control HID interface. Horizontal joystick nudges produced Previous and Next Track reports during live Resources updates in USB audio. We found no distinct Up, Down, center click or Back input. The [Pico protocol and inspection worksheet](../adapter/README.md) describe a separate, electrically unverified option. Stock menus, Bluetooth pairing and radio remain factory functions.
- No model-specific operating system, firmware installation, persistent writes, firmware recovery, raw command console or lock bypass is provided. This project is independent of Divoom. Treat compatibility with other regional variants and firmware revisions as unknown.

See the [physical input investigation](PHYSICAL-INPUT.md) for a timed USB report trace that runs beside an existing Bluetooth display writer.

## Native switch input

The [C11 sample](../examples/switches.c) exercises all six proposed closures with the real [launcher](../studio/ui.c), an updated CPU value and a return to Home. It has no USB, Python or speaker dependency. Build it from the repository root in a Visual Studio developer shell. Use a separate output folder to keep the object files out of the checkout root.

~~~powershell
New-Item -ItemType Directory -Force .work\switch-demo | Out-Null
Push-Location .work\switch-demo
cl.exe /nologo /std:c11 /W4 /WX /utf-8 ..\..\studio\ui.c ..\..\examples\switches.c /Fe:switch-demo.exe
.\switch-demo.exe
Pop-Location
~~~

On Linux, use `cc -std=c11 studio/ui.c examples/switches.c -o switch-demo && ./switch-demo`.

For a platform with a verified contact reader, keep a zero-initialized `UiContactFilter` per input. Pass a complete snapshot and a monotonic 32-bit millisecond timestamp to [`ui_sample_contacts`](../studio/ui.h). Use names from the [front-view map](../adapter/CONTACTS.md). These are symbolic bits local to this API. They have no connection to the Studio USB packet layout.

| Sample | Value |
| --- | --- |
| All contacts known open | `0` |
| One closed pair, for example Right | `UI_OUTER_BOTTOM \| UI_OUTER_MIDDLE` |
| Back | `UI_B_LEFT \| UI_B_RIGHT` |
| Missing or ambiguous observation, or multiple pairs | `UI_CONTACTS_UNKNOWN` |

Poll through both the press and release. The example samples every 5 ms. A stable 20 ms release arms one stable 20 ms press. A held startup button or ambiguous input must clear first. Reset the filter when changing sources. The function dispatches accepted actions to `ui_event` internally. Handle `SAVE_CONFIG` or `REDRAW` as appropriate. Keep rendering fresh telemetry when the return value is `UI_NO_EVENT`. Use `CONTROL_ADAPTER` for redirected input. A second click in Music or Radio returns Home and keeps the display stream active.

There is no Tiivoo GPIO assignment, bootloader or vendor event source in this code. The C executable runs on the build host. The desktop switch lab exercises the separate Python and Pico path. Both implement the same proposed contact table.

## Build and release

The Windows UI uses [portable C11](../studio/ui.c) and [a fixed ABI](../studio/ui.h). Keep the ctypes layout and ABI check in [studio_ui.py](../studio/studio_ui.py) synchronized when changing sizes. The renderer returns 16-color indices and never performs device I/O. The public SDK wheel includes only the Python package. Studio, C source, tests, examples and Pico files are in the repository and Windows ZIP.

From a clean tracked checkout on Windows, install the [Studio requirements](STUDIO.md), then run the following. Packaging needs Git, the Visual Studio tools and .NET Framework 4.x compiler. It verifies the Windows x64 uv wheel against a fixed hash and includes its MIT notice. The runtime and Python dependencies are installed on first launch under their respective licenses.

~~~powershell
.\tools\build-ui.ps1
.\tools\build-launcher.ps1
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s studio_tests
.\.venv\Scripts\python.exe -m pip download --only-binary=:all: --no-deps uv==0.14.0 -d .work\downloads
.\.venv\Scripts\python.exe tools\package.py .work\downloads\uv-0.14.0-py3-none-win_amd64.whl
.\.venv\Scripts\python.exe -m pip wheel --no-deps . -w dist
~~~

Use a fresh build directory. Verify the extracted ZIP and the wheel outside the checkout before distributing them. Never package the local runtime, credentials, settings, account history, recordings or verification logs.
