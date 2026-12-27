# Tiivoo-2 front controls · wiring evidence

**No verified speaker pinout yet.** Keep the speaker closed. The [Pico bench map](README.md#bench-test-without-opening-the-speaker) describes a separate test circuit. None of its pin numbers identify contacts inside a Tiivoo-2.

## What the controls do

Front view, looking at the display. The numbers come from the **Button Function Diagram** in [Divoom's English manual](https://cdn.shopify.com/s/files/1/0082/4105/3814/files/Tiivoo-2-English-User-Manual.pdf?v=1784095933).

| Left to right | Factory behavior | Implication for Studio |
| --- | --- | --- |
| 1 · Knob | Volume, playback, long press for power | Keep the entire knob on the factory circuit. |
| 2 · Back | One click returns, two switch audio source | Diverting this switch would also remove the factory source shortcut. |
| 3 · Joystick | Four directions and a center click | Studio needs five distinct events. Factory menus use the same control. |

The adapter needs six logical actions. The diagram gives no contact count, switch type or connector order. Even a seven-position plug would not establish six switches and a common return.

## How to identify the right evidence

Use **A8I-TIIVOO-2**. At the [FCC equipment search](https://www.fcc.gov/oet/ea/fccid), enter grantee `A8I` and product `-TIIVOO-2`. Choose the original May 29, 2024 application by Shenzhen Divoom Technology and look for **Internal photos**. Exclude the earlier Tivoo, Tivoo Max and Ditoo.

- [Exhibit 7354672](https://fccid.io/A8ITIIVOO2/Internal-Photos/Internal-photos-7354672) is listed as public. Its catalog record describes seven PDF pages and 4,085,598 bytes. The listing alone gives no evidence about traces.
- [Divoom's confidentiality request, exhibit 7354684](https://fcc.report/FCC-ID/A8I-TIIVOO-2/7354684.pdf#page=1) covers the schematic, block diagram and operational description. The [application index](https://fccid.io/A8I-TIIVOO-2) lists only metadata for these documents.
- The catalog reports SHA-256 `87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912` for the photo PDF. Compare with `Get-FileHash .\7354672.pdf -Algorithm SHA256` in PowerShell to identify an exact copy. A print-to-PDF export can have a different hash.

## What would settle the wiring

For an existing teardown, service drawing or repair donor, record the PCB revision, the side facing the display and both ends of every candidate cable. Match the center button and the five-way control to the front view before assigning labels. A bottom view can mirror left and right.

A usable pin map requires the contact pair for each direction, center and Back, plus evidence that all six can be isolated without taking power, audio or the display with them. A drawing for the same revision or a qualified technician's [isolated measurements](README.md#technician-inspection-before-any-connection) can settle that question. Until then, leave every speaker pin unassigned.
