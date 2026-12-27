"""Interactive replay of the proposed switch contacts, separate from USB."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from adapter.pico.presses import SETTLE_MS, Presses
from tiivoo2.controls import Decoder
from tiivoo2.key_board import BUTTONS, CANDIDATE_PAIRS, COMMON, contact_mask
from tiivoo2.speaker_usb import MediaMonitor


def label(text, role="sub"):
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setWordWrap(True)
    return widget


def control(text):
    widget = QPushButton(text)
    widget.setCursor(Qt.PointingHandCursor)
    return widget


class SwitchLab(QWidget):
    """Only a deliberate preview gesture can dispatch a navigation event."""

    def __init__(self, dispatch):
        super().__init__()
        self.dispatch = dispatch
        self.setStyleSheet("""
            QPushButton:checked { background:#bfeedd; color:#0e4f3f; border:1px solid #51bda0; }
            QPushButton:pressed { background:#98dfc8; }
        """)
        self.presses, self.decoder = Presses(), Decoder()
        self.clock = 0
        self.monitor = None
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.update_usb)
        body = QVBoxLayout(self)
        body.setContentsMargins(28, 24, 28, 22)
        body.setSpacing(10)
        title = QHBoxLayout()
        title.addWidget(label("Switch lab", "title"))
        title.addStretch()
        badge = label("SIMULATION", "caption")
        badge.setStyleSheet(
            "color:#116955;background:#dbefe9;padding:5px 9px;border-radius:6px"
        )
        title.addWidget(badge)
        body.addLayout(title)
        body.addWidget(
            label(
                "Try a proposed contact pair. Each press runs through the adapter decoder and moves the Studio preview."
            )
        )
        body.addStretch()
        body.addWidget(label("JOYSTICK   /   FRONT VIEW", "caption"))
        grid = QGridLayout()
        grid.setSpacing(8)
        self.buttons = {}
        by_pad = {b: mask for mask, (a, b) in CANDIDATE_PAIRS.items() if a == COMMON}
        for col, side in enumerate(("inner", "outer")):
            grid.setColumnStretch(col, 1)
            for row, position in enumerate(("top", "middle", "bottom")):
                pad = side + "_" + position
                name = pad.replace("_", " ").capitalize()
                if pad == COMMON:
                    common = label("Common\n" + name)
                    common.setAlignment(Qt.AlignCenter)
                    common.setStyleSheet(
                        "border:1px dashed #94afa5;border-radius:7px;color:#405b55;font-weight:600"
                    )
                    grid.addWidget(common, row, col)
                else:
                    mask = by_pad[pad]
                    action = "Click" if mask == 16 else BUTTONS[mask].title()
                    grid.addWidget(
                        self.make_button(mask, action + "\n" + name), row, col
                    )
        grid.addWidget(
            self.make_button(32, "Back    ·    B-left  +  B-right"), 3, 0, 1, 2
        )
        body.addLayout(grid)
        self.pair = label("Choose a switch or use the arrows, Enter and Esc.", "sub")
        self.packet = label("No simulated reports yet")
        self.packet.setStyleSheet("font:13px 'Consolas';color:#146a55")
        body.addWidget(self.pair)
        body.addWidget(self.packet)
        body.addStretch()
        rule = label("", "rule")
        rule.setFixedHeight(1)
        body.addWidget(rule)
        line = QHBoxLayout()
        line.addWidget(label("USB AUDIO   /   READ ONLY", "caption"))
        self.listen = control("Listen for 30 s")
        self.listen.clicked.connect(self.toggle_usb)
        line.addWidget(self.listen)
        body.addLayout(line)
        self.usb = label("USB listener off")
        self.usb.setStyleSheet("font-weight:600;color:#213d39")
        body.addWidget(self.usb)
        body.addWidget(
            label(
                "Counts real USB media reports separately. They never move the preview. The wiring is unverified."
            )
        )

    def make_button(self, mask, text):
        btn = self.buttons[mask] = control(text)
        btn.setCheckable(True)
        btn.clicked.connect(lambda: self.simulate(mask))
        return btn

    def simulate(self, mask):
        # Replay a debounced press in logical time, with no sleeps or HID writes.
        pair = CANDIDATE_PAIRS[mask]
        for sample in ([], [pair], []):
            state = contact_mask(sample)
            self.presses.sample(state, self.clock)
            packet = self.presses.sample(state, self.clock + SETTLE_MS)
            self.clock += SETTLE_MS + 1
            if packet:
                report = b"\x07" + packet
                action = self.decoder.decode(report)
                if action:
                    moved = self.dispatch(action)
                    for bit, btn in self.buttons.items():
                        btn.setChecked(mask == bit)
                    separator = "-" if mask == 32 else " "
                    a, b = (name.replace("_", separator).capitalize() for name in pair)
                    result = action.title() if moved else "Paused"
                    self.pair.setText(f"{result}    ·    {a}  +  {b}")
                    self.packet.setText("Simulated   " + report.hex(" ").upper())

    def toggle_usb(self):
        if self.monitor and self.monitor.is_alive():
            self.monitor.stop()
            return
        self.monitor = MediaMonitor()
        self.monitor.start()
        self.timer.start()
        self.update_usb()

    def update_usb(self):
        running = self.monitor.is_alive()
        obs = self.monitor.latest
        self.listen.setText("Stop listening" if running else "Listen for 30 s")
        last = obs.last_nonzero.hex(" ").upper() or "—"
        self.usb.setText(
            f"{obs.status}    ·    {obs.reports} reports    ·    Last {last}"
        )
        if not running:
            self.timer.stop()

    def stop(self):
        self.timer.stop()
        if self.monitor:
            self.monitor.stop()
            self.monitor.join(0.5)
