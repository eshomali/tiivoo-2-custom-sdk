"""Bench firmware for a separate Pico. Use isolated dry contacts only."""

import time

import board
import digitalio
import supervisor
import usb_hid
from presses import Presses

# These are adapter pins, never Tiivoo connector numbers.
pins = []
for pin in (board.GP2, board.GP3, board.GP4, board.GP5, board.GP6, board.GP7):
    button = digitalio.DigitalInOut(pin)
    button.switch_to_input(pull=digitalio.Pull.UP)
    pins.append(button)

controls = next(
    dev for dev in usb_hid.devices if dev.usage_page == 0xFF31 and dev.usage == 0x74
)
presses = Presses()
while True:
    state = 0
    for index, button in enumerate(pins):
        if not button.value:
            state |= 1 << index
    event = presses.sample(state, supervisor.ticks_ms())
    if event and supervisor.runtime.usb_connected:
        try:
            controls.send_report(event)  # The only report ID in boot.py is 7.
        except OSError:
            # No replay on reconnection. Require a fresh press.
            pass
    time.sleep(0.002)
