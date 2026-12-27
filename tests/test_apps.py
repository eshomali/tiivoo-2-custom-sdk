"""Run the draw loop against an in-memory sink. No Bluetooth."""

import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from tiivoo2.apps import publish, run


class AppTests(unittest.IsolatedAsyncioTestCase):
    def test_atomic_export(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "frame.png"
            for color in ((0, 15, 0), (5, 130, 240)):
                publish(target, Image.new("RGB", (128, 128), color))
                with Image.open(target) as view:
                    self.assertEqual(view.getpixel((0, 0)), color)
            with self.assertRaises(ValueError):
                publish(target, Image.new("RGB", (64, 64)))
            self.assertEqual(list(Path(tmp).iterdir()), [target])

    async def test_slow_link_does_not_queue_frames(self):
        ticks = [0.0]
        observed = []

        class Sink:
            async def show(self, value):
                observed.append(value)
                ticks[0] += 0.41

        @asynccontextmanager
        async def connect(address):
            self.assertEqual(address, "test")
            yield Sink()

        with (
            patch("tiivoo2.apps.connect", connect),
            patch("tiivoo2.apps.monotonic", side_effect=lambda: ticks[0]),
        ):
            count = await run(lambda t: round(t, 2), address="test", duration=1, fps=10)
        self.assertEqual(count, 3)
        self.assertEqual(observed, [0, 0.41, 0.82])

    async def test_reject_bad_clock_before_scanning(self):
        for value in [0, -1, 11, float("nan")]:
            with self.assertRaises(ValueError):
                await run(lambda t: None, fps=value)
