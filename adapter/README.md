# Original joystick and Back button

For live Left and Right on a closed speaker, start with [Studio USB joystick mode](../docs/STUDIO.md#usb-joystick). It needs no adapter. The design below explores separate access to all six switches.

**Status**  ·  Bench prototype. The Windows app runs. The six controls have passed software replay. No Pico, original switch assembly or custom cable has been tested. No Tiivoo connector pin has been identified.

[Technician worksheet](Tiivoo-2-switch-check.pdf) · [Windows preview](../docs/studio.png) · [Pico files](pico/) · [Windows reader](../tiivoo2/controls.py) · [Offline tests](../studio_tests/test_direct.py)

The [Studio switch lab](../docs/STUDIO.md#switch-lab) runs the proposed terminal map through the debouncer, adapter decoder and live launcher. It can also observe USB audio media reports separately. Both checks work with the speaker closed.

## What the internal photos change

The [photos of both boards](WIRING.md) show a shared front PCB. The display flex appears to connect to it, and the knob handles power. **Leave the factory ribbon in place.** A simple swap of the whole assembly could disable the screen and power control. No separate plug for just the joystick and Back appears in the photos. Hold off on ordering parts.

The [candidate switch contacts](CONTACTS.md) are for comparison with a spare board. There is no verified ribbon pinout.

Suggested message to Divoom, unsent

> Does the Tiivoo-2 have a mode to send joystick and Back events to Windows while suppressing its stock menus? For the Key and Main boards marked REV1-1, DATE 20240410 in FCC exhibit 7354672, can you share the connector drawing, cable contact orientation and signal names? In particular, are the five joystick actions and Back independent contacts, a resistor ladder or a scanned matrix? Which lines must stay connected for the display, knob, power and source selection? A spare Key board part number would also help.

## How it would work

```text
Studio position, if the contacts can be isolated

  Original joystick + Back --> Pico --> USB data --> Windows Studio
                                                          |
                                         Bluetooth LE display frames
                                                          |
                                                     Tiivoo-2

Factory position

  Original joystick + Back --> Key board --> factory link --> Tiivoo-2
```

An intermediate connector board would have to keep all unrelated signals connected and route the isolated switches to exactly **one** destination. Both the signals and their returns must be separated from the original circuits in the Studio position. A parallel tap leaves the speaker free to handle the same press and bring up a stock menu over the live frame. If the contacts share a return with the display or knob on Key, this passive design fails that requirement. No intermediate board has been validated.

In Studio mode the PC must be awake, connected and running the adapter build. The adapter handles the switches. The speaker still handles audio. There is no program installed on the speaker. The volume knob stays on its original path. The PC sends the latest screen over Bluetooth LE when the reported source is Bluetooth or USB audio. FM, card playback and unknown sources pause custom display traffic.

**Tradeoff**  ·  The original firmware loses the six inputs while they are diverted. Releasing the software display or unplugging the Pico USB cable does not return them to the factory board. Some functions such as pairing, source changes or tuning FM may require restoring the factory connector. Audio, boot behavior and the feasibility of external cable routing still need validation on real hardware.

## Technician inspection before any connection

Divoom treats the internal electronics and battery as [service items](https://divoom.com/pages/faqs). Use a qualified electronics technician. Have them record the results on the [fillable inspection sheet](Tiivoo-2-switch-check.pdf). If a manufacturer drawing confirms the assembly is unsuitable, skip opening it.

1. Have the technician isolate all power including USB and the internal battery, confirm the absence of voltage, and isolate the passive panel before checking resistance. Stop if this cannot be done safely. See [Fluke's continuity precautions, page 15](https://media.fluke.com/c76bf351-08cb-414e-90f8-b10800c17061_original%20file.pdf#page=21).
2. Document both faces of the switch board, board revision, cable, connector pitch, pin count, orientation and pin 1. Identify any lines shared with other functions. A photo alone cannot establish the wiring.
3. For each of the six actions, identify the pair that changes from open at rest to closed while pressed. Confirm the other contacts remain open and there is no electrical path through electronics, another button, the knob, shell or speaker ground. A common return solely among the disconnected switches is acceptable.
4. Confirm the stock board can tolerate the missing switch inputs while the knob, power and display stay connected. Require a keyed, insulated mating cable, strain relief and a safe exit path without drilling or pinching. Leave any unused stock contacts protected. Only a qualified technician should evaluate an installed assembly.

| Finding | Decision |
| --- | --- |
| Six independent normally open contacts, all conductors removable and isolated | Candidate for the Pico design below. Select connector parts only after measurements. |
| Resistance values vary by button, or a scanned matrix, shared active return or on-board controller is present | Stop. This design cannot read that panel directly. A different interface would require circuit details. |
| Controls soldered to the mainboard, no removable connector or safe cable exit | Stop the reversible harness project. An independent control pad could reuse the same Pico software but would use different switches. |

Keep the speaker board electrically out of the Pico switch circuit. No powered probing, pin guessing, trace cuts, shared signal return, splices or connection to speaker power. No claim of galvanic isolation through the PC. Change physical routing only with both devices fully unpowered. To restore normal operation, remove the harness and refit the untouched original plug with the original orientation.

## Bench test without opening the speaker

Use a spare **Raspberry Pi Pico (RP2040, non-W)** with headers or a Pico H running the ordinary Pico image, a USB data cable, a breadboard, six momentary normally open switches and jumpers. This is a bench parts list. It does not imply the Pico fits inside the Tiivoo.

Wire one side of each bench switch to the listed Pico GPIO and the other side to **Pico GND, physical pin 8**. Do this with the Pico unplugged. Internal pull-ups are enabled. No external voltage is needed. These GPIOs use 3.3 V logic and cannot take 5 V. See the [official Pico pinout](https://datasheets.raspberrypi.com/pico/Pico-R3-A4-Pinout.pdf) and [Pico board notes](https://circuitpython.org/board/raspberry_pi_pico/).

| Bench switch | Pico GPIO | Pico physical pin | Studio action |
| --- | --- | --- | --- |
| Left | GP2 | 4 | Previous |
| Right | GP3 | 5 | Next |
| Up | GP4 | 6 | Move up |
| Down | GP5 | 7 | Move down |
| Center click | GP6 | 9 | Open, change or return Home |
| Back | GP7 | 10 | Home |

**All pin numbers above belong to the Pico.** The connector on the speaker is still unknown.

1. Use a dedicated spare Pico. Back up any existing files first. On the Pico only, hold BOOTSEL while connecting USB. Use the stable [CircuitPython Pico UF2](https://circuitpython.org/board/raspberry_pi_pico/) on its RPI-RP2 drive.
2. Locate the [Pico files](pico/) on the PC. When CIRCUITPY appears, copy [presses.py](pico/presses.py), [boot.py](pico/boot.py) and [code.py](pico/code.py) to its root. Wait for writes to finish. Safely eject the drive, unplug and reconnect the Pico with every switch released. The custom HID descriptor loads at power-up. Do not put these files on the speaker.
3. After installing the SDK with the controls extra, run the bench reader in PowerShell from the repository root. It never contacts the speaker.

   ~~~powershell
   .\.venv\Scripts\python.exe -m pip install ".[controls]"
   .\.venv\Scripts\python.exe -m tiivoo2.controls
   ~~~

   Expect **Adapter connected** and one line per press. Verify left, right, up, down, select and back. A held switch must produce only one line. Release between presses. Stop the reader with Ctrl+C.
4. Quit any other Studio instance. Use the [Windows guide](../docs/STUDIO.md) to start Studio with **--adapter --home** in preview. Test each action before connecting.
5. With USB or Bluetooth audio active and stock menus dismissed, click **Show on Tiivoo**. Look for **Adapter connected** and **Live on speaker**. Minimize Studio. Back goes Home, a direction moves focus and click opens a tile. In Resources, directions or a click cycle the views. Music shows input and volume. Clicking again in Music or Radio goes Home and keeps streaming.
6. Check Resources values before and after navigation. Unplugging only the bench Pico should leave the live stream running. Reconnect, release the switches and press again after the connection indicator returns. Do not accept a physical installation if a navigation press still triggers a stock menu.

## Developer notes

The [adapter reader](../tiivoo2/controls.py) uses the existing Studio renderer, permissions, preferences, sensors, Bluetooth writer and display lock. The reader runs separately from both the UI and the Bluetooth worker. It listens only for the custom collection. It has no keyboard hooks, does not issue media keys and does not use the built-in score tool or volume changes for navigation.

The [Pico build definition](https://github.com/adafruit/circuitpython/blob/main/ports/raspberrypi/boards/raspberry_pi_pico/mpconfigboard.mk) uses USB VID/PID `239A:80F4`. The [custom HID](https://docs.circuitpython.org/en/latest/shared-bindings/usb_hid/index.html) has page `FF31`, usage `74`, report ID `07` and six payload bytes. Windows reads `07 54 32 01 seq mask complement`. The masks are 1, 2, 4, 8, 16 and 32 in the table order. The last byte is the mask XOR 255. A stable release and press each take 20 ms. Simultaneous contacts require a full release. Duplicate sequences, stale or disconnected events and ambiguous multiple adapters are rejected. Input pauses during an expired display acknowledgement, a modal dialog or focused name editing.
