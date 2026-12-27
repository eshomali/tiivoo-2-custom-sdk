"""Windows usage counters. No subprocesses, process names or administrator access."""

import ctypes as ct
import math
from dataclasses import dataclass
from functools import lru_cache
from threading import Event, Thread
from time import monotonic


class PerformanceInfo(ct.Structure):
    _fields_ = (
        [("cb", ct.c_uint32)]
        + [
            (name, ct.c_size_t)
            for name in (
                "CommitTotal",
                "CommitLimit",
                "CommitPeak",
                "PhysicalTotal",
                "PhysicalAvailable",
                "SystemCache",
                "KernelTotal",
                "KernelPaged",
                "KernelNonpaged",
                "PageSize",
            )
        ]
        + [
            (name, ct.c_uint32)
            for name in ("HandleCount", "ProcessCount", "ThreadCount")
        ]
    )


@lru_cache
def _get_info():
    call = ct.WinDLL("psapi.dll", use_last_error=True).GetPerformanceInfo
    call.argtypes = [ct.POINTER(PerformanceInfo), ct.c_uint32]
    call.restype = ct.c_int
    return call


D = ct.c_uint32
H = ct.c_void_p
PTR = ct.POINTER
OK = (0, 1)
MORE = 0x800007D2
PERIOD = 0.20


@dataclass(frozen=True)
class Sample:
    cpu: float | None
    ram: float | None
    gpu: float | None
    total: float = 0.0
    used: float = 0.0

    @property
    def values(self):
        return self.cpu, self.ram, self.gpu


def percent(value):
    if value is None or not math.isfinite(value):
        return None
    return min(100.0, max(0.0, value))


class Cpu:
    def __init__(self):
        self.prev = None
        self.timer = ct.WinDLL("kernel32.dll", use_last_error=True).GetSystemTimes
        self.timer.argtypes = [PTR(ct.c_uint64)] * 3
        self.timer.restype = ct.c_int
        self.read()

    def read(self):
        idle, kernel, user = ct.c_uint64(), ct.c_uint64(), ct.c_uint64()
        if not self.timer(ct.byref(idle), ct.byref(kernel), ct.byref(user)):
            self.prev = None
            return None
        return self.delta(idle.value, kernel.value, user.value)

    def delta(self, idle, kernel, user):
        old = self.prev
        total = kernel + user
        self.prev = idle, total
        if old is None or total <= old[1] or idle < old[0]:
            return None
        return percent(100.0 * (1.0 - (idle - old[0]) / (total - old[1])))


def memory():
    data = PerformanceInfo()
    data.cb = ct.sizeof(data)
    if (
        not _get_info()(ct.byref(data), data.cb)
        or not data.PhysicalTotal
        or data.PhysicalAvailable > data.PhysicalTotal
    ):
        return None, 0.0, 0.0
    taken = data.PhysicalTotal - data.PhysicalAvailable
    return (
        100 * taken / data.PhysicalTotal,
        data.PhysicalTotal * data.PageSize / 2**30,
        taken * data.PageSize / 2**30,
    )


def busiest(rows):
    # Sum clients only within the same physical adapter + node. Simultaneously
    # running 3D, copy, decode etc. must never be added to one another.
    engines = {}
    for instance, value in rows:
        if not instance or not math.isfinite(value) or value < 0:
            continue
        _, sep, rest = instance.partition("_luid_")
        if not sep:
            continue
        domain, sep, _ = rest.partition("_engtype_")
        if not sep or "_eng_" not in domain:
            continue
        engines[domain] = engines.get(domain, 0.0) + value
    return percent(max(engines.values(), default=None))


class Value(ct.Structure):
    _fields_ = [("status", D), ("value", ct.c_double)]


class Item(ct.Structure):
    _fields_ = [("name", ct.c_wchar_p), ("fmt", Value)]


def bind(dll, name, *args):
    call = getattr(dll, name)
    call.argtypes = list(args)
    call.restype = D
    return call


class EngineCounters:
    name = "Windows GPU engines"

    def __init__(self):
        dll = ct.WinDLL("pdh.dll")
        self.query = H()
        self.counter = H()
        self.end = bind(dll, "PdhCloseQuery", H)
        self.collect = bind(dll, "PdhCollectQueryData", H)
        self.array = bind(dll, "PdhGetFormattedCounterArrayW", H, D, PTR(D), PTR(D), H)
        begin = bind(dll, "PdhOpenQueryW", ct.c_wchar_p, ct.c_size_t, PTR(H))
        add = bind(dll, "PdhAddEnglishCounterW", H, ct.c_wchar_p, ct.c_size_t, PTR(H))
        if begin(None, 0, ct.byref(self.query)):
            raise OSError("Cannot open Windows counters")
        if add(
            self.query,
            r"\GPU Engine(*)\Utilization Percentage",
            0,
            ct.byref(self.counter),
        ) or self.collect(self.query):
            self.close()
            raise OSError("Windows GPU counters unavailable")
        self.buf = None

    def read(self):
        if self.collect(self.query):
            return None
        count = D()
        for _ in range(3):
            n = D(ct.sizeof(self.buf) if self.buf is not None else 0)
            status = self.array(
                self.counter, 0x200, ct.byref(n), ct.byref(count), self.buf
            )
            if status == MORE:
                if self.buf is not None:
                    self.buf = None
                    continue
                if n.value == 0 or n.value > 64 * 1024 * 1024:
                    return None
                self.buf = ct.create_string_buffer(n.value + 16384)
                continue
            if status or not count.value or self.buf is None:
                return None
            if count.value * ct.sizeof(Item) > ct.sizeof(self.buf):
                return None
            samples = (Item * count.value).from_buffer(self.buf)
            return busiest((r.name, r.fmt.value) for r in samples if r.fmt.status in OK)
        return None

    def close(self):
        if self.query:
            self.end(self.query)
            self.query = None


class Sampler:
    """Sample off the UI and BLE threads. Publish only the newest complete snapshot."""

    def __init__(self):
        self.halt = Event()
        self.latest = None
        self.worker = Thread(target=self._run, daemon=True, name="PC usage")

    def start(self):
        self.worker.start()

    def stop(self):
        self.halt.set()
        if self.worker.is_alive():
            self.worker.join(timeout=1)

    def _run(self):
        gpu = None
        retry = 0.0
        failures = 0
        cpu = Cpu()
        next_due = monotonic()
        try:
            while not self.halt.is_set():
                now = monotonic()
                graphics = None
                if not gpu and now >= retry:
                    try:
                        gpu = EngineCounters()
                    except (OSError, AttributeError):
                        retry = now + 10
                elif gpu:
                    try:
                        graphics = gpu.read()
                    except (OSError, ValueError):
                        graphics = None
                    failures = 0 if graphics is not None else failures + 1
                    if failures >= 5:
                        gpu.close()
                        gpu = None
                        failures = 0
                        retry = now + 3
                ram, total, used = memory()
                load = cpu.read()
                stamp = monotonic()
                if self.latest and stamp - self.latest[0] > 2.0:
                    # Discard the interval spent asleep and re-prime the counters.
                    load = graphics = None
                self.latest = (stamp, Sample(load, ram, graphics, total, used))
                next_due += PERIOD
                if next_due <= stamp:
                    next_due = stamp + PERIOD
                self.halt.wait(next_due - stamp)
        finally:
            if gpu:
                gpu.close()
