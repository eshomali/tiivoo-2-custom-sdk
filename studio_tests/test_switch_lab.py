"""Exercise the proposed switch map and a completely separate USB monitor."""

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
from studio.studio_ui import MUSIC, NEXT, RESOURCES, SETTINGS, Preferences
from tiivoo2 import speaker_usb as usb
from tiivoo2.codec import SOURCES


class USBMonitor(unittest.TestCase):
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
