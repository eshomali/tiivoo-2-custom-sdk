"""The observer must pass display traffic through without exposing its contents."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock

from test_sdk import reply

from tiivoo2.codec import READY, RX
from tiivoo2.input_trace import AUX, PARAMETERS, STATUS, InputTrace


class NotificationObservation(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.trace = InputTrace(self.folder)
        self.client = Mock()
        self.client.start_notify = AsyncMock()
        self.client.read_gatt_char = AsyncMock(return_value=b"private settings")

    async def test_both_channels_independent_of_display(self):
        callback = Mock()
        await self.trace.subscribe(self.client, callback)
        self.client.read_gatt_char.assert_awaited_once_with(PARAMETERS)
        self.client.write_gatt_char.assert_not_called()
        (primary, rx), (secondary, aux) = (
            item.args for item in self.client.start_notify.await_args_list
        )
        self.assertEqual((primary, secondary), (RX, AUX))
        data = reply(READY) + reply(STATUS) + reply(b"\x04\xf7\x55private data")
        rx(RX, data[:5])
        aux(AUX, b"private contents")
        rx(RX, data[5:])
        self.assertEqual(
            [c.args[1] for c in callback.call_args_list], [data[:5], data[5:]]
        )
        self.assertEqual(self.trace.counts["frame"], 1)
        self.assertEqual(self.trace.counts["ready"], 1)
        self.assertEqual(self.trace.counts["AUX-v1"], 1)
        self.assertEqual(self.trace.counts["RX-v2"], 1)
        self.trace.usb(bytes([16, 0]))
        log = self.trace.path.read_text(encoding="utf-8")
        self.assertIn("USB 10 00", log)
        self.assertIn("04/f7", log)
        self.assertNotIn("private", log)
        self.assertNotIn("unparsed", log)

    async def test_optional_reads_and_auxiliary_failure_leave_display_active(self):
        self.client.read_gatt_char.side_effect = OSError()
        self.client.start_notify.side_effect = (None, OSError())
        callback = Mock()
        await self.trace.subscribe(self.client, callback)
        receive = self.client.start_notify.await_args_list[0].args[1]
        self.trace.until = 0
        log = self.trace.path.read_bytes()
        receive(RX, reply(READY))
        self.trace.usb(b"\x20\x00")
        callback.assert_called_once_with(RX, reply(READY))
        self.assertEqual(self.trace.path.read_bytes(), log)

    def test_unwritable_directory_cannot_interrupt_notifications(self):
        observer = InputTrace(self.folder / "missing")
        callback = Mock()
        observer.observe("RX", callback)(RX, reply(READY))
        callback.assert_called_once()
        self.assertEqual(observer.capacity, 0)
