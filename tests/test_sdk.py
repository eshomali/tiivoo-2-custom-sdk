"""Offline, deterministic fake GATT peripheral exercising the whole transport."""

import unittest
from struct import pack
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import zstandard
from PIL import Image

from tiivoo2 import Display, DisplayError, SourcePaused, connect, encode, fit
from tiivoo2.codec import NAME, READY, RX, SERVICE, TX, _frame, replies
from tiivoo2.display import SCREEN_STATUS


def reply(body):
    data = pack("<H", len(body) + 2) + body
    return b"\x01" + data + pack("<HB", sum(data) & 65535, 2)


class Fake:
    def __init__(self, source=7):
        self.source = source
        self.services = self
        self.max_write_without_response_size = 20
        self.tx = bytearray()
        self.requests = []
        self.end = [SCREEN_STATUS]
        self.start = READY
        self.session = Display(self)
        self.notify = self.session._notify
        self.closed = False
        self.devices = {}

    def get_service(self, k):
        return self if k == SERVICE else None

    def get_characteristic(self, k):
        return self if k in (TX, RX) else None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.closed = True

    async def start_notify(self, ch, cb):
        assert ch == RX
        self.notify = cb

    async def write_gatt_char(self, char, data, response):
        assert (
            not response
            and char is self
            and len(data) <= self.max_write_without_response_size
        )
        self.tx.extend(data)
        if (
            len(self.tx) < 7
            or len(self.tx) < int.from_bytes(self.tx[4:6], "little") + 7
        ):
            return
        body = bytes(self.tx[7:-3])
        assert bytes(self.tx) == _frame(body)
        self.tx.clear()
        self.requests.append(body)
        if body == b"\x13":
            answer = bytes((4, 19, 85, self.source))
        elif body == b"\x09":
            answer = b"\x04\x09\x55\x0a"
        elif body.startswith(b"\x8b\x00"):
            answer = self.start
        else:
            assert body.startswith(b"\x8b\x01")
            offset = int.from_bytes(body[6:8], "little") * 256
            size = int.from_bytes(body[2:6], "little")
            if offset + len(body[8:]) < size and not getattr(self, "sent", False):
                return
            self.sent = True
            if not self.end:
                return
            answer = self.end.pop(0)
        pkt = reply(answer)
        self.notify(None, pkt[:2])
        self.notify(None, pkt[2:])


class CodecTest(unittest.TestCase):
    def test_size_and_roundtrip(self):
        image = fit(Image.new("RGB", (200, 100), "orange"))
        self.assertEqual(image.size, (128, 128))
        self.assertNotEqual(image.getpixel((0, 0)), image.getpixel((64, 64)))
        data = encode(image)
        self.assertEqual(
            zstandard.ZstdDecompressor().decompress(data[10:]), image.tobytes()
        )
        with self.assertRaises(ValueError):
            encode(Image.new("RGB", (64, 64)))
        with self.assertRaises(ValueError):
            fit(image, colors=257)
        with self.assertRaises(ValueError):
            _frame(b"\x71\x01")

    def test_notify_fragmentation_and_corruption(self):
        valid = reply(READY)
        buf = bytearray(b"noise" + valid[:-1] + b"\xff" + valid + valid[:2])
        self.assertEqual(list(replies(buf)), [READY])
        buf.extend(valid[2:] + valid)
        self.assertEqual(list(replies(buf)), [READY, READY])


class SessionTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.image = Image.new("RGB", (128, 128), "navy")

    async def test_mode_guards_and_reads(self):
        for mode in (1, 2, 3, 255):
            fake = Fake(mode)
            with self.assertRaises(SourcePaused):
                await fake.session.show(self.image)
            self.assertEqual(fake.requests, [b"\x13"])
            state = await fake.session.status(volume=True)
            self.assertEqual(state.volume, 10)
            self.assertFalse(state.writable)

    async def test_ack_and_new_mode(self):
        for mode in (0, 7):
            f = Fake(mode)
            receipt = await f.session.show(self.image)
            self.assertEqual(receipt.size, len(encode(self.image)))
            self.assertEqual(receipt.resends, 0)
            f.source = 1
            with self.assertRaises(SourcePaused):
                await f.session.show(self.image)

    async def test_multiple_chunks_and_resend(self):
        f = Fake()
        f.end.insert(0, b"\x04\x8b\x55\x01\x00\x00")
        image = Image.effect_noise((128, 128), 60).convert("RGB")
        ack = await f.session.show(image)
        self.assertGreater(ack.chunks, 1)
        self.assertEqual(ack.resends, 1)
        self.assertEqual(f.requests[2], f.requests[-1])

    async def test_missing_ack_never_claims_success(self):
        f = Fake()
        f.end = []
        with self.assertRaises(TimeoutError):
            await f.session.show(self.image)
        with self.assertRaises(DisplayError):
            await f.session.status()

    async def test_declined_or_bad_resend(self):
        f = Fake()
        f.start = b"\x04\x8b\x55\x00\x00"
        with self.assertRaises(DisplayError):
            await f.session.show(self.image)
        f = Fake()
        f.end = [b"\x04\x8b\x55\x01\xff\xff"]
        with self.assertRaises(DisplayError):
            await f.session.show(self.image)

    async def test_selection_and_close(self):
        devs = {
            a: (Obj(name=NAME, address=a), Obj(local_name=None)) for a in ("A", "B")
        }
        f = Fake()
        with (
            patch(
                "tiivoo2.display.BleakScanner.discover", AsyncMock(return_value=devs)
            ),
            patch("tiivoo2.display.BleakClient", return_value=f) as ctor,
        ):
            with self.assertRaises(DisplayError):
                async with connect():
                    self.fail()
            ctor.assert_not_called()
            async with connect("b") as device:
                self.assertTrue((await device.status()).writable)
            self.assertTrue(f.closed)
            with self.assertRaises(DisplayError):
                await device.status()
