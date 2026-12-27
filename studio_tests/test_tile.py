"""End-to-end tile reception in the native UI, no Bluetooth involved."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from test_studio import inputs

from studio.app import Studio
from studio.studio_link import StudioLink
from studio.studio_ui import RADIO, SELECT
from studio.tile import Tile
from tiivoo2.apps import publish


class TileTest(unittest.TestCase):
    def test_initial_read_updates_and_back(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "frame.png"
            tile = Tile(path)
            w = Studio(
                prefs_path=Path(folder) / "custom.json", tile=tile, inputs=inputs()
            )
            w.setAttribute(Qt.WA_DontShowOnScreen)
            self.addCleanup(w.close)
            w.link = StudioLink()
            w.last = None
            w.tick()
            self.assertEqual(w.ui.app, RADIO)
            self.assertEqual(w.link.latest[2], "Custom")
            self.assertIs(w.link.latest[1], tile.waiting)
            for color in ((180, 10, 40), (32, 16, 64)):
                publish(path, Image.new("RGB", (128, 128), color))
                w.tick()
                self.assertEqual(w.link.latest[1].getpixel((0, 0)), color)
            path.write_bytes(b"broken")
            w.tick()
            self.assertIs(w.link.latest[1], tile.waiting)
            w.key(SELECT)
            self.assertEqual(w.link.latest[2], "Home")
            self.assertFalse(w.link.quit.is_set())
            app.processEvents()

    def test_default_no_ai_or_bluetooth(self):
        app = QApplication.instance() or QApplication([])
        with (
            TemporaryDirectory() as folder,
            patch("studio.app.Limits") as limits,
            patch("studio.app.Sampler") as sensors,
            patch("studio.app.StudioLink") as writer,
        ):
            sensors.return_value.latest = None
            w = Studio(prefs_path=Path(folder) / "prefs.json")
            w.setAttribute(Qt.WA_DontShowOnScreen)
            self.addCleanup(w.close)
            self.assertEqual(w.prefs.view, 1)
            self.assertEqual(w.status, "Preview")
            writer.assert_not_called()
            limits.assert_not_called()
            app.processEvents()
