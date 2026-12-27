"""Observed USB reports drive Studio only for a fresh USB audio connection."""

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
from studio.studio_ui import Preferences
from tiivoo2.codec import SOURCES
from tiivoo2.controls import TrackDecoder, UsbTrackControls
from tiivoo2.speaker_usb import NEXT, PREVIOUS


class TrackPackets(unittest.TestCase):
    def test_recorded_direction_pattern(self):
        trace = Mock()
        decoder = TrackDecoder(trace)
        packets = [
            bytes.fromhex(s) for s in ("1000", "0000", "1000", "0000", "2000", "0000")
        ]
        self.assertEqual(
            [decoder.decode(p) for p in packets],
            ["right", None, "right", None, "left", None],
        )
        self.assertEqual([c.args[0] for c in trace.usb.call_args_list], packets)

    def test_no_repeats_chords_play_pause_or_unknown_reports(self):
        decoder = TrackDecoder()
        self.assertEqual(decoder.decode(NEXT), "right")
        for packet in (
            NEXT,
            PREVIOUS,
            b"\x30\0",
            b"\x10",
            b"\x01\x10\0",
            bytes(2),
            b"\x08\0",
            NEXT,
            bytes(2),
            b"\x01\0",
            bytes(2),
        ):
            self.assertIsNone(decoder.decode(packet))
        self.assertEqual(decoder.decode(b"\0" + PREVIOUS), "left")

    def test_uses_speaker_collection_instead_of_pico(self):
        with patch("tiivoo2.speaker_usb.media_paths", return_value=[b"speaker"]):
            reader = UsbTrackControls()
            self.assertEqual(reader.paths(), [b"speaker"])
            self.assertIsInstance(reader.decoder_type(), TrackDecoder)


@unittest.skipUnless(native_build(), "Build the portable UI first")
class TrackStudio(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        folder = TemporaryDirectory(dir=ROOT / ".work")
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "studio.json"
        Preferences(view=0, knob=True).save(self.path)
        self.reader = UsbTrackControls()
        self.reader.start = Mock()
        self.reader.session = object()
        self.decoder = self.reader.decoder_type()
        w = self.w = Studio(prefs_path=self.path, inputs=inputs(), adapter=self.reader)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.showMinimized()
        self.assertTrue(w.usb_tracks)
        self.assertIn("Windows may also change tracks", w.note.text())

    def nudge(self, packet):
        action = self.decoder.decode(packet)
        self.decoder.decode(bytes(2))
        self.reader.events.put((self.reader.session, monotonic(), action))
        self.w.tick()

    def test_usb_only_live_view_and_freshness(self):
        w = self.w
        self.nudge(NEXT)
        self.assertEqual(w.prefs.view, 0)
        link = w.link = StudioLink()
        for mode in (0, 1, 2, 3, 123):
            w.consume("source", SOURCES.get(mode, "Unknown"))
            w.consume("ack", (True, "Resources", monotonic()))
            self.nudge(NEXT)
            self.assertEqual(w.prefs.view, 0)
        w.consume("source", SOURCES[7])
        w.consume("ack", (True, "Resources", monotonic() - 6))
        self.nudge(NEXT)
        self.assertEqual(w.prefs.view, 0)
        w.consume("ack", (True, "Resources", monotonic()))
        self.nudge(NEXT)
        self.assertEqual(w.prefs.view, 1)
        self.assertTrue(w.prefs.knob)
        self.assertEqual(link.latest[-1], "Resources")
        image = link.latest[1].tobytes()
        w.sampler.latest = (monotonic(), Sample(77, 65, 35))
        w.tick()
        self.assertNotEqual(link.latest[1].tobytes(), image)
        w.adapter_input("back")
        self.assertTrue(w.ui.state.opened)
        self.nudge(PREVIOUS)
        self.assertEqual(w.prefs.view, 0)
        self.assertFalse(link.quit.is_set())
        self.assertIs(w.link, link)
