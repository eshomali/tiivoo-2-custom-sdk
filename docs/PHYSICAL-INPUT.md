# Reading physical Tiivoo-2 controls during live display updates

This page covers the sealed retail speaker. No modified firmware, Pico, Scoreboard, key injection or simulated contacts are involved. There is no verified raw Back-button event yet.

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

## Evidence from a live unit

During a combined test with the six controls and the knob, two presses were seen on USB. Previous Track was followed by its release 18 ms later. Next Track followed the first press by 2.29 s and released after 22 ms. Studio reported USB audio, Resources and a live display connection. This confirms media input during a live stream. That mixed run alone cannot identify the physical switch.

## Bluetooth findings

- **Bluetooth LE** carried the active display. The connected service list exposed Generic Access and the vendor service `49535343-fe7d-4ae5-8fa9-9fafd205e455`. There was no standard HID service in that list. A second process requesting shared read-only access received `SHARING_VIOLATION`. The running writer retained its connection. Prior captures on both notifying characteristics found no distinct raw directional or Back message. This run did not capture new LE notification payloads.
- **Characteristic roles** in [Microchip's ISSC application note, page 82](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/IS1678S_ApplicationNote.pdf#page=82) provide a comparison for these UUIDs. The note associates `1E4D` with transmitted data, `8841` with received data and `6DAA` with connection parameters. It cannot establish Divoom's implementation or chip model.
- **Bluetooth Classic** returned seven SDP service records for the Tiivoo audio endpoint. They included A2DP, AVRCP controller and target, hands-free, message access and two services named `JL_SPP`. The standard Serial Port service advertised RFCOMM channel 1. The vendor service `fe010000-1234-5678-abcd-00805f9b34fb` advertised channel 10. No Classic HID service was listed. Channel assignments are specific to this observation. Discover them on each device.
- The unpaired Windows PC could read that service list. Initial serial connections timed out and Windows' service-based attempts returned [Winsock 10051](https://learn.microsoft.com/en-us/windows/win32/bluetooth/bluetooth-and-connect). No serial payload was exchanged. An advertised serial service does not establish that the device sends button data.
- Divoom describes the game [press](https://docin.divoom-gz.com/web/#/5/280) and [release](https://docin.divoom-gz.com/web/#/5/281) commands as app-to-speaker controls. They do not document a speaker-to-app subscription. No game commands or source switches are needed for this check.
