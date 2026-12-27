# Tiivoo-2 front controls · wiring evidence

**The joystick, Back and power/volume control share one printed circuit board.** The [internal photos, page 2](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf#page=2) show both sides. They do not establish a speaker pinout. Keep the speaker closed. The [Pico bench map](README.md#bench-test-without-opening-the-speaker) describes a separate test circuit.

See the [candidate contact map for all six actions](CONTACTS.md). Two switch drawings fit the asymmetric pattern in the photographs. The proposed pairs are at the joystick and Back switch only. No ribbon wire, voltage or ground has been identified.

## What the teardown shows

Shenzhen Anbotek project 18220WC400927, Appendix III. Page numbers refer to the [seven-page PDF](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf). The observations apply to this photographed sample. Other production revisions could differ.

| Photograph | Visible evidence | Interpretation |
| --- | --- | --- |
| [Page 1](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf#page=1) | Two flex tails below the screen. The detached screen has a narrow orange tail. The separate pink part holds the control caps. | Removing the caps would leave the actual switches on the green board. |
| [Page 2, upper](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf#page=2) | One PCB with a metal knob shaft on the left, a small black tactile switch in the middle, and a tall black stick on the right. Two flat-flex sockets sit along the top edge. | The middle switch corresponds to Back. The narrow socket above the knob lines up with the display tail. |
| Page 2, lower | Rotate the view 180° to read the **Key** board marking, `REV1-1` and `DATE 20240410`. The joystick footprint has two columns of three solder positions and two elongated slots. | A five-way switch with a common terminal is plausible. The positions alone cannot tell us the common, direction order, center or return voltage. |
| [Page 4](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf#page=4) and [page 5](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf#page=5) | The **Main** PCB has a wide flat-flex socket, separate wire connectors, USB-C and a card slot. The lower photo on page 5 shows `REV1-1` and `DATE 20240410` upside down. | The wide socket is a candidate for the link to Key. The photographs don't show a continuous view of both ends mated. |
| [Page 6, upper](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf#page=6) | Pads with P labels and traces beside the controller on Main. | The picture does not assign these labels to functions. Matching numbers across boards do not prove continuity. |

### Probable cable route

```text
              LCD panel
                 :
          narrow orange flex
                 :
      +----------?--------------------+       +-------------+
      | Key       wider socket ?......?.......? Main        |
      |                               |       |             |
      | knob     Back       joystick  |       | USB-C, card |
      +-------------------------------+       +-------------+
```

The dotted routes are inferences from the physical layout. No separate joystick or Back harness is visible. Treat the wide ribbon as potentially carrying screen signals, illumination, knob and power control as well as button inputs. **Do not replace this ribbon with a Pico connection.**

### Ribbon size estimates

The front view on page 2 shows about five solder tails along one edge of the narrow socket and eight along one edge of the wide socket. The visible tails repeat at roughly 1 mm. The lower view on page 5 shows about sixteen much more closely spaced tails on Main. Their overall span against the ruler is roughly 7.5 mm, consistent with fifteen intervals at 0.5 mm.

**A 16-position, 0.5 mm interconnect is one possibility.** Alternating contacts could explain why only eight tails are visible on one side of the Key socket. [JST's FLZT drawing](https://www.jst.com/wp-content/uploads/2021/08/eFLZT.pdf#page=1) illustrates staggered terminals in a different connector. We cannot see the far row, the cable ends or the contact orientation well enough to identify a part. Do not order an adapter or cable from this estimate.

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

- [Exhibit 7354672](https://fccid.io/A8ITIIVOO2/Internal-Photos/Internal-photos-7354672) lists the internal photos as public. The reviewed file has seven pages and 4,085,597 bytes, one byte less than the index. Its SHA-256 matches the index exactly.
- [Divoom's confidentiality request, exhibit 7354684](https://fccid.io/m/a1c9daa2fb35c85c8297de3ca7ffed9c27340b5a1d8b708ec5267e52ea7c6871.pdf#page=1) covers the schematic, block diagram and operational description. The [application index](https://fccid.io/A8I-TIIVOO-2) lists only metadata for these documents.
- The verified photo PDF has SHA-256 `87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912`. Compare with `Get-FileHash .\7354672.pdf -Algorithm SHA256` in PowerShell if saved under this name. A print-to-PDF export can have a different hash.

## What would settle the wiring

The highest-value next source would be a Key-to-Main cable drawing for `REV1-1` dated `20240410`. A second option is a matching spare Key board and its flex from a repair donor. Keep the speaker in daily use intact. Document the side facing the display and both ends of the cable. A bottom view can mirror left and right.

A usable pin map requires the contact pair for each direction, center and Back, plus evidence that all six can be isolated without taking power, audio or the display with them. A drawing for the same revision or a qualified technician's [isolated measurements](README.md#technician-inspection-before-any-connection) can settle that question. Until then, leave every speaker pin unassigned.
