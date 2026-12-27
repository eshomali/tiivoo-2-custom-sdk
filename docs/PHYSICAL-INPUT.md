# Reading physical Tiivoo-2 controls during live display updates

On a sealed retail speaker, **Left and Right** changed live Resources views in USB audio mode. No modified firmware, Pico, Scoreboard, key injection or simulated contacts are involved. To use this feature, follow the [Studio USB joystick instructions](STUDIO.md#usb-joystick). Windows may also change tracks. The dedicated Back button remains unresolved.

| Control | Observation on this unit | Studio action in USB joystick mode |
| --- | --- | --- |
| Left | USB `20 00` then release | Previous view in Resources |
| Right | USB `10 00` then release | Next view in Resources |
| Up or Down | Both went through the clock and loading screen before Resources returned | None. Timing cannot identify a direction. |
| Joystick click | No distinct report identified in the control tests | None |
| Separate Back | Two single presses with no visible change or distinct USB or BLE event | None |

USB reports identify a media command. A different switch can generate the same command. Run the check below for each firmware and audio mode.

## Repeat a USB check

From the current source checkout on Windows, keep one instance of Studio streaming Resources. Use the USB data cable and confirm that Studio reports **USB audio** and **Live on speaker**. The display still travels over Bluetooth LE. The recorder does not open Bluetooth.

```powershell
.\.venv\Scripts\python.exe -m pip install ".[controls]"
.\.venv\Scripts\python.exe -m tiivoo2.speaker_usb --seconds 90
```

If the Studio dependencies are already installed, only the second command is needed. It prints relative time, two bytes and their media meaning. It writes no files and closes automatically after the requested duration (1 to 900 seconds). Ctrl+C stops early. Windows still handles the media events. Pause playback first and use a queue where a track change is acceptable.

1. Record what the speaker actually shows. An accepted display transfer alone does not establish which factory screen is handling the controls.
2. With the knob untouched, nudge Right twice and Left once with a two-second gap. Compare the number of reports with the number of nudges. A release is a separate report.
3. Try Up and Down separately. Check the center click and Back individually. Stop if a stock menu covers the display. Record which action changed the screen.
4. If safe, test the knob separately to distinguish a quiet device from an inactive listener. The [Tiivoo-2 manual](https://cdn.shopify.com/s/files/1/0082/4105/3814/files/Tiivoo-2-English-User-Manual.pdf?v=1784095933) describes track changes from horizontal nudges in some modes and from multiple knob clicks. Both can have media side effects. A double press of Back can change the audio source.

The tested USB configuration had one Consumer Control collection at interface 4, page `0C`, usage `01`, VID/PID `4C4A:4E55`. Other JieLi products may use the same identifiers. Only one match is accepted. The volume and playback reports are ordinary media commands, with no field identifying the physical switch.

| Bytes | Windows interpretation |
| --- | --- |
| `20 00` | Previous track |
| `10 00` | Next track |
| `08 00` | Play/pause |
| `00 00` | Released |

## Trace both connections

Launch just one copy of Studio. The Windows ZIP includes the dependencies.

```powershell
& '.\Tiivoo Studio.exe' --usb-tracks --trace-input --connect
Get-ChildItem "$env:LOCALAPPDATA\TiivooStudio\.work\input-*.log" |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1 |
    Get-Content -Wait
```

Use a second PowerShell window for the log if necessary. Confirm that primary and auxiliary notifications are active. Separate single Back presses by at least three seconds. Mark the start and end with known horizontal nudges. Ctrl+C ends the log viewer. Logging ends after 15 minutes or 4,096 records, whichever comes first. Navigation and the stream continue. Delete the log file when finished.

The observer uses the display writer's own connection. It records local timestamps, two-byte USB reports, accepted actions, source IDs, view and frame counts, message types, lengths and per-run variant numbers. No images, Bluetooth addresses or raw Bluetooth payloads are written. An optional read checks the connection parameter length. A failed auxiliary subscription leaves the primary display subscription in place. If only the primary channel is active, the trace cannot rule out events on the auxiliary channel.

## Read horizontal input in an SDK app

Install `.[controls]`. Use a single Bluetooth writer. Inside your existing async render loop, drain the reader even when another source is selected so old moves are discarded. This example expects an open `display` from `connect()` and a `render(view)` function returning a 128 × 128 Pillow image. It uses the last acknowledged source and exits on transfer errors.

```python
import asyncio
from time import monotonic
from tiivoo2.controls import UsbTrackControls


async def run_views(display, render):
    reader = UsbTrackControls()
    reader.start()
    view = 0
    try:
        while True:
            receipt = await display.show(render(view))
            ack = monotonic()
            await asyncio.sleep(0.05)
            for action in reader.pending():
                if receipt.status.source == 7 and monotonic() - ack < 4:
                    view = (view + (1 if action == "right" else -1)) % 3
    finally:
        reader.stop()
```

The reader accepts one matching collection, waits for release between presses, and ignores mixed reports, other media commands and input from a previous connection. Pending events expire at 400 ms. Drain frequently if frame transfers are slow. Studio also checks the current USB audio source and the age of the last acknowledged frame. It never infers Back or a direction from a missed acknowledgement.

## Evidence from a live unit

1. A mixed test showed Previous and Next Track during live updates. With the knob untouched, the requested Right, Right, Left sequence then yielded `10 00`, `10 00`, `20 00` with releases 14–17 ms later. Another Previous report arrived about six seconds later with no confirmed cause.
2. A person at the speaker verified that Right and Left changed Resources between **PC + agents** and **PC only**, including after a Back press.
3. With both Bluetooth LE channels subscribed inside Studio, the opening Right and closing Left were applied 55 and 51 ms after their respective USB reports. Those timings measure host processing only. The acknowledgement counter advanced from 132 to 240. Two separate Back presses between these markers produced no distinct report. No new message variant identified the later vertical movements. Two display waits timed out later and the stream recovered. The listener does not use these delays as input.

## Bluetooth findings

- **Bluetooth LE** carried the active display. The connected service list exposed Generic Access and the vendor service `49535343-fe7d-4ae5-8fa9-9fafd205e455`. There was no standard HID service in that list. A second process requesting shared read-only access received `SHARING_VIOLATION`. Studio's own trace saw source 7, transfer readiness, frame acknowledgements and a repeated 11-byte `04 F7` variant on `1E4D`. No traffic arrived on `ACA3` in the marked interval. The `6DAA` read returned zero bytes.
- **Characteristic roles** in [Microchip's ISSC application note, page 82](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/IS1678S_ApplicationNote.pdf#page=82) provide a comparison for these UUIDs. The note associates `1E4D` with transmitted data, `8841` with received data and `6DAA` with connection parameters. It cannot establish Divoom's implementation or chip model.
- **Bluetooth Classic** returned seven SDP service records for the Tiivoo audio endpoint. They included A2DP, AVRCP controller and target, hands-free, message access and two services named `JL_SPP`. The standard Serial Port service advertised RFCOMM channel 1. The vendor service `fe010000-1234-5678-abcd-00805f9b34fb` advertised channel 10. No Classic HID service was listed. Channel assignments are specific to this observation. Discover them on each device.
- In USB audio mode, the unpaired Windows PC could read that service list. Initial serial connections timed out and Windows' service-based attempts returned [Winsock 10051](https://learn.microsoft.com/en-us/windows/win32/bluetooth/bluetooth-and-connect). Normal Windows pairing with the audio endpoint failed with error 1244 and a BTHUSB authentication failure. No serial payload was exchanged in this mode. An advertised serial service does not establish that the device sends button data.
- Divoom describes the game [press](https://docin.divoom-gz.com/web/#/5/280) and [release](https://docin.divoom-gz.com/web/#/5/281) commands as app-to-speaker controls. They do not document a speaker-to-app subscription. No game commands or source switches are needed for this check.
