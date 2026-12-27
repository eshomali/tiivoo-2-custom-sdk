"""Exercise the proposed switch map and a completely separate USB monitor."""

import ctypes as ct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from test_studio import inputs, native_build

from studio.app import Studio
from studio.counters import Sample
from studio.plan_limits import ROOT
from studio.studio_link import StudioLink
from studio.studio_ui import (
    MUSIC,
    NEXT,
    RESOURCES,
    SETTINGS,
    Config,
    Launcher,
    Preferences,
    State,
)
from tiivoo2 import speaker_usb as usb
from tiivoo2.codec import SOURCES
from tiivoo2.key_board import CANDIDATE_PAIRS


class ContactFilter(ct.Structure):
    _fields_ = [
        ("since_ms", ct.c_uint32),
        ("terminals", ct.c_uint),
        ("seen", ct.c_uint8),
        ("ready", ct.c_uint8),
    ]


@unittest.skipUnless(native_build(), "Build the portable UI first")
class NativeContacts(unittest.TestCase):
    def setUp(self):
        self.launcher = Launcher(Preferences(startup=-1))
        self.sample = self.launcher.dll.ui_sample_contacts
        self.sample.argtypes = (
            ct.POINTER(State),
            ct.POINTER(Config),
            ct.POINTER(ContactFilter),
            ct.c_uint,
            ct.c_uint32,
        )
        self.sample.restype = ct.c_int
        self.reader = ContactFilter()

    def read(self, terminals, t):
        return self.sample(
            self.launcher.state, self.launcher.cfg, self.reader, terminals, t
        )

    def test_all_256_terminal_masks_match_the_sdk(self):
        terminals = (
            "inner_top",
            "inner_middle",
            "inner_bottom",
            "outer_top",
            "outer_middle",
            "outer_bottom",
            "b_left",
            "b_right",
        )
        proposed = {
            sum(1 << terminals.index(k) for k in pair): mask
            for mask, pair in CANDIDATE_PAIRS.items()
        }
        for bits in range(256):
            with self.subTest(bits=bits):
                self.reader = ContactFilter()
                self.launcher.state = State(1, 0, 0)
                for t in (0, 20):
                    self.assertEqual(self.read(0, t), -1)
                for t in (21, 40):
                    self.assertEqual(self.read(bits, t), -1)
                mask = proposed.get(bits)
                self.assertEqual(self.read(bits, 41), -1 if mask is None else 0)
                self.assertEqual(self.read(bits, 400), -1)
                self.assertEqual(
                    self.launcher.state.cursor, {1: 0, 2: 2, 4: 3, 8: 3}.get(mask, 1)
                )
                self.assertEqual(self.launcher.state.opened, int(mask == 16))

    def test_startup_invalid_press_release_wrap_and_audio_handoff(self):
        right, select, back = 32 | 16, 32 | 8, 64 | 128
        for bits, t in (
            (right, 0),
            (right, 30),
            (0, 41),
            (0, 61),
            (255, 90),
            (select, 91),
            (select, 120),
            (0, 150),
            (0, 170),
            (right, 0xFFFFFFF8),
            (right, 11),
        ):
            self.assertEqual(self.read(bits, t), -1)
        self.assertEqual(self.read(right, 12), 0)
        self.assertEqual(self.launcher.app, MUSIC)
        for index, (bits, opened) in enumerate(
            ((select, 1), (select, 0), (select, 1), (back, 0))
        ):
            t = 100 + index * 100
            for code, dt in ((0, 0), (0, 20), (bits, 21)):
                self.assertEqual(self.read(code, t + dt), -1)
            self.assertEqual(self.read(bits, t + 41), 0)
            self.assertEqual(self.launcher.state.opened, opened)


class USBMonitor(unittest.TestCase):
    def test_live_trace_preserves_edges_and_rejects_different_report_ids(self):
        received = []
        monitor = usb.MediaMonitor(seconds=5, on_report=received.append)
        device = Mock()
        device.read.side_effect = [
            [],
            [32, 0],
            [0, 0],
            [0, 16, 0],
            [0, 0, 0],
            [7, 32, 0],
        ]
        monitor.observe(device)
        self.assertEqual(received, [usb.PREVIOUS, bytes(2), usb.NEXT, bytes(2)])
        self.assertEqual(monitor.latest.reports, 4)
        self.assertEqual(monitor.latest.status, "Unexpected report size")
        self.assertEqual(monitor.latest.last_nonzero, usb.NEXT)
        device.write.assert_not_called()
        for value in (0, 901):
            with self.assertRaises(ValueError):
                usb.MediaMonitor(seconds=value)

    def test_only_one_matching_media_collection(self):
        target = {
            "vendor_id": usb.VID,
            "product_id": usb.PID,
            "usage_page": 12,
            "usage": 1,
            "interface_number": 4,
            "path": b"media",
        }
        others = [
            {**target, k: v}
            for k, v in (
                ("usage_page", 1),
                ("interface_number", 3),
                ("usage", 2),
                ("product_id", 0),
                ("vendor_id", 0),
                ("path", None),
            )
        ]
        for matches in ([], [target, target], [target]):
            with (
                patch.object(usb.hid, "enumerate", return_value=others + matches),
                patch.object(usb.hid, "device") as device,
            ):
                monitor = usb.MediaMonitor()
                device.return_value.read.side_effect = OSError
                monitor.run()
                if len(matches) == 1:
                    device.return_value.open_path.assert_called_once_with(b"media")
                    device.return_value.close.assert_called_once()
                    self.assertEqual(monitor.latest.status, "USB unavailable")
                else:
                    device.assert_not_called()

    def test_observation_timeout_and_unexpected_length(self):
        device = Mock()
        device.read.side_effect = [[], [8, 0], [0, 0]]
        monitor = usb.MediaMonitor()
        with patch.object(usb, "monotonic", side_effect=[0, 0.2, 1, 29.8, 30]):
            monitor.observe(device)
        self.assertEqual(monitor.latest, usb.Observation("Finished", 2, b"\x08\x00"))
        device.read.side_effect = [[1, 2, 3]]
        monitor.observe(device)
        self.assertEqual(monitor.latest, usb.Observation("Unexpected report size"))
        device.write.assert_not_called()
        device.send_feature_report.assert_not_called()


@unittest.skipUnless(native_build(), "Build the portable UI first")
class SwitchLabStudio(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        folder = TemporaryDirectory(dir=ROOT / ".work")
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "studio.json"
        Preferences(knob=True, theme=3).save(self.path)
        self.before = self.path.read_bytes()
        with (
            patch.object(usb.hid, "enumerate") as scan,
            patch("studio.app.StudioLink") as ble,
        ):
            w = self.w = Studio(switch_lab=True, prefs_path=self.path, inputs=inputs())
            self.addCleanup(w.close)
            w.setAttribute(Qt.WA_DontShowOnScreen)
            w.show()
            self.app.processEvents()
            scan.assert_not_called()
            ble.assert_not_called()
        self.lab = w.lab

    def test_contacts_and_settings_are_session_only(self):
        w = self.w
        self.assertFalse(w.prefs.knob)
        self.assertFalse(w.ui.state.opened)
        self.assertEqual(w.ui.app, RESOURCES)
        for mask, tile in ((2, MUSIC), (8, SETTINGS), (4, MUSIC), (1, RESOURCES)):
            self.lab.buttons[mask].click()
            self.assertEqual(w.ui.app, tile)
            self.assertTrue(self.lab.buttons[mask].isChecked())
        self.lab.buttons[16].click()
        self.assertTrue(w.ui.state.opened)
        self.assertIn("07 54 32 01 05 10 EF", self.lab.packet.text())
        w.key(NEXT)
        self.assertEqual(w.prefs.view, 2)
        self.lab.buttons[32].click()
        self.assertFalse(w.ui.state.opened)
        self.assertIn("B-left", self.lab.pair.text())
        self.assertEqual(self.path.read_bytes(), self.before)
        self.assertIsNone(w.link)

    def test_live_telemetry_and_source_gates(self):
        w = self.w
        link = w.link = StudioLink()
        w.consume("source", SOURCES[7])
        self.lab.buttons[16].click()
        self.assertFalse(w.ui.state.opened)
        self.assertIn("Paused", self.lab.pair.text())
        w.consume("ack", (True, "Home", monotonic()))
        self.lab.buttons[16].click()
        self.assertEqual(link.latest[-1], "Resources")
        old = link.latest[1].tobytes()
        w.sampler.latest = (monotonic(), Sample(56, 62, 71))
        w.tick()
        self.assertNotEqual(old, link.latest[1].tobytes())
        self.lab.buttons[32].click()
        self.assertEqual(link.latest[-1], "Home")
        self.assertFalse(link.quit.is_set())
        w.consume("source", SOURCES[1])
        w.consume("ack", (True, "Home", monotonic()))
        self.lab.buttons[16].click()
        self.assertFalse(w.ui.state.opened)

    def test_usb_and_simulation_are_independent(self):
        device = Mock()
        device.read.side_effect = [[8, 0], [0, 0], [16, 0], OSError()]
        with (
            patch.object(usb, "media_paths", return_value=[b"test"]),
            patch.object(usb.hid, "device", return_value=device),
        ):
            self.lab.listen.click()
            self.lab.monitor.join(1)
            self.lab.update_usb()
        self.assertIn("3 reports", self.lab.usb.text())
        self.assertIn("10 00", self.lab.usb.text())
        self.assertEqual(self.lab.presses.seq, 0)
        self.assertFalse(self.w.ui.state.opened)
        self.lab.buttons[2].click()
        self.assertEqual(self.lab.monitor.latest.reports, 3)
        self.assertEqual(self.w.ui.app, MUSIC)
        self.assertFalse(self.lab.timer.isActive())
        device.close.assert_called_once()
        device.write.assert_not_called()
