"""Isolated controls replay. No real GPIO, HID, Bluetooth or saved preferences."""

import asyncio
import runpy
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from test_studio import inputs, native_build

from adapter.pico import presses
from studio.app import Studio
from studio.counters import Sample
from studio.plan_limits import ROOT as HOME
from studio.studio_link import StudioLink
from studio.studio_ui import MUSIC, RESOURCES, SETTINGS, Preferences
from tiivoo2 import Status
from tiivoo2 import controls as dc
from tiivoo2.codec import SOURCES
from tiivoo2.key_board import contact_mask

PICO = HOME / "adapter" / "pico"


def report(seq, mask):
    return bytes([7, 84, 50, 1, seq, mask, mask ^ 255])


class AdapterFirmware(unittest.TestCase):
    def test_switch_trace_to_adapter_events(self):
        events = []
        reader, decoder = presses.Presses(), dc.Decoder()
        up = ("inner_top", "outer_bottom")
        back = ("b_right", "b_left")
        # Held at boot, chord, missing sample and unrecognized pair must
        # each require a known stable release before another press.
        trace = [
            [up],
            [],
            [up, back],
            [back],
            [],
            None,
            [up],
            [],
            [("b_left", "inner_top")],
            [up],
            [],
            [up],
            [up],
            [],
            [back],
        ]
        for index, snapshot in enumerate(trace):
            for dt in (0, 19, 20, 30):
                packet = reader.sample(contact_mask(snapshot), 40 * index + dt)
                if packet:
                    events.append((index, decoder.decode(b"\x07" + packet)))
        self.assertEqual(events, [(11, "up"), (14, "back")])

    def test_hid_descriptor(self):
        hid = Obj(Device=Mock(side_effect=Obj), enable=Mock())
        supervisor = Mock()
        with patch.dict(sys.modules, {"usb_hid": hid, "supervisor": supervisor}):
            runpy.run_path(str(PICO / "boot.py"))
        (device,) = hid.enable.call_args.args[0]
        self.assertEqual((device.usage_page, device.usage), (dc.PAGE, dc.USAGE))
        self.assertEqual(device.report_ids, (7,))
        self.assertEqual(device.in_report_lengths, (6,))
        self.assertEqual(device.out_report_lengths, (0,))
        self.assertEqual(
            device.report_descriptor,
            bytes.fromhex(
                "06 31 FF 09 74 A1 01 85 07 15 00 26 FF 00 75 08 95 06 19 01 29 06 81 02 C0"
            ),
        )

    def test_pico_loop_to_decoder(self):
        # Execute the actual CircuitPython entry point with fake active-low switches.
        masks = [0] * 4
        for bit in [1, 2, 4, 8, 16, 32]:
            masks.extend([bit] * 9 + [0] * 4)
        step = 0
        packets = []
        pins = []

        class Pin:
            def __init__(self, n):
                self.gp = n

            def switch_to_input(self, *, pull):
                pins.append((self.gp, pull))

            @property
            def value(self):
                return not (masks[step] & (1 << (self.gp - 2)))

        class EndTrace(Exception):
            pass

        def advance(delay):
            nonlocal step
            step += 1
            if step == len(masks):
                raise EndTrace

        controls = Obj(usage_page=dc.PAGE, usage=dc.USAGE, send_report=packets.append)
        mocks = {
            "board": Obj(**{f"GP{i}": i for i in range(2, 8)}),
            "digitalio": Obj(Pull=Obj(UP="up"), DigitalInOut=Pin),
            "usb_hid": Obj(devices=[controls]),
            "supervisor": Obj(
                ticks_ms=lambda: step * 10, runtime=Obj(usb_connected=True)
            ),
            "time": Obj(sleep=advance),
            "presses": presses,
        }
        with patch.dict(sys.modules, mocks), self.assertRaises(EndTrace):
            runpy.run_path(str(PICO / "code.py"))
        self.assertEqual(pins, [(i, "up") for i in range(2, 8)])
        decoder = dc.Decoder()
        self.assertEqual(
            [decoder.decode(b"\x07" + p) for p in packets],
            ["left", "right", "up", "down", "select", "back"],
        )

    def test_startup_contact_bounce_hold_chord_and_wrap(self):
        p = presses.Presses()
        trace = [
            (1, 0),
            (1, 80),
            (0, 85),
            (0, 105),
            (2, 110),
            (0, 115),
            (2, 117),
            (2, 136),
            (2, 137),
            (2, 600),
            (0, 610),
            (0, 620),
            (2, 630),
            (2, 700),
            (0, 800),
            (0, 825),
            (3, 830),
            (1, 840),
            (1, 900),
            (0, 915),
            (0, 935),
            (32, (1 << 29) - 8),
            (32, 11),
            (32, 12),
        ]
        got = [(t, packet) for bit, t in trace if (packet := p.sample(bit, t))]
        self.assertEqual(got, [(137, report(1, 2)[1:]), (12, report(2, 32)[1:])])

    def test_report_filter_duplicates_and_sequence_wrap(self):
        d = dc.Decoder()
        for bad in (
            [],
            [0] * 7,
            report(1, 3),
            report(1, 0),
            report(1, 64),
            report(1, 2)[:-1],
            report(1, 2)[:-1] + b"\x01",
            report(1, 1) + b"\0",
        ):
            self.assertIsNone(d.decode(bad))
        self.assertEqual(d.decode(report(255, 1)), "left")
        self.assertIsNone(d.decode(report(255, 1)))
        self.assertEqual(d.decode(report(0, 2)), "right")

    def test_only_custom_collection(self):
        dev = {
            "vendor_id": 0x239A,
            "product_id": 0x80F4,
            "usage_page": 0xFF31,
            "usage": 0x74,
            "path": b"our",
        }
        others = [{**dev, key: 0} for key in dev]
        with patch.object(dc.hid, "enumerate", return_value=others + [dev]) as scan:
            self.assertEqual(dc.matching_paths(), [b"our"])
            scan.assert_called_once_with(0x239A, 0x80F4)

    def test_reconnect_and_stale_events(self):
        reader = dc.DirectControls()
        reader.session = object()
        now = monotonic()
        for record in [
            (object(), now, "up"),
            (reader.session, now - 1, "select"),
            (reader.session, now, "left"),
        ]:
            reader.events.put(record)
        self.assertEqual(list(reader.pending()), ["left"])
        reader.events.put((reader.session, now, "back"))
        reader.stop()
        self.assertEqual(list(reader.pending()), [])

    def test_hid_read_unplug_and_overflow(self):
        reader = dc.DirectControls()
        fake = Mock()
        events = []

        def read(*args):
            if not events:
                events.append("sent")
                return list(report(1, 4))
            events.extend(reader.pending())
            raise OSError("unplugged")

        fake.read.side_effect = read
        with (
            patch.object(dc.hid, "device", return_value=fake),
            self.assertRaises(OSError),
        ):
            reader._capture(b"test")
        self.assertEqual(events, ["sent", "up"])
        fake.close.assert_called_once()
        self.assertIsNone(reader.session)
        fake.read.side_effect = [report(i, 8) for i in range(17)]
        with patch.object(dc.hid, "device", return_value=fake):
            reader._capture(b"test")
        self.assertEqual(list(reader.pending()), [])


# The real C renderer and Studio dispatch run against an inert BLE worker.
@unittest.skipUnless(native_build(), "Build the portable UI first")
class AdapterStudio(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.folder = TemporaryDirectory(dir=HOME / ".work")
        self.addCleanup(self.folder.cleanup)
        path = Path(self.folder.name) / "studio.json"
        Preferences(knob=True, view=0).save(path)
        self.reader = dc.DirectControls()
        self.reader.start = Mock()
        self.reader.session = object()
        w = self.w = Studio(prefs_path=path, inputs=inputs(), adapter=self.reader)
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.showMinimized()
        self.addCleanup(w.close)
        self.reader.start.assert_called_once()
        w.link = StudioLink()
        w.consume("source", SOURCES[7])
        w.consume("ack", (True, "Resources", monotonic()))
        w.draw()
        self.decoder = dc.Decoder()
        self.seq = 0

    def press(self, mask):
        self.seq += 1
        action = self.decoder.decode(report(self.seq, mask))
        self.reader.events.put((self.reader.session, monotonic(), action))
        self.w.tick()

    def test_direct_grid_and_live_updates(self):
        w = self.w
        self.assertTrue(w.isMinimized())
        self.assertEqual(w.link.latest[-1], "Resources")
        w.turn(2, monotonic() + 3)
        self.assertTrue(w.ui.state.opened)
        for bit, app in (
            (32, RESOURCES),
            (2, MUSIC),
            (8, SETTINGS),
            (4, MUSIC),
            (1, RESOURCES),
        ):
            self.press(bit)
            self.assertEqual(w.ui.app, app)
            self.assertEqual(w.link.latest[-1], "Home")
        self.press(16)
        self.assertEqual(w.link.latest[-1], "Resources")
        self.press(2)
        self.assertEqual(w.prefs.view, 1)
        self.assertTrue(w.prefs.knob)
        initial = w.link.latest[1].tobytes()
        w.sampler.latest = (monotonic(), Sample(92, 84, 37))
        w.tick()
        self.assertNotEqual(w.link.latest[1].tobytes(), initial)
        self.assertEqual(w.link.latest[-1], "Resources")
        self.assertFalse(w.link.quit.is_set())

    def test_source_and_connection_gates(self):
        w = self.w
        w.last_ack = monotonic() - 5
        self.press(32)
        self.assertTrue(w.ui.state.opened)
        w.consume("source", SOURCES[1])
        w.consume("ack", (True, "Resources", monotonic()))
        self.press(32)
        self.assertTrue(w.ui.state.opened)
        w.consume("source", SOURCES[0])
        self.press(32)
        self.assertTrue(w.ui.state.opened)
        w.consume("ack", (True, "Resources", monotonic()))
        self.press(32)
        self.assertFalse(w.ui.state.opened)
        w.release()
        with patch.object(w, "toggle") as toggle:
            self.press(32)
            toggle.assert_not_called()

    def test_audio_tiles_keep_streaming_on_second_click(self):
        w = self.w
        original = w.link
        self.press(32)
        for tile in ("Music", "Radio"):
            self.press(2)
            self.press(16)
            self.assertEqual(w.link.latest[-1], tile)
            self.press(16)
            self.assertIs(w.link, original)
            self.assertEqual(w.link.latest[-1], "Home")
            self.assertFalse(original.quit.is_set())

    def test_live_writer_during_hardware_navigation(self):
        # Full send loop, fake radio and device. Require an additional live sample
        # after leaving and reopening the Resources page, with no score requests.
        w = self.w
        writer = w.link
        pictures = []

        async def display(image):
            pictures.append((writer.latest[-1], image.tobytes()))
            if len(pictures) == 1:
                self.press(32)
            elif len(pictures) == 2:
                self.press(16)
            elif len(pictures) == 3:
                w.sampler.latest = (monotonic(), Sample(88, 97, 45))
                w.tick()
            else:
                writer.stop()
            return Obj(status=Status(7))

        asyncio.run(asyncio.wait_for(writer.run_link(Obj(show=display)), 2))
        self.assertEqual(
            [n for n, _ in pictures], ["Resources", "Home", "Resources", "Resources"]
        )
        self.assertNotEqual(pictures[2][1], pictures[3][1])
        self.assertTrue(w.isMinimized())

    def test_offline_preview(self):
        w = self.w
        w.link = None
        w.status = "Preview"
        self.press(32)
        self.assertFalse(w.ui.state.opened)
        self.press(16)
        self.assertTrue(w.ui.state.opened)
        self.assertIsNone(w.link)
