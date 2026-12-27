"""Native renderer, editor and BLE policy checks. No physical changes or provider calls."""

import unittest
from pathlib import Path
from queue import Empty
from tempfile import TemporaryDirectory
from time import monotonic, time
from types import SimpleNamespace as Obj
from unittest.mock import Mock

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from studio.agent_watch import Status
from studio.app import Studio
from studio.counters import Sample
from studio.plan_limits import ROOT as HOME
from studio.plan_limits import Report, Window
from studio.studio_ui import (
    BACK,
    DOWN,
    MENU,
    MUSIC,
    NEXT,
    PALETTES,
    PREV,
    RADIO,
    RELEASE,
    RESOURCES,
    SELECT,
    SETTINGS,
    UP,
    Data,
    Launcher,
    Preferences,
    get_data,
)
from tiivoo2.codec import encode


def inputs():
    sensor = Obj(latest=(monotonic(), Sample(12.9, 43.7, None)))
    quota = Report("Codex", time(), (Window(300, 0.2), Window(10080, 100)))
    limits = Obj(
        activity=Obj(latest=(Status("waiting"), Status("done"))),
        codex=quota,
        claude=None,
    )
    return sensor, limits


def native_build():
    return (HOME / ".work" / "ui-build" / "tiivoo_ui.dll").is_file()


class Native(unittest.TestCase):
    def test_custom_colors_are_local_to_each_theme(self):
        ui = Launcher(Preferences(startup=-1))
        d = Data()
        original = ui.image(d).tobytes()
        ui.prefs.colors["0.5"] = "ab4567"
        self.assertNotEqual(original, ui.image(d).tobytes())
        self.assertEqual(ui.prefs.rgb(1), PALETTES[1])
        self.assertEqual(ui.prefs.rgb(0)[15:18], bytes.fromhex("ab4567"))
        with self.assertRaises(ValueError):
            Preferences(colors={"9.0": "junk"}).validate()

    def test_single_remaining_window_and_navigation(self):
        s, l = inputs()
        ui = Launcher(Preferences(view=0))
        l.codex = Report("Codex", time(), (Window(10080, 0),))
        week = ui.image(get_data(s, l)).tobytes()
        l.codex = Report("Codex", time(), (Window(300, 0),))
        self.assertNotEqual(week, ui.image(get_data(s, l)).tobytes())
        self.assertEqual(ui.key(SELECT), 1)
        self.assertEqual(ui.prefs.view, 1)
        self.assertEqual(ui.key(PREV), 1)
        self.assertEqual(ui.prefs.view, 0)
        self.assertTrue(ui.state.opened)

    def test_integration(self):
        s, l = inputs()
        d = get_data(s, l, 7, 0)
        self.assertEqual(list(d.usage), [13, 44, 255])
        self.assertEqual((d.source, d.volume), (7, 0))
        self.assertEqual(list(d.activity), [3, 4])
        self.assertEqual([v.value for v in d.limits], [b">99%", b"0%", b"--", b"--"])
        s.latest = (monotonic() - 4, s.latest[1])
        l.codex = Report("Codex", time() - 480, l.codex.windows)
        d = get_data(s, l)
        self.assertEqual(list(d.usage), [255] * 3)
        self.assertEqual(d.limits[0].value, b"--")
        self.assertEqual(d.volume, 255)

    def test_applet_events(self):
        p = Preferences(startup=-1)
        u = Launcher(p)
        self.assertEqual(u.app, RESOURCES)
        u.key(DOWN)
        self.assertEqual(u.app, RADIO)
        u.key(UP)
        u.key(PREV)
        self.assertEqual(u.app, SETTINGS)
        u.key(SELECT)
        self.assertEqual(u.key(SELECT), 1)
        self.assertEqual(p.theme, 1)
        u.key(NEXT)
        u.key(SELECT)
        self.assertEqual(p.layout, 1)
        u.key(BACK)
        self.assertFalse(u.state.opened)
        for a in (MUSIC, RADIO):
            u.open(a)
            self.assertEqual(u.key(SELECT), RELEASE)
            self.assertFalse(u.state.opened)
        u.open(RESOURCES)
        self.assertEqual(p.view, 1)
        u.key(NEXT)
        self.assertEqual(p.view, 2)
        u.key(MENU)
        u.key(DOWN)
        self.assertEqual(u.app, MUSIC)

    def test_all_layouts_and_compression(self):
        ui = Launcher(Preferences(view=0))
        d = Data()
        d.usage[:] = [0, 99, 100]
        d.source = 7
        d.activity[:] = [2, 3]
        for t in d.limits:
            t.value = b"100%"
        for theme, pal in enumerate(PALETTES):
            self.assertEqual(len(pal), 48)
            for layout in (0, 1):
                for n in range(1, 5):
                    ui.prefs = Preferences(
                        names=["ABCDEFGHI"] * 4,
                        theme=theme,
                        layout=layout,
                        visible=[a < n for a in range(4)],
                        startup=-1,
                    )
                    ui.configure(0)
                    ui.key(MENU)
                    for _ in range(n):
                        self.assertTrue(0 <= ui.state.cursor < n)
                        frame = ui.image(d)
                        self.assertEqual(frame.size, (128, 128))
                        self.assertTrue(max(ui.buffer) < 16)
                        self.assertLess(len(encode(frame)), 1342)
                        ui.key(NEXT)
        ui.prefs = Preferences()
        ui.configure(0)
        for a in range(4):
            ui.open(a)
            for _ in range(3):
                self.assertLessEqual(len(encode(ui.image(d))), 1342)
                ui.key(NEXT)

    def test_settings_roundtrip(self):
        p = Preferences(startup=-1, theme=3, order=[1, 2, 3, 0], knob=True)
        with TemporaryDirectory(dir=HOME / ".work") as folder:
            path = Path(folder) / "studio.json"
            p.save(path)
            self.assertEqual(p, Preferences.load(path))
            for bad in (
                Preferences(order=[0] * 4),
                Preferences(visible=[False] * 4),
                Preferences(names=["BAD NAME LONG"] * 4),
                Preferences(view=3),
                Preferences(visible=[False, True, True, True]),
            ):
                with self.assertRaises(ValueError):
                    bad.save(path)
            self.assertEqual(p, Preferences.load(path))

    def test_editor_and_knob(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory(dir=HOME / ".work") as f:
            path = Path(f) / "studio.json"
            w = Studio(prefs_path=path, inputs=inputs(), home=True)
            w.setAttribute(Qt.WA_DontShowOnScreen)
            w.show()
            self.addCleanup(w.close)
            app.processEvents()
            w.tap(11, 29)
            self.assertTrue(w.ui.state.opened)
            w.tap(11, 29)
            self.assertEqual(w.prefs.view, 2)
            w.rows[0][1].setText("Desk")
            w.rename(0)
            w.rows[0][3].click()
            self.assertEqual(w.prefs.names[0], "Desk")
            self.assertEqual(w.prefs.order, [1, 0, 2, 3])
            self.assertEqual(w.ui.app, 0)
            w.rows[1][0].click()
            self.assertEqual(w.prefs.startup, -1)
            self.assertFalse(w.ui.state.opened)
            w.colors[1].click()
            self.assertEqual(Preferences.load(path).theme, 1)
            # No volume-driven interaction without opt-in, or while on FM.
            w.source = 0
            w.turn(2, monotonic() + 2)
            self.assertEqual(w.ui.app, MUSIC)
            w.knob.click()
            w.source = 1
            w.turn(1, monotonic() + 3)
            self.assertEqual(w.ui.app, MUSIC)
            w.source = 0
            w.turn(1, monotonic() + 4)
            self.assertEqual(w.ui.app, RADIO)
            w.key(BACK)
            self.assertEqual(w.knob_due, 0)
            w.source = 7
            w.turn(1, monotonic() + 5)
            w.link = Mock()
            w.knob_due = monotonic() - 1
            w.link.events.get_nowait.side_effect = Empty
            w.tick()
            self.assertTrue(w.ui.state.opened)
            self.assertEqual(w.ui.app, SETTINGS)
            w.link = None
            w.close()
