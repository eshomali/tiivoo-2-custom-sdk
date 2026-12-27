"""Native C screen model and Windows bindings for Tiivoo Studio."""

import ctypes as ct
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from time import monotonic, time

from PIL import Image

from .counters import percent
from .plan_limits import FIVE_HOURS, HOME, ROOT, WEEK


def remaining(value):
    if 0 < value < 1:
        return "<1%"
    if 99 < value < 100:
        return ">99%"
    return f"{int(value + 0.5)}%"


PREFS = HOME / "studio.json"
CONTROL_STANDARD, CONTROL_ADAPTER = 0, 2
LABELS = ("Resources", "Music", "Radio", "Settings")
THEMES = ("Mint", "Sunset", "Glacier", "Orchid", "Citrus")
VIEWS = ("PC + agents", "PC only", "Agents only")
BASE = (
    "09131B 192935 334758 F4F9FD A2B8C9 65E7BD 69C7F7 FFCE68 FF8265 B3A0FA "
    "293A49 0B1420 A9E873 08221F 405569 04090D"
)
SWATCHES = (
    BASE,
    (
        "200F1B 39212D 623951 FFF5EB E2B4B9 FF9774 F7C883 FFCC68 F98CA9 D6AAF9 "
        "553446 190C15 F2D991 351621 664156 0A0609"
    ),
    (
        "06162A 112F50 244766 F4FAFF A3C7E8 73D3FF 80DFC7 FFCE72 FF9D82 C0A7FF "
        "1E4364 0C1C2A 9BE4C2 08223F 44678C 04070A"
    ),
    (
        "130E25 2C2145 433856 F7F1FF C0ADD6 C1A2FF 70E3DC FCD076 FF90B2 9AB9FF "
        "41375E 19122B B7E684 1E123B 504568 09070E"
    ),
    (
        "10170F 273222 455837 F5F8E8 B0C2A2 D1F36F 79D6C8 FFC863 FF9781 C2A8FF "
        "3B4A30 12190A 9BDE64 16250E 4F6347 060904"
    ),
)
PALETTES = tuple(bytes.fromhex(s) for s in SWATCHES)
STATES = ("unknown", "idle", "working", "waiting", "done", "stopped", "failed")
PREV, NEXT, SELECT, BACK, MENU, UP, DOWN = range(1, 8)
RESOURCES, MUSIC, RADIO, SETTINGS = range(4)
RELEASE = 2
NAME_PATTERN = re.compile(r"[A-Za-z0-9 .+/-]{1,9}")


@dataclass
class Preferences:
    order: list[int] = field(default_factory=lambda: [0, 1, 2, 3])
    visible: list[bool] = field(default_factory=lambda: [True] * 4)
    names: list[str] = field(default_factory=lambda: list(LABELS))
    theme: int = 0
    layout: int = 0
    view: int = 1
    startup: int = 0
    knob: bool = False
    colors: dict[str, str] = field(default_factory=dict)

    def rgb(self, theme):
        palette = bytearray(PALETTES[theme])
        for role in range(16):
            value = self.colors.get(f"{theme}.{role}")
            if value:
                palette[role * 3 : role * 3 + 3] = bytes.fromhex(value)
        return bytes(palette)

    @property
    def apps(self):
        return [i for i in self.order if self.visible[i]]

    def validate(self):
        if not isinstance(self.colors, dict) or any(
            not isinstance(k, str)
            or not re.fullmatch(r"[0-4]\.(?:[0-9]|1[0-5])", k)
            or not isinstance(v, str)
            or not re.fullmatch("[0-9a-fA-F]{6}", v)
            for k, v in self.colors.items()
        ):
            raise ValueError("Invalid custom palette")
        if not all(
            type(x) is list and len(x) == 4
            for x in (self.names, self.visible, self.order)
        ):
            raise ValueError("Four app slots required")
        if not all(type(i) is int for i in self.order) or sorted(self.order) != [
            0,
            1,
            2,
            3,
        ]:
            raise ValueError("Invalid order")
        if any(type(x) is not bool for x in self.visible) or not any(self.visible):
            raise ValueError("Keep one app visible")
        if any(
            not isinstance(t, str) or not t.strip() or not NAME_PATTERN.fullmatch(t)
            for t in self.names
        ):
            raise ValueError("Use 1 to 9 letters, numbers or spaces")
        for i, n in (
            (self.theme, len(THEMES)),
            (self.layout, 2),
            (self.view, len(VIEWS)),
            (self.startup + 1, 5),
        ):
            if type(i) is not int or not 0 <= i < n:
                raise ValueError("Invalid choice")
        if (
            type(self.knob) is not bool
            or type(self.startup) is not int
            or (self.startup != -1 and self.startup not in self.apps)
        ):
            raise ValueError("Invalid startup choice")

    def save(self, path=PREFS):
        self.validate()
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)

    @classmethod
    def load(cls, path=PREFS):
        if not path.exists():
            return cls()
        obj = cls(**json.loads(path.read_text(encoding="utf-8")))
        obj.validate()
        return obj


U = ct.c_uint8


class Config(ct.Structure):
    _fields_ = [
        ("order", U * 4),
        ("count", U),
        ("theme", U),
        ("layout", U),
        ("view", U),
        ("labels", (ct.c_char * 10) * 4),
    ]


class State(ct.Structure):
    _fields_ = [("cursor", U), ("opened", U), ("option", U)]


class Data(ct.Structure):
    _fields_ = [
        ("usage", U * 3),
        ("activity", U * 2),
        ("source", U),
        ("volume", U),
        ("hour", U),
        ("minute", U),
        ("connected", U),
        ("limits", (ct.c_char * 6) * 4),
        ("controls", U),
    ]


def get_data(sampler, limits, source=None, volume=None):
    d = Data()
    d.source = source if source is not None else 255
    d.connected = int(source is not None)
    d.volume = volume if volume is not None else 255
    stamp = datetime.now()
    d.hour, d.minute = stamp.hour, stamp.minute
    point = sampler.latest
    vals = (
        point[1].values if point and 0 <= monotonic() - point[0] < 1.2 else [None] * 3
    )
    for i, value in enumerate(vals):
        reading = percent(value)
        d.usage[i] = int(reading + 0.5) if reading is not None else 255
    now = time()
    statuses = limits.activity.latest
    for i, report in enumerate((limits.codex, limits.claude)):
        status = statuses[i].state
        d.activity[i] = STATES.index(status) if status in STATES else 0
        windows = {w.minutes: w.left for w in report.current(now)} if report else {}
        for k, m in enumerate((FIVE_HOURS, WEEK)):
            d.limits[2 * i + k].value = (
                remaining(windows[m]) if m in windows else "--"
            ).encode("ascii")
    return d


class Launcher:
    def __init__(self, prefs, dll=None):
        base = (
            Path(sys._MEIPASS)
            if getattr(sys, "frozen", False)
            else ROOT / ".work" / "ui-build"
        )
        self.dll = ct.CDLL(str(dll or base / "tiivoo_ui.dll"))
        if self.dll.ui_abi() != 0x01003023 or (
            ct.sizeof(Config),
            ct.sizeof(State),
            ct.sizeof(Data),
        ) != (48, 3, 35):
            raise RuntimeError("Mismatched Tiivoo UI build")
        self.dll.ui_event.argtypes = (ct.POINTER(State), ct.POINTER(Config), ct.c_int)
        self.dll.ui_event.restype = ct.c_int
        self.dll.ui_draw.argtypes = (
            ct.POINTER(U),
            ct.POINTER(State),
            ct.POINTER(Config),
            ct.POINTER(Data),
        )
        self.dll.ui_draw.restype = None
        self.state = State()
        self.prefs = prefs
        self.buffer = (U * (128 * 128))()
        self.configure(prefs.startup)
        self.state.opened = int(prefs.startup != -1)

    def configure(self, focus):
        p = self.prefs
        p.validate()
        if focus not in p.apps:
            focus = p.apps[0]
            self.state.opened = 0
        self.state.cursor = p.apps.index(focus)
        self.cfg = Config((U * 4)(*p.apps), len(p.apps), p.theme, p.layout, p.view)
        for i, t in enumerate(p.names):
            self.cfg.labels[i].value = t.strip().upper().encode("ascii")

    @property
    def app(self):
        return self.cfg.order[self.state.cursor]

    def key(self, event):
        result = self.dll.ui_event(self.state, self.cfg, event)
        if result == 1:
            self.prefs.layout, self.prefs.view, self.prefs.theme = (
                self.cfg.layout,
                self.cfg.view,
                self.cfg.theme,
            )
        return result

    def open(self, app):
        self.key(MENU)
        if app in self.prefs.apps:
            self.state.cursor = self.prefs.apps.index(app)
            self.key(SELECT)

    def image(self, d):
        self.dll.ui_draw(self.buffer, self.state, self.cfg, d)
        im = Image.frombytes("P", (128, 128), bytes(self.buffer))
        im.putpalette(self.prefs.rgb(self.cfg.theme))
        return im.convert("RGB")
