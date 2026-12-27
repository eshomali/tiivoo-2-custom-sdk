"""Opt-in observations on the existing display connection. No extra writer."""

import asyncio
from collections import Counter
from datetime import datetime
from pathlib import Path
from time import monotonic

from bleak.exc import BleakError

from .codec import READY, RX, SERVICE, replies

AUX = "49535343-aca3-481c-91ec-d85e28a60318"
PARAMETERS = "49535343-6daa-4d02-abf6-19569aca69fe"
STATUS = bytes.fromhex("04 bd 55 13 01 14 00")


class InputTrace:
    """Only store timings, known report types and per-run variant numbers."""

    def __init__(self, folder):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        self.path = Path(folder) / f"input-{stamp}.log"
        self.until = monotonic() + 900
        self.next_summary = 0
        self.capacity = 4096
        self.variants = {}
        self.counts = Counter()
        self.note("Started 15 minute input observation")

    def note(self, line):
        if monotonic() >= self.until or self.capacity <= 0:
            return
        self.capacity -= 1
        try:
            with self.path.open("a", encoding="utf-8") as stream:
                print(
                    datetime.now().isoformat(timespec="milliseconds"), line, file=stream
                )
        except OSError:
            self.capacity = 0

    def usb(self, data):
        if data is not None and len(data) == 2:
            self.note("USB " + data.hex(" "))

    def record(self, channel, packet, parsed):
        if monotonic() >= self.until or self.capacity <= 0:
            return
        if channel == "RX" and parsed:
            if packet == READY:
                kind = "ready"
            elif packet == STATUS:
                kind = "frame"
            elif packet[:3] == b"\x04\x13\x55" and len(packet) == 4:
                kind = "source-" + str(packet[3])
            else:
                kind = ""
            if kind:
                self.counts[kind] += 1
                self.summary()
                return
        # Never log addresses, device identifiers, private payloads or pixels.
        code = (
            f"04/{packet[1]:02x}"
            if parsed and len(packet) >= 3 and packet[0] == 4
            else "other"
        )
        token = hash(bytes(packet))
        if token not in self.variants and len(self.variants) < 128:
            self.variants[token] = len(self.variants) + 1
            self.note(
                f"{channel} {code} {len(packet)} B variant {self.variants[token]}"
            )
        self.counts[f"{channel}-v{self.variants.get(token, 'other')}"] += 1
        # Keep times for nonperiodic events even if their value repeats.
        if code != "04/f7":
            self.note(f"{channel} {code} v{self.variants.get(token, 'other')}")
        self.summary()

    def summary(self):
        now = monotonic()
        if now >= self.next_summary:
            self.next_summary = now + 3
            self.note("Totals " + " ".join(f"{k}={n}" for k, n in self.counts.items()))

    def observe(self, channel, callback=None):
        buf = bytearray()

        def receive(ch, data):
            if callback:
                callback(ch, data)
            if self.capacity <= 0 or monotonic() >= self.until:
                return
            # Parse independently so logging can never consume a display reply.
            if channel == "AUX" or not buf and data[:1] != b"\x01":
                self.record(channel, data, False)
                return
            initial = len(buf)
            buf.extend(data)
            parsed = 0
            for packet in replies(buf):
                parsed += len(packet) + 6
                self.record(channel, packet, True)
            if initial + len(data) != parsed + len(buf):
                self.record("unparsed", data, False)

        return receive

    async def subscribe(self, client, callback):
        await client.start_notify(RX, self.observe("RX", callback))
        self.note("Primary display notifications active")
        service = client.services.get_service(SERVICE)
        if service and service.get_characteristic(PARAMETERS):
            try:
                value = await asyncio.wait_for(client.read_gatt_char(PARAMETERS), 0.8)
                self.note(f"Connection parameter characteristic length={len(value)}")
            except (BleakError, OSError, ValueError, RuntimeError, TimeoutError):
                self.note("Parameter read unavailable")
        if not service or not service.get_characteristic(AUX):
            self.note("No auxiliary characteristic")
            return
        try:
            await client.start_notify(AUX, self.observe("AUX"))
            self.note("Auxiliary notifications active")
        except (BleakError, OSError, ValueError, RuntimeError, TimeoutError):
            self.note("Auxiliary notifications unavailable")
