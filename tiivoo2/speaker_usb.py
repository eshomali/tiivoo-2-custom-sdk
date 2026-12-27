"""Bounded, read-only observation of the tested USB audio media collection.

The USB identifiers are shared by some JieLi devices. This diagnostic cannot
attest device identity and never generates Studio input, even for a match.
"""

from math import ceil
from threading import Event, Thread
from time import monotonic
from typing import NamedTuple

import hid

VID, PID = 0x4C4A, 0x4E55


def media_paths():
    return [
        d["path"]
        for d in hid.enumerate(VID, PID)
        if d.get("vendor_id") == VID
        and d.get("product_id") == PID
        and d.get("usage_page") == 0x0C
        and d.get("usage") == 1
        and d.get("interface_number") == 4
        and d.get("path")
    ]


class Observation(NamedTuple):
    status: str
    reports: int = 0
    last_nonzero: bytes = b""


class MediaMonitor(Thread):
    """Keep counts and the last nonzero media report only. No files or hooks."""

    def __init__(self):
        super().__init__(daemon=True, name="Tiivoo USB observation")
        self.done = Event()
        self.latest = Observation("Looking for USB audio")

    def stop(self):
        self.done.set()

    def run(self):
        try:
            paths = media_paths()
            if len(paths) != 1:
                self.latest = Observation(
                    "Multiple USB matches" if paths else "USB audio not found"
                )
                return
            device = hid.device()
            device.open_path(paths[0])
            try:
                self.observe(device)
            finally:
                device.close()
        except (OSError, RuntimeError, ValueError):
            self.latest = self.latest._replace(status="USB unavailable")

    def observe(self, device):
        end = monotonic() + 30
        count, last = 0, b""
        while not self.done.is_set() and (left := end - monotonic()) > 0:
            self.latest = Observation(f"Listening · {ceil(left)} s", count, last)
            data = bytes(device.read(64, 100))
            if not data:
                continue
            if len(data) != 2:
                self.latest = Observation("Unexpected report size", count, last)
                return
            count += 1
            if any(data):
                last = data
        status = "Stopped" if self.done.is_set() else "Finished"
        self.latest = Observation(status, count, last)
