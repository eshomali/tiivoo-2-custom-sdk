"""One display writer. Coalesce intermediate samples while a transfer is active."""

import asyncio
from queue import SimpleQueue
from threading import Event, Thread
from time import monotonic

from bleak.exc import BleakError

from tiivoo2 import DisplayError, SourcePaused, connect


class StudioLink:
    def __init__(self, address=None):
        self.address = address
        self.input_trace = None
        self.events = SimpleQueue()
        self.quit = Event()
        self.latest = None
        self.knob = False
        self.volume_page = False
        self.workers = []

    def start(self):
        worker = Thread(target=self._worker, daemon=True, name="Studio display")
        self.workers.append(worker)
        worker.start()

    def stop(self):
        self.quit.set()

    def wait(self, seconds):
        for worker in self.workers:
            worker.join(seconds)

    def emit(self, event, value):
        self.events.put((event, value))

    def publish(self, image, screen):
        self.latest = (monotonic(), image, screen)

    def _worker(self):
        try:
            asyncio.run(self._connect())
        except Exception as exc:  # noqa: BLE001 - surface an unexpected worker exit
            self.emit("error", type(exc).__name__)

    async def _connect(self):
        while not self.quit.is_set():
            self.emit("ble", "Searching")
            try:
                async with connect(
                    self.address, input_trace=self.input_trace
                ) as display:
                    self.emit("ble", "Connected")
                    await self.run_link(display)
            except (
                DisplayError,
                BleakError,
                OSError,
                RuntimeError,
                ValueError,
                EOFError,
            ) as exc:
                self.emit(
                    "ble", str(exc) if isinstance(exc, DisplayError) else "Retrying"
                )
            for _ in range(30):
                if self.quit.is_set():
                    return
                await asyncio.sleep(0.1)

    async def run_link(self, display):
        last = source = level = None
        refresh = volume_due = 0
        while not self.quit.is_set():
            picture = self.latest
            now = monotonic()
            if picture and (picture is not last or now >= refresh):
                _, image, page = picture
                try:
                    receipt = await display.show(image)
                except SourcePaused as paused:
                    if paused.status.source != source:
                        self.emit("source", paused.status.name)
                    source = paused.status.source
                    last = level = None
                    await asyncio.sleep(0.55)
                    continue
                if receipt.status.source != source:
                    source = receipt.status.source
                    level = None
                    self.emit("source", receipt.status.name)
                self.emit("ack", (True, page, monotonic()))
                last = picture
                refresh = monotonic() + 1.5
            if self.quit.is_set():
                return
            if (self.knob or self.volume_page) and monotonic() >= volume_due:
                state = await display.status(volume=True)
                if source != state.source:
                    source = state.source
                    level = last = None
                    self.emit("source", state.name)
                if state.writable and state.volume is not None:
                    self.emit("level", state.volume)
                    if self.knob and level is not None and state.volume != level:
                        self.emit("turn", state.volume - level)
                    level = state.volume
                volume_due = monotonic() + (0.2 if self.knob else 0.7)
            elif not self.knob and not self.volume_page:
                level = None
            await asyncio.sleep(0.012)
