# Tiivoo-2 Key board · candidate switch contacts

**For comparison with a drawing or a spare board only. No electrical measurements yet.** This page predicts which two terminals a press could join at the physical switch. It assigns **zero pins** on either ribbon. Keep the daily-use speaker closed. Never connect USB, a meter or Pico pins to the installed board based on these predictions.

![Candidate joystick terminals and Back switch as seen in the two FCC photographs. All functions await electrical confirmation.](key-board.svg)

## Match the view first

Use [page 2 of the Tiivoo-2 internal photos](https://fccid.io/m/87f193bd66855d6cc7925f681a03c7569dbcc541f6439afdc591d9447a387912.pdf#page=2). The pictured board is marked `Key`, `REV1-1`, `DATE 20240410`. View the component side with the two ribbon sockets above the controls. Looking from the front, the knob is left and the joystick is right.

- **Inner** is the column of three joystick terminals nearer Back. **Outer** is nearer the right edge of the speaker.
- **Top** is toward the display sockets. **Bottom** is toward the feet. A joystick terminal position does not necessarily correspond to the way the stick moves.
- The **unrotated lower photo** shows the solder side with the writing upside down. The joystick is still on the right, but top and bottom have swapped. Rotate the photo 180° to read the writing and the joystick is on the left, with the outer column on the left.
- **B-left** and **B-right** name the two feet visible on the near edge of the Back switch in the upper photo. The opposite edge is obscured. Confirm the contacts and any duplicate or mechanical tabs separately.

## Predictions to check on a spare

The common candidate for all five joystick events is **outer bottom**. Common means shared switch terminal. Its electrical connection to ground, a voltage or another circuit is unknown. Every row below is a hypothesis.

| Physical action, facing the speaker | Candidate pair on the component side | Reason |
| --- | --- | --- |
| Up | Outer bottom and inner top | F3 after rotation |
| Down | Outer bottom and inner bottom | F1 after rotation |
| Left | Outer bottom and inner middle | F4 after rotation |
| Right | Outer bottom and outer middle | F2 after rotation |
| Center click | Outer bottom and outer top | F5, axial press |
| Back | B-left and B-right | Two exposed feet of the separate tactile switch. The far pair is hidden. |

No photo shows whether Back shares the joystick common, which terminals reach a ribbon directly or whether the electronics combine presses onto a single signal. A correct switch-level prediction would still leave those questions open.

## Run the proposed map in software

[`tiivoo2.key_board`](../tiivoo2/key_board.py) implements this table without accessing the speaker. A sample is a **complete list of closed pairs**, in either order within a pair. The positions are names on the switch body. They have no numerical relationship to USB reports, GPIOs or ribbon pins.

```python
from tiivoo2.key_board import BUTTONS, INVALID, contact_mask

mask = contact_mask([("inner_top", "outer_bottom")])
assert BUTTONS[mask] == "up"
assert contact_mask([("b_right", "b_left")]) == 32
assert contact_mask([]) == 0
assert contact_mask(None) == INVALID
```

For a recorded trace, pass **every** mask to [`Presses.sample(mask, milliseconds)`](pico/presses.py) from the source checkout, including releases and invalid samples. An empty list is a known release. Unknown pairs, missing data and chords return `INVALID` (255) so a held control cannot fire after an ambiguous sample. A new press needs a stable release first. This is a model of the six proposed switches. A real reader would still need an independent source of contact data.

The [portable C11 example](../examples/switches.c) consumes symbolic terminal pairs directly in the native launcher. See [native switch input](../docs/DEVELOPERS.md#native-switch-input) to compile and run it without a speaker.

## Why this arrangement is plausible

The distinctive clue is the **unequal spacing**. The switch in the [Leye LY-A07-12 drawing, page 4](https://hystypec.com/uploads/soft/220625/FS-1506D.pdf#page=4) and the [HOF MT-1506DN-01 drawing](https://www.hofswitch.com/uploads/soft/220512/1-220512141548.pdf) has terminal columns 10.5 mm apart. Each has a 2.8 mm gap followed by a 3.7 mm gap. Both drawings give the same contact table. A [second LY-A07-12 drawing, page 4](https://aitendo3.sakura.ne.jp/aitendo_data/product_img/parts/swith/multi_function/10X10X10.pdf#page=4) shows a 10.2 mm variant with the same gap pattern and switch logic. None names Divoom as a customer. The exact installed part and its shaft are unidentified.

In the drawings the short gap is at the top. In the Tiivoo **front view** it appears at the bottom. Rotating the reference switch 180° places its shared terminal at outer bottom and reverses both axes. This assumes the pictured part follows the same contact logic. A compatible footprint can have different wiring.

### Back button comparison

The middle switch in the front photograph appears about **4.5 mm wide**, with approximately **3 mm** between the two visible feet. The [Xyeconn TS010 series drawing](https://atta.szlcsc.com/upload/public/pdf/source/20240318/9B580A908D4CF2A418F15BE469F34917.pdf#page=1) shows a comparable four-foot tactile switch. On that switch, the two feet projecting toward the viewer would be separate at rest and joined on a press. Each would also have a duplicate on the far side. This predicts a useful pair to check on a spare. The photograph cannot confirm the exact part or the hidden connections.

### Photo measurements

These estimates are useful for comparing drawings only. The photos are oblique and the rear view rests at a different angle. Zooming the PDF cannot recover hidden traces.

1. Match the holes, edge notches and corners of the bare board across the upper and lower photos on page 2. Use these landmarks to project the rear positions into the front view. Avoid raised shafts and caps as reference points.
2. Use the two rulers in the upper photo to estimate millimeters on the board plane. The projected separation of the three pairs of opposite terminals is about **10.3–10.6 mm**. The two short intervals measure about **2.7–2.9 mm** and the long ones about **3.6–3.7 mm**. These ranges describe variation in the image measurements, not manufacturing tolerances.
3. Cross-check without a ruler. In the lower photo as printed, the middle joint sits about **42%** of the way down the inner column and **45%** down the outer column. The reference short interval takes up **43%** of the span. The visible inner row on the component face has the longer interval above the middle joint, consistent with the flip.

The [measurement notes](MEASUREMENTS.md) give the landmark coordinates, scale and orientation checks. They can be reviewed without a speaker.

## What would confirm or reject it

Request the matching Key board schematic or an existing measurement report from a qualified repairer with an isolated, unpowered spare. See the [inspection precautions](README.md#technician-inspection-before-any-connection). There is no need to open a working speaker.

1. Record the revision and orientation. Check all 15 unique pairs of the six joystick positions at rest and during each individual action. Record actual resistance and any open readings. Check Back separately and check for links between the two controls.
2. Five distinct closures sharing one endpoint would support the switch model. A single contradiction rejects the affected mapping. Multiple closures, permanent connections or nonzero resistance steps need circuit analysis. Do not assume pull-ups or a common ground.
3. Separately document which switch terminals reach which flex contacts, any intervening components and any shared paths to the display, knob, power or LEDs. Include pin 1, cable contact face and the view at both ends. A matching switch alone cannot establish these.
4. Use the [adapter decision table](README.md#technician-inspection-before-any-connection) before considering any interface. Keep the Pico limited to its independent bench circuit.
