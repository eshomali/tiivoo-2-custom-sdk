"""One Bluetooth LE connection. Every transfer checks the reported source first."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from struct import pack

from bleak import BleakClient, BleakScanner
from PIL import Image

from .codec import MEDIA, NAME, READY, RX, SERVICE, SOURCES, TX, _frame, encode, replies

SCREEN_STATUS = bytes.fromhex("04 bd 55 13 01 14 00")
LIVE_SOURCES = (0, 7)


class DisplayError(RuntimeError):
    """Selection, service or transfer failure. Reopen after a failed transfer."""


@dataclass(frozen=True)
class Status:
    source: int
    volume: int | None = None

    @property
    def name(self) -> str:
        return SOURCES.get(self.source, f"Mode {self.source}")

    @property
    def writable(self) -> bool:
        return self.source in LIVE_SOURCES


@dataclass(frozen=True)
class Receipt:
    status: Status
    size: int
    chunks: int
    resends: int


async def discover(timeout: float = 5.0) -> list:
    """Return exact advertised name matches only. Never select the first of many."""
    if not 0 < timeout <= 60:
        raise ValueError("Scan timeout must be in (0, 60]")
    seen = await BleakScanner.discover(timeout=timeout, return_adv=True)
    return [dev for dev, ad in seen.values() if (ad.local_name or dev.name) == NAME]


def _choose(devices, address):
    if address is not None:
        devices = [
            dev for dev in devices if dev.address.casefold() == address.casefold()
        ]
    if not devices:
        raise DisplayError("Tiivoo-2 not found")
    if len(devices) != 1:
        raise DisplayError("Multiple Tiivoo-2 devices. Specify the address from scan.")
    return devices[0]


@contextmanager
def _single_writer():
    """One process on Windows per local user across SDK and public Studio builds."""
    if os.name != "nt":
        yield
        return
    import msvcrt

    path = Path(os.environ["LOCALAPPDATA"]) / "TiivooStudio" / "display.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise DisplayError(
                "Close the other Tiivoo display connection first"
            ) from exc
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


class Display:
    """Use connect() to obtain a session. Calls are serialized inside a session."""

    def __init__(self, client):
        self._client = client
        self._lock = asyncio.Lock()
        self._buf = bytearray()
        self._pending = None
        self._direction = None
        self._media = asyncio.Queue(maxsize=64)
        self._phase = None
        self._failed = False

    def _notify(self, _ch, data):
        self._buf.extend(data)
        for msg in replies(self._buf):
            if len(msg) == 4 and msg[:3] == self._direction:
                if self._pending is not None and not self._pending.done():
                    self._pending.set_result(msg[3])
            elif self._phase and not self._media.full():
                if msg == SCREEN_STATUS and self._phase == "last":
                    self._media.put_nowait(None)
                elif msg.startswith(MEDIA):
                    self._media.put_nowait(msg)

    async def _send(self, body):
        if self._failed:
            raise DisplayError("Reopen the display after an interrupted transfer")
        packet = _frame(body)
        tx = self._client.services.get_characteristic(TX)
        limit = min(138, tx.max_write_without_response_size)
        if limit <= 0:
            raise DisplayError("No writable display characteristic")
        for i in range(0, len(packet), limit):
            await self._client.write_gatt_char(
                tx, packet[i : i + limit], response=False
            )

    async def _read(self, code):
        self._direction = bytes((4, code, 0x55))
        self._pending = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(2):
                await self._send(bytes((code,)))
                return await self._pending
        finally:
            self._pending = None
            self._direction = None

    async def status(self, *, volume=False) -> Status:
        """Query source and optionally the raw volume level without changing either."""
        async with self._lock:
            return Status(
                await self._read(0x13), await self._read(0x09) if volume else None
            )

    async def show(self, image: Image.Image) -> Receipt:
        """Send a temporary 128 x 128 image. Refuse other sources or missing replies."""
        raw = encode(image)
        async with self._lock:
            status = Status(await self._read(0x13))
            if not status.writable:
                raise SourcePaused(status)
            try:
                async with asyncio.timeout(8):
                    return await self._upload(raw, status)
            except BaseException:
                self._failed = True
                raise
            finally:
                self._phase = None

    async def _upload(self, raw, status):
        size = pack("<I", len(raw))
        chunks = (len(raw) + 255) // 256
        self._media = asyncio.Queue(maxsize=64)
        self._phase = "start"
        await self._send(b"\x8b\x00" + size)
        if await asyncio.wait_for(self._media.get(), 2) != READY:
            raise DisplayError("Display declined the frame")

        async def send_chunk(i):
            await self._send(
                b"\x8b\x01" + size + pack("<H", i) + raw[256 * i : 256 * (i + 1)]
            )

        for i in range(chunks):
            self._phase = "last" if i == chunks - 1 else "data"
            await send_chunk(i)
        for count in range(chunks + 1):
            response = await asyncio.wait_for(self._media.get(), 0.85)
            if response is None:
                return Receipt(status, len(raw), chunks, count)
            if len(response) != 6 or response[3] != 1:
                raise DisplayError("Unexpected transfer reply")
            index = int.from_bytes(response[4:6], "little")
            if index >= chunks or count == chunks:
                raise DisplayError("Unexpected chunk request or retry limit")
            await send_chunk(index)
        raise DisplayError("Missing screen status")


class SourcePaused(DisplayError):
    """The source is FM, card playback, line in or an unknown mode."""

    def __init__(self, status: Status):
        self.status = status
        super().__init__(f"Display paused for {status.name}")


@asynccontextmanager
async def connect(
    address: str | None = None, *, timeout: float = 5.0, input_trace=None
) -> AsyncIterator[Display]:
    """Open exactly one matching Tiivoo-2, subscribe and disconnect on exit."""
    with _single_writer():
        dev = _choose(await discover(timeout), address)
        async with BleakClient(dev, timeout=12, pair=False) as client:
            service = client.services.get_service(SERVICE)
            if not service or not all(service.get_characteristic(k) for k in (TX, RX)):
                raise DisplayError("Unexpected Bluetooth service profile")
            display = Display(client)
            if input_trace is None:
                await client.start_notify(RX, display._notify)
            else:
                await input_trace.subscribe(client, display._notify)
            try:
                yield display
            finally:
                display._failed = True
