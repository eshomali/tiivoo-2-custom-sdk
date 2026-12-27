"""Opt-in HID input from a Pico adapter or the speaker's USB audio interface."""

from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic

import hid

from .key_board import BUTTONS

# CircuitPython's Raspberry Pi Pico build. Do not claim other Pico interfaces.
PICO_VID, PICO_PID = 0x239A, 0x80F4
PAGE, USAGE = 0xFF31, 0x74


def matching_paths():
    return [
        d["path"]
        for d in hid.enumerate(PICO_VID, PICO_PID)
        if d.get("vendor_id") == PICO_VID
        and d.get("product_id") == PICO_PID
        and d.get("usage_page") == PAGE
        and d.get("usage") == USAGE
        and d.get("path")
    ]


class Decoder:
    """Report ID + 'T2' + version + press sequence + one-hot value + complement."""

    def __init__(self):
        self.last = None

    def decode(self, packet):
        raw = bytes(packet)
        if len(raw) != 7 or raw[:4] != b"\x07T2\x01":
            return None
        seq, mask, check = raw[4:]
        if seq == self.last or mask ^ check != 0xFF or mask not in BUTTONS:
            return None
        self.last = seq
        return BUTTONS[mask]


class DirectControls:
    """Read the dedicated HID collection without blocking the UI or BLE worker."""

    usb_tracks = False
    label = "adapter"
    decoder_type = Decoder

    @staticmethod
    def paths():
        return matching_paths()

    def __init__(self):
        self.done = Event()
        self.events = Queue(maxsize=16)
        self.status = f"Looking for {self.label}"
        self.session = None
        self.worker = Thread(target=self._run, daemon=True, name="Studio switches")

    def start(self):
        self.worker.start()

    def stop(self):
        self.done.set()
        self.session = None
        if self.worker.is_alive():
            self.worker.join(1.0)

    def pending(self):
        for _ in range(self.events.maxsize):
            try:
                session, stamp, action = self.events.get_nowait()
            except Empty:
                return
            if self.session is session and 0 <= monotonic() - stamp < 0.4:
                yield action

    def _capture(self, path):
        device = hid.device()
        device.open_path(path)
        try:
            decoder = self.decoder_type()
            self.status = f"{self.label.capitalize()} connected"
            session = self.session = object()
            check_at = monotonic() + 2
            while not self.done.is_set():
                packet = device.read(64, 100)
                if monotonic() >= check_at:
                    if self.paths() != [path]:
                        break
                    check_at = monotonic() + 2
                if packet:
                    action = decoder.decode(packet)
                    if action:
                        try:
                            self.events.put_nowait((session, monotonic(), action))
                        except Full:
                            # A blocked UI must never receive a delayed burst of presses.
                            return
        finally:
            self.session = None
            device.close()

    def _run(self):
        while not self.done.is_set():
            try:
                paths = self.paths()
                if len(paths) == 1:
                    self._capture(paths[0])
                    self.status = f"{self.label.capitalize()} disconnected"
                else:
                    self.status = (
                        f"Multiple {self.label}s"
                        if paths
                        else f"Waiting for {self.label}"
                    )
            except (OSError, ValueError, RuntimeError):
                self.status = f"Reconnecting {self.label}"
            self.done.wait(1)


class TrackDecoder:
    """A horizontal nudge and a knob shortcut can look identical over USB."""

    def __init__(self, trace=None):
        self.released = True
        self.trace = trace

    def decode(self, packet):
        from .speaker_usb import NEXT, PREVIOUS, report_bytes

        data = report_bytes(packet)
        if self.trace is not None:
            self.trace.usb(data)
        if data == b"\x00\x00":
            self.released = True
            return None
        previous, self.released = self.released, False
        if previous:
            return {PREVIOUS: "left", NEXT: "right"}.get(data)
        return None


class UsbTrackControls(DirectControls):
    """Only accept track edges from the matching speaker media interface."""

    usb_tracks = True
    label = "speaker"

    def __init__(self, trace=None):
        self.trace = trace
        super().__init__()

    def decoder_type(self):
        return TrackDecoder(self.trace)

    @staticmethod
    def paths():
        from .speaker_usb import media_paths

        return media_paths()


if __name__ == "__main__":
    # Optional isolated bench test. Never contacts the speaker.
    reader = DirectControls()
    reader.start()
    status = None
    try:
        while not reader.done.wait(0.03):
            if status != reader.status:
                status = reader.status
                print(status, flush=True)
            for action in reader.pending():
                print(action, flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        reader.stop()
