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
PREVIOUS, NEXT = b"\x20\x00", b"\x10\x00"
MEDIA_REPORTS = {
    b"\x00\x00": "Release",
    b"\x01\x00": "Volume up",
    b"\x02\x00": "Volume down",
    b"\x04\x00": "Mute",
    b"\x08\x00": "Play/pause",
    NEXT: "Next track",
    PREVIOUS: "Previous track",
}


def report_bytes(data):
    """Accept the observed two-byte bitmap, optionally prefixed by report ID 0."""
    packet = bytes(data)
    if len(packet) == 3 and packet[0] == 0:
        packet = packet[1:]
    return packet if len(packet) == 2 else None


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

    def __init__(self, *, seconds=30, on_report=None):
        super().__init__(daemon=True, name="Tiivoo USB observation")
        if not 1 <= seconds <= 900:
            raise ValueError("Choose a duration between 1 and 900 seconds")
        self.seconds = seconds
        self.on_report = on_report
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
        end = monotonic() + self.seconds
        count, last = 0, b""
        while not self.done.is_set() and (left := end - monotonic()) > 0:
            self.latest = Observation(f"Listening · {ceil(left)} s", count, last)
            raw = device.read(64, 100)
            if not raw:
                continue
            data = report_bytes(raw)
            if data is None:
                self.latest = Observation("Unexpected report size", count, last)
                return
            count += 1
            if self.on_report is not None:
                self.on_report(data)
            if any(data):
                last = data
        status = "Stopped" if self.done.is_set() else "Finished"
        self.latest = Observation(status, count, last)


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Watch the matching USB media interface alongside a live Tiivoo display."
    )
    parser.add_argument("--seconds", type=int, default=90)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 900:
        parser.error("Choose 1 to 900 seconds")
    start = monotonic()

    def show(packet):
        name = MEDIA_REPORTS.get(packet, "Other bitmap")
        print(f"{monotonic() - start:8.3f} s   {packet.hex(' ')}   {name}", flush=True)

    monitor = MediaMonitor(seconds=args.seconds, on_report=show)
    monitor.start()
    try:
        while monitor.is_alive() and monitor.latest.status.startswith("Looking"):
            monitor.join(0.05)
        if monitor.is_alive():
            print(
                "Listening to USB media reports. No navigation is enabled.", flush=True
            )
            while monitor.is_alive():
                monitor.join(0.2)
    except KeyboardInterrupt:
        monitor.stop()
        monitor.join(1)
    print(f"{monitor.latest.status} · {monitor.latest.reports} reports")
    return 0 if monitor.latest.status in ("Finished", "Stopped") else 1


if __name__ == "__main__":
    raise SystemExit(main())
