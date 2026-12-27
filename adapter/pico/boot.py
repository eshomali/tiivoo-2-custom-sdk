"""Run on the separate CircuitPython Pico at power-up. No speaker firmware."""

import supervisor
import usb_hid

supervisor.set_usb_identification(product="Studio Controls")
# Vendor-defined application, one six-byte input report, no keyboard or mouse.
descriptor = bytes(
    (
        0x06,
        0x31,
        0xFF,  # Usage Page FF31
        0x09,
        0x74,  # Usage 74
        0xA1,
        0x01,  # Collection (Application)
        0x85,
        0x07,  # Report ID 7
        0x15,
        0x00,  # Logical minimum 0
        0x26,
        0xFF,
        0x00,  # Logical maximum 255
        0x75,
        0x08,  # Eight bits per field
        0x95,
        0x06,  # Six fields
        0x19,
        0x01,  # First local usage
        0x29,
        0x06,  # Last local usage
        0x81,
        0x02,  # Data, variable, absolute
        0xC0,  # End Collection
    )
)
buttons = usb_hid.Device(
    report_descriptor=descriptor,
    usage_page=0xFF31,
    usage=0x74,
    report_ids=(7,),
    in_report_lengths=(6,),
    out_report_lengths=(0,),
)
usb_hid.enable((buttons,))
