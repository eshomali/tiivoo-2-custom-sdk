"""Tiivoo Studio. The C renderer drives both the native Windows preview and BLE."""

import sys
from queue import Empty
from time import monotonic

from PySide6.QtCore import QEvent, QLockFile, QRegularExpression, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
    QRegularExpressionValidator,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from tiivoo2.codec import SOURCES
from tiivoo2.key_board import BUTTONS

from .counters import Sampler
from .plan_limits import HOME, ROOT, Limits, LocalOnly
from .studio_link import StudioLink
from .studio_ui import (
    BACK,
    CONTROL_ADAPTER,
    CONTROL_STANDARD,
    DOWN,
    LABELS,
    MENU,
    MUSIC,
    NAME_PATTERN,
    NEXT,
    PREFS,
    PREV,
    RADIO,
    RELEASE,
    RESOURCES,
    SELECT,
    SETTINGS,
    THEMES,
    UP,
    VIEWS,
    Launcher,
    Preferences,
    get_data,
)

STYLE = """
QWidget { color:#19282d; font: 14px "Segoe UI"; background:#f5f7f6; }
QWidget#left { background:#101f26; }
#left QWidget { background:transparent;color:#ecf4f3; }
QLabel#title { font-size:23px; font-weight:650; letter-spacing:-0.5px; }
QLabel#caption { font-weight:600; color:#53716d; font-size:12px; letter-spacing:1px; }
QLabel#sub { color:#516469; font-size:13px; }
#left QLabel#sub { color:#a9bfca; font-size:13px; }
#left QLabel#tag { color:#86ebca; font-size:12px; font-weight:600; letter-spacing:.4px; }
QWidget#frame { background:#03090d; border-radius:18px; }
QPushButton { background:#e3ebe8; border:1px solid transparent; border-radius:7px; padding:6px 10px; font-weight:600; }
QPushButton:disabled { color:#a7b7b6; }
QPushButton:hover { background:#d6e3e1; }
QPushButton:pressed { background:#b8d2cd; }
QPushButton#flat { color:#13715f; background:transparent; padding:4px 6px; font-size:13px; }
QPushButton#flat:hover { background:#dfede7; }
QPushButton#move { font:16px "Segoe UI Symbol"; padding:0; border-radius:6px; }
QPushButton#move:disabled { background:transparent; }
QPushButton:focus,QLineEdit:focus,QComboBox:focus { border:1px solid #26876f; }
#left QPushButton { border-radius:8px; background:#243941; color:#f2fafa; font-weight:600; padding:7px; }
#left QPushButton:hover { background:#35505c; }
#left QPushButton:pressed { background:#1a2f37; }
#left QPushButton:focus { border:1px solid #82e6ca; }
#left QPushButton#open { background:#71e7c1; color:#0b2c26; }
#left QPushButton#open:hover { background:#94efcf; }
#left QPushButton#open:pressed { background:#4bc4a2; }
#left QPushButton#connect { border:1px solid #436069; background:transparent; padding:4px 10px; }
#left QPushButton#connect:hover { background:#243941; }
QComboBox,QLineEdit { border:1px solid #d5dfdb; border-radius:6px; color:#21393d; background:white; padding:5px 8px; selection-background-color:#17775e; }
QComboBox:hover,QLineEdit:hover { border-color:#92b0a6; }
QComboBox::drop-down { width:24px; border:0; background:transparent; }
QComboBox QAbstractItemView { background:white; selection-background-color:#cbeee0; selection-color:#142826; }
QCheckBox { spacing:9px; font-weight:600; }
QCheckBox::indicator { width:17px; height:17px; }
QCheckBox::indicator:unchecked { border:1px solid #94afa5; border-radius:4px; background:white; width:15px; height:15px; }
QMenu { padding:4px; border:1px solid #d1ddd9; background:white; }
QMenu::item {padding:6px 20px;}
QMenu::item:selected { color:#0f3930; background:#d5f2e6;}
QMenu::separator { height:1px; background:#d8e1df; margin:4px;}
QLabel#rule {background:#d8e1df;}
"""
SOURCE_IDS = {v: k for k, v in SOURCES.items()}
DIRECT_KEYS = {
    "left": PREV,
    "right": NEXT,
    "up": UP,
    "down": DOWN,
    "select": SELECT,
    "back": BACK,
}
SWITCH_MASKS = {DIRECT_KEYS[name]: mask for mask, name in BUTTONS.items()}


def tag(t, style=""):
    w = QLabel(t)
    w.setObjectName(style)
    return w


def button(t, cb, style=""):
    w = QPushButton(t)
    w.setObjectName(style)
    w.clicked.connect(cb)
    w.setCursor(Qt.PointingHandCursor)
    return w


def row(gap=8):
    b = QHBoxLayout()
    b.setSpacing(gap)
    return b


def rule():
    w = tag("", "rule")
    w.setFixedHeight(1)
    return w


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#42635e"), 1.6))
        x, y = self.width() - 16, self.height() // 2
        p.drawLine(x - 4, y - 2, x, y + 2)
        p.drawLine(x, y + 2, x + 4, y - 2)
        p.end()


def combo(items, callback):
    w = Choice()
    w.addItems(items)
    w.setMinimumHeight(33)
    w.activated.connect(callback)
    return w


def pixmap(image):
    rgba = image.convert("RGBA")
    return QPixmap.fromImage(
        QImage(rgba.tobytes(), *rgba.size, QImage.Format_RGBA8888).copy()
    )


class Screen(QLabel):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.setFixedSize(384, 384)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Tiivoo screen")
        self.setToolTip("Click an app. Right-click to go back.")

    def mousePressEvent(self, e):
        self.setFocus()
        if e.button() == Qt.RightButton:
            self.host.key(BACK)
        elif e.button() == Qt.LeftButton:
            self.host.tap(
                int(e.position().x() * 128 / self.width()),
                int(e.position().y() * 128 / self.height()),
            )


class Studio(QWidget):
    def __init__(
        self,
        *,
        auto=False,
        home=False,
        prefs_path=PREFS,
        inputs=None,
        verify=False,
        agents=False,
        address=None,
        tile=None,
        adapter=None,
        switch_lab=False,
    ):
        super().__init__()
        self.lab = None
        if switch_lab:
            from .switch_lab import SwitchLab

            self.lab = SwitchLab(self.adapter_input)
        self.path = prefs_path
        self.bad_prefs = False
        try:
            self.prefs = Preferences() if self.lab else Preferences.load(self.path)
        except (TypeError, ValueError, OSError):
            self.prefs = Preferences()
            self.bad_prefs = True
        self.tile = tile
        if self.lab or not self.path.exists():
            if agents:
                self.prefs.view = 0
            if self.tile:
                self.prefs.names[RADIO] = "Custom"
                self.prefs.startup = RADIO
        self.ui = Launcher(self.prefs)
        if home or self.lab:
            self.ui.key(MENU)
        self.address = address
        self.agents = agents
        self.link = None
        self.stopping = None
        self.knob_due = 0
        self.knob_armed = 0
        self.last_turn = 0
        self.adapter = adapter
        self.usb_tracks = getattr(adapter, "usb_tracks", False) is True
        self.direct = bool(adapter or self.lab)
        self.status = "Preview"
        self.source = None
        self.volume = None
        self.last_level = 0
        self.ok = self.attempts = 0
        self.last_ack = 0
        self.last_log = 0
        self.verify_until = monotonic() + 600 if verify else 0
        self.sampler, self.limits = inputs or (
            Sampler(),
            Limits() if agents else LocalOnly(),
        )
        self.own_inputs = inputs is None
        self.last = None
        self.setWindowTitle("Tiivoo Studio Adapter" if adapter else "Tiivoo Studio")
        if self.usb_tracks:
            self.setWindowTitle("Tiivoo Studio · USB track controls")
        if self.lab:
            self.setWindowTitle("Tiivoo Studio · Switch lab")
        self.setStyleSheet(STYLE)
        self.build()
        self.refresh()
        if self.adapter:
            self.adapter.start()
        if self.own_inputs:
            self.sampler.start()
            self.limits.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(45)
        QApplication.instance().installEventFilter(self)
        self.display.setFocus()
        if auto:
            self.toggle()
        self.tick()

    def build(self):
        outer = row(0)
        outer.setContentsMargins(0, 0, 0, 0)
        self.setLayout(outer)
        self.left = left = QWidget()
        left.setObjectName("left")
        left.setFixedWidth(468)
        outer.addWidget(left)
        b = QVBoxLayout(left)
        b.setContentsMargins(32, 24, 32, 22)
        b.setSpacing(10)
        heading = row()
        self.brand = tag("Tiivoo Studio", "title")
        heading.addWidget(self.brand)
        heading.addStretch()
        self.page = tag("", "tag")
        heading.addWidget(self.page)
        b.addLayout(heading)
        b.addStretch(1)
        frame = QWidget()
        frame.setObjectName("frame")
        wrap = QVBoxLayout(frame)
        wrap.setContentsMargins(10, 10, 10, 10)
        self.display = Screen(self)
        wrap.addWidget(self.display, 0, Qt.AlignCenter)
        b.addWidget(frame, 0, Qt.AlignCenter)
        b.addStretch(1)
        keys = row(6)
        self.nav = {}
        for t, event, hint in (
            ("Home", MENU, "Home"),
            ("←", PREV, "Left arrow"),
            ("Open", SELECT, "Enter"),
            ("→", NEXT, "Right arrow"),
            ("Back", BACK, "Esc"),
        ):
            w = button(
                t, lambda _, k=event: self.key(k), "open" if event == SELECT else ""
            )
            w.setMinimumHeight(37)
            w.setToolTip(hint)
            w.setAccessibleName(hint)
            if event in (NEXT, PREV):
                w.setStyleSheet("font:18px 'Segoe UI Symbol';padding:2px;")
            self.nav[event] = w
            keys.addWidget(w, 3 if event == SELECT else 2)
        b.addLayout(keys)
        self.hint = tag("", "sub")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        self.hint.setFixedHeight(39)
        b.addWidget(self.hint)
        foot = row()
        v = QVBoxLayout()
        v.setSpacing(2)
        self.connection = tag("", "tag")
        self.detail = tag("", "sub")
        v.addWidget(self.connection)
        v.addWidget(self.detail)
        foot.addLayout(v, 1)
        self.toggle_btn = button("Show on Tiivoo", self.toggle, "connect")
        self.toggle_btn.setMinimumHeight(35)
        foot.addWidget(self.toggle_btn)
        b.addLayout(foot)
        if self.lab:
            outer.addWidget(self.lab, 1)
            r = self.lab.layout()
        else:
            right = QWidget()
            outer.addWidget(right, 1)
            r = self.build_editor(right)
        self.setMinimumWidth(878)
        self.resize(910, 672)
        # Keep every control reachable on a laptop at high Windows scaling.
        if self.screen().availableGeometry().height() < 716:
            self.display.setFixedSize(256, 256)
            self.left.setFixedWidth(406)
            b.setContentsMargins(20, 16, 20, 14)
            r.setContentsMargins(22, 14, 22, 14)
            r.setSpacing(6)
            self.setMinimumWidth(812)
            self.resize(850, 588)

    def build_editor(self, right):
        r = QVBoxLayout(right)
        r.setContentsMargins(28, 24, 28, 21)
        r.setSpacing(10)
        heading = row()
        heading.addWidget(tag("Home screen", "title"))
        heading.addStretch()
        heading.addWidget(button("Reset", self.reset, "flat"))
        r.addLayout(heading)
        r.addWidget(tag("Rename apps, change their order or hide them.", "sub"))
        self.rows = []
        grid = QGridLayout()
        grid.setHorizontalSpacing(7)
        grid.setVerticalSpacing(7)
        self.editing = False
        for i in range(4):
            check = QCheckBox()
            check.setMinimumWidth(106)
            check.clicked.connect(lambda value, i=i: self.visible(i, value))
            edit = QLineEdit()
            edit.setMaxLength(9)
            edit.setMinimumWidth(100)
            edit.setToolTip("Screen label · up to 9 letters, numbers or spaces")
            edit.setValidator(
                QRegularExpressionValidator(
                    QRegularExpression("[A-Za-z0-9 .+/-]{0,9}"), edit
                )
            )
            edit.editingFinished.connect(lambda i=i: self.rename(i))
            up = button("↑", lambda _, i=i: self.move_app(i, -1), "move")
            down = button("↓", lambda _, i=i: self.move_app(i, 1), "move")
            for j, w in enumerate((check, edit, up, down)):
                grid.addWidget(w, i, j)
                if j >= 2:
                    w.setFixedSize(31, 31)
            up.setEnabled(i > 0)
            down.setEnabled(i < 3)
            self.rows.append((check, edit, up, down))
        grid.setColumnStretch(1, 1)
        r.addLayout(grid)
        r.addStretch(1)
        r.addWidget(rule())
        heading = row()
        heading.addWidget(tag("PALETTE", "caption"))
        self.theme_name = tag("", "sub")
        heading.addWidget(self.theme_name)
        heading.addStretch()
        self.edit_colors = button("Edit colors", self.choose_colors, "flat")
        heading.addWidget(self.edit_colors)
        r.addLayout(heading)
        palette = row()
        self.colors = []
        for i, name in enumerate(THEMES):
            w = button("", lambda _, i=i: self.set_pref("theme", i))
            w.setAccessibleName(name)
            w.setToolTip(name)
            w.setCheckable(True)
            w.setFixedHeight(37)
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.colors.append(w)
            palette.addWidget(w)
        r.addLayout(palette)
        opts = QGridLayout()
        opts.setSpacing(9)
        self.layout_mode = combo(["Grid", "List"], lambda i: self.set_pref("layout", i))
        self.startup = combo(
            [], lambda i: self.set_pref("startup", self.startup.itemData(i))
        )
        self.view = combo(VIEWS, lambda i: self.set_pref("view", i))
        for i, (label, w) in enumerate(
            [
                ("Menu style", self.layout_mode),
                ("On launch", self.startup),
                ("Resources", self.view),
            ]
        ):
            opts.addWidget(tag(label), i, 0)
            w.setAccessibleName(label)
            opts.addWidget(w, i, 1)
        opts.setColumnStretch(0, 4)
        opts.setColumnStretch(1, 6)
        r.addLayout(opts)
        r.addStretch(1)
        r.addWidget(rule())
        controls = row(16)
        self.knob = QCheckBox("Volume knob")
        self.knob.clicked.connect(lambda checked: self.set_pref("knob", checked))
        controls.addWidget(self.knob)
        controls.addWidget(
            tag("AI monitoring on" if self.agents else "AI monitoring off", "sub")
        )
        if self.adapter:
            self.knob.hide()
            controls.addWidget(
                tag("USB TRACKS" if self.usb_tracks else "USB CONTROLS", "caption")
            )
            self.adapter_label = tag("", "sub")
            controls.addWidget(self.adapter_label)
        controls.addStretch()
        r.addLayout(controls)
        self.note = tag("", "sub")
        self.note.setWordWrap(True)
        r.addWidget(self.note)
        self.saving = tag("", "sub")
        r.addWidget(self.saving)
        return r

    def refresh(self):
        if self.lab:
            return
        p = self.prefs
        self.editing = True
        for app, (check, edit, up, down) in zip(p.order, self.rows):
            name = LABELS[app]
            check.setText(name)
            check.setChecked(p.visible[app])
            check.setEnabled(not p.visible[app] or len(p.apps) > 1)
            edit.setText(p.names[app])
            edit.setAccessibleName(name + " label")
            for d, w in (("up", up), ("down", down)):
                w.setToolTip("Move " + name + " " + d)
                w.setAccessibleName(w.toolTip())
        self.editing = False
        self.startup.clear()
        self.startup.addItem("Home menu", -1)
        for app in p.apps:
            self.startup.addItem(p.names[app], app)
        self.startup.setCurrentIndex(self.startup.findData(p.startup))
        self.view.setCurrentIndex(p.view)
        self.layout_mode.setCurrentIndex(p.layout)
        self.knob.setChecked(p.knob)
        self.note.setText(
            "Turn to browse, then stop for 2 seconds to open. Turns change volume. Other volume changes can also navigate."
        )
        if self.adapter:
            self.note.setText(
                "Use the joystick to move, click to select and press Back for Home. The adapter works while Studio is minimized."
            )
        if self.usb_tracks:
            self.note.setText(
                "Left and Right use Previous and Next in live USB audio. Windows may also change tracks. Knob shortcuts can send the same signals."
            )
        self.theme_name.setText(THEMES[p.theme])
        for i, w in enumerate(self.colors):
            active = i == p.theme
            w.setChecked(active)
            w.setText("✓" if active else "")
            color = "#" + p.rgb(i)[15:18].hex()
            edge = "#163932" if active else color
            w.setStyleSheet(
                "QPushButton {background:"
                + color
                + "; border:2px solid "
                + edge
                + (
                    "; color:white"
                    if QColor(color).lightness() < 110
                    else "; color:#132e35"
                )
                + "; font:17px 'Segoe UI Symbol';padding:0;}QPushButton:hover {border-color:#3d6764;}"
            )
        self.saving.setText(
            "Settings unavailable · Reset to start over"
            if self.bad_prefs
            else "Saved locally"
            if self.path.exists()
            else "Changes save automatically on this PC"
        )

    def persist(self):
        self.refresh()
        if not self.lab and not self.bad_prefs:
            try:
                self.prefs.save(self.path)
            except OSError:
                self.saving.setText("Could not save settings on D drive")
            else:
                self.saving.setText("Saved locally")
        self.last = None
        self.draw()

    def choose_colors(self):
        roles = {
            5: "Selection and CPU",
            6: "RAM",
            9: "Settings and GPU",
            8: "Music and alerts",
            7: "Radio and waiting",
            0: "Background",
            1: "Cards",
            3: "Text",
            4: "Secondary text",
            13: "Selected text",
            10: "Meter tracks",
        }
        theme = self.prefs.theme
        palette = self.prefs.rgb(theme)
        menu = QMenu(self)
        actions = {}
        for index, name in roles.items():
            color = QColor("#" + palette[3 * index : 3 * index + 3].hex())
            sample = QPixmap(16, 16)
            sample.fill(color)
            actions[menu.addAction(QIcon(sample), name)] = (index, name, color)
        menu.addSeparator()
        reset = menu.addAction("Restore " + THEMES[theme] + " colors")
        choice = menu.exec(
            self.edit_colors.mapToGlobal(self.edit_colors.rect().bottomLeft())
        )
        menu.deleteLater()
        if choice == reset:
            self.prefs.colors = {
                k: v
                for k, v in self.prefs.colors.items()
                if not k.startswith(str(theme) + ".")
            }
        elif choice in actions:
            index, name, color = actions[choice]
            pick = QColorDialog.getColor(color, self, name)
            if not pick.isValid():
                return
            self.prefs.colors[f"{theme}.{index}"] = pick.name()[1:]
        else:
            return
        self.persist()
        self.display.setFocus()

    def set_pref(self, field, value):
        focus = self.ui.app
        setattr(self.prefs, field, value)
        if field == "knob":
            self.knob_due = 0
            self.knob_armed = monotonic() + 1
            if self.link:
                self.link.knob = value
        self.ui.configure(focus)
        self.persist()
        self.display.setFocus()

    def visible(self, i, value):
        app = self.prefs.order[i]
        self.prefs.visible[app] = value
        if not value and self.prefs.startup == app:
            self.prefs.startup = -1
        self.ui.configure(self.ui.app)
        self.persist()

    def move_app(self, i, delta):
        order = self.prefs.order
        if not 0 <= i + delta < 4:
            return
        order[i], order[i + delta] = order[i + delta], order[i]
        self.ui.configure(self.ui.app)
        self.persist()

    def rename(self, i):
        if self.editing:
            return
        edit = self.rows[i][1]
        t = edit.text().strip()
        app = self.prefs.order[i]
        if not t or not NAME_PATTERN.fullmatch(t):
            edit.setText(self.prefs.names[app])
            return
        if self.prefs.names[app] == t:
            return
        self.prefs.names[app] = t
        self.ui.configure(self.ui.app)
        self.persist()

    def reset(self):
        if (
            QMessageBox.question(
                self,
                "Reset layout",
                "Restore the original names, order, views and controls?",
            )
            != QMessageBox.Yes
        ):
            return
        self.bad_prefs = False
        self.prefs = Preferences()
        if self.tile:
            self.prefs.names[RADIO] = "Custom"
        self.ui.prefs = self.prefs
        self.ui.configure(RESOURCES)
        self.ui.key(MENU)
        self.knob_due = 0
        if self.link:
            self.link.knob = False
        self.persist()

    def eventFilter(self, watched, event):
        if (
            event.type() == QEvent.KeyPress
            and self.isActiveWindow()
            and not QApplication.activeModalWidget()
        ):
            focus = QApplication.focusWidget()
            if isinstance(focus, QLineEdit):
                if event.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
                    if event.key() == Qt.Key_Escape:
                        for app, row_widgets in zip(self.prefs.order, self.rows):
                            if row_widgets[1] is focus:
                                focus.setText(self.prefs.names[app])
                    self.display.setFocus()
                    return True
                return False
            if isinstance(focus, QComboBox) or QApplication.activePopupWidget():
                return False
            if event.modifiers() & (
                Qt.AltModifier | Qt.ControlModifier | Qt.MetaModifier
            ):
                return False
            k = {
                Qt.Key_Left: PREV,
                Qt.Key_Right: NEXT,
                Qt.Key_Up: UP,
                Qt.Key_Down: DOWN,
                Qt.Key_Escape: BACK,
                Qt.Key_Home: MENU,
                Qt.Key_Return: SELECT,
                Qt.Key_Enter: SELECT,
            }.get(event.key())
            if k:
                if not event.isAutoRepeat() or (
                    not self.lab and k in (PREV, NEXT, UP, DOWN)
                ):
                    self.key(k)
                return True
        return False

    def tap(self, x, y):
        p = self.prefs
        ui = self.ui
        if ui.state.opened:
            if ui.app == SETTINGS and 26 <= y < 110:
                ui.state.option = (y - 26) // 28
                self.key(SELECT)
            elif ui.app in (MUSIC, RADIO) and y >= 106:
                self.key(SELECT)
            elif ui.app == RESOURCES:
                self.key(NEXT)
            return
        if y < 16:
            return
        n = len(p.apps)
        if p.layout:
            i = (y - 16) // 28
        elif n == 1:
            i = 0
        elif n == 3 and y >= 72:
            i = 2
        else:
            i = (2 if n > 2 and y >= 72 else 0) + int(x >= 64)
        if 0 <= i < n:
            ui.state.cursor = i
            self.key(SELECT)

    def key(self, event, *, direct=False):
        if self.lab and not direct and event in SWITCH_MASKS:
            self.lab.simulate(SWITCH_MASKS[event])
            return
        self.knob_due = 0
        # Redirected switches cannot navigate the factory menus. Keep streaming.
        if (
            (self.direct or (self.tile and self.ui.app == RADIO))
            and self.ui.state.opened
            and self.ui.app in (MUSIC, RADIO)
            and event == SELECT
        ):
            event = BACK
        result = self.ui.key(event)
        if result == RELEASE and self.link:
            self.release()
        if result == 1:
            self.persist()
        else:
            self.draw()
        if not direct:
            self.display.setFocus()

    def adapter_input(self, action):
        if not self.direct or action not in DIRECT_KEYS:
            return
        if self.usb_tracks and (
            not self.link or self.source != 7 or action not in ("left", "right")
        ):
            return
        if (
            self.stopping
            or QApplication.activeModalWidget()
            or QApplication.activePopupWidget()
        ):
            return
        if self.isActiveWindow() and isinstance(QApplication.focusWidget(), QLineEdit):
            return
        if self.link:
            if (
                self.source not in (0, 7)
                or not self.last_ack
                or monotonic() - self.last_ack > 4
            ):
                return
        elif not self.lab and self.status != "Preview":
            return
        self.key(DIRECT_KEYS[action], direct=True)
        if self.usb_tracks and self.adapter.trace:
            self.adapter.trace.note(
                f"Applied {action} view={self.prefs.view} frame={self.ok}"
            )
        return True

    def toggle(self):
        if self.link:
            self.release()
        elif not self.stopping:
            self.link = StudioLink(self.address)
            if self.usb_tracks:
                self.link.input_trace = self.adapter.trace
            self.link.knob = self.prefs.knob and not self.direct
            self.status = "Searching"
            self.last = None
            self.last_ack = 0
            self.ok = self.attempts = 0
            self.draw()
            self.link.start()
        self.sync()
        self.display.setFocus()

    def release(self):
        if self.link:
            self.link.stop()
            self.stopping, self.link = self.link, None
        self.status = "Screen released"
        self.source = self.volume = None
        self.knob_due = 0
        self.last = None
        self.sync()

    def consume(self, event, val):
        if event == "ble":
            self.status = val
            self.source = self.volume = None
            self.last_ack = self.knob_due = 0
            self.knob_armed = monotonic() + 1.2
        elif event == "source":
            self.source = SOURCE_IDS.get(val, -1)
            self.volume = None
            self.knob_due = 0
            self.knob_armed = monotonic() + 1.0
            self.last_ack = 0
        elif event == "level":
            self.volume = val
            self.last_level = monotonic()
        elif event == "turn":
            self.turn(val, monotonic())
        elif event == "ack":
            good, page, received = val
            self.attempts += 1
            if good:
                self.ok += 1
                self.last_ack = received
            self.write_log("ack " + page if good else "no reply " + page)
        elif event == "error":
            self.release()
            self.status = "Bluetooth unavailable"

    def turn(self, steps, now):
        if not (
            self.prefs.knob
            and not self.direct
            and self.source in (0, 7)
            and steps
            and now >= self.knob_armed
        ):
            return
        if self.ui.state.opened:
            self.key(MENU)
            self.knob_due = now + 2
        elif now - self.last_turn >= 0.14:
            self.key(NEXT if steps > 0 else PREV)
            self.knob_due = now + 2
        else:
            self.knob_due = now + 2
        self.last_turn = now

    def draw(self):
        ui = self.ui
        opened = ui.state.opened
        app = ui.app
        screen = LABELS[app] if opened else "Home"
        vol = self.volume if monotonic() - self.last_level < 2.2 else None
        data = get_data(
            self.sampler, self.limits, self.source if self.source != -1 else None, vol
        )
        data.controls = CONTROL_ADAPTER if self.direct else CONTROL_STANDARD
        custom = self.tile.current() if self.tile and opened and app == RADIO else None
        if custom is not None:
            screen = "Custom"
        raw = bytes(ui.state), bytes(ui.cfg), bytes(data), id(custom)
        if self.link:
            self.link.volume_page = bool(opened and app == MUSIC)
        if raw == self.last:
            return
        self.last = raw
        im = custom if custom is not None else ui.image(data)
        px = im.tobytes()
        key = (px, screen)
        if key != getattr(self, "picture", None) or self.link and not self.link.latest:
            self.picture = key
            self.image = im
            self.display.setPixmap(
                pixmap(im).scaled(
                    self.display.size(), Qt.KeepAspectRatio, Qt.FastTransformation
                )
            )
            if self.link:
                self.link.publish(im, screen)
        self.page.setText("HOME" if not opened else self.prefs.names[app].upper())
        action = "Open"
        if not opened:
            hint = "Click a tile or use the arrows and Enter. Esc goes back."
            if self.usb_tracks:
                hint = "USB track keys move the selection. Open and Back use the PC."
            elif self.adapter:
                hint = "Move the joystick to highlight a tile. Click to open it."
            elif self.lab:
                hint = "Use the arrows to move. Enter opens the selected tile."
        elif app == RESOURCES:
            hint = "Left and right change the view. AI percentages show remaining plan usage."
            action = "View"
        elif app == SETTINGS:
            hint = "Use the arrows to choose a setting. Open cycles its options."
            action = "Change"
        elif custom is not None:
            action = "Home"
            hint = "Showing the custom PNG tile. Press Back or Enter to return Home."
        elif self.usb_tracks:
            action = "Home"
            hint = "Use Open or Back on the PC to return Home. Audio stays with the speaker."
        elif self.direct:
            action = "Home"
            hint = (
                "FM tuning needs the factory controls. Click or press Back for Home."
                if app == RADIO
                else "Click or press Back for Home. Use the speaker knob for volume."
            )
        else:
            hint = "Release the screen, then use the speaker’s own controls. The last image may stay until you press Back."
            action = "Release"
        self.nav[SELECT].setText(action)
        self.hint.setText(hint)

    def write_log(self, what):
        now = monotonic()
        if not self.verify_until or now > self.verify_until:
            return
        if (
            now - self.last_log < 2
            and self.ok > 4
            and getattr(self, "last_what", "") == what
        ):
            return
        self.last_log = now
        self.last_what = what
        try:
            with (HOME / ".work" / "studio-check.txt").open("a", encoding="utf-8") as f:
                f.write(
                    f"{now:.1f} {what} {self.ok}/{self.attempts} source={self.source}\n"
                )
        except OSError:
            pass

    def sync(self):
        if self.adapter:
            self.adapter_label.setText(self.adapter.status)
        self.toggle_btn.setEnabled(not self.stopping)
        self.toggle_btn.setText("Release screen" if self.link else "Show on Tiivoo")
        if self.link and self.source is not None:
            name = SOURCES.get(self.source, "Other source")
            if self.source not in (0, 7):
                title = "Tiivoo-2   /   " + name
                detail = "Paused for speaker controls"
            else:
                title = "Tiivoo-2   /   " + name
                if self.knob_due:
                    detail = f"Opening in {max(1, int(self.knob_due - monotonic() + 0.99))} s"
                elif self.last_ack and monotonic() - self.last_ack < 4:
                    detail = "Live on speaker"
                else:
                    detail = "Waiting for screen reply"
        else:
            title = "Tiivoo-2   /   " + self.status if self.link else self.status
            detail = "Connecting over Bluetooth" if self.link else "PC preview only"
        self.connection.setText(title)
        self.detail.setText(detail)

    def tick(self):
        if self.stopping and not any(t.is_alive() for t in self.stopping.workers):
            self.stopping = None
        while self.link:
            try:
                event, val = self.link.events.get_nowait()
            except Empty:
                break
            self.consume(event, val)
        if self.adapter:
            for action in self.adapter.pending():
                self.adapter_input(action)
        if self.knob_due and monotonic() >= self.knob_due:
            self.knob_due = 0
            if self.link and self.prefs.knob and not self.ui.state.opened:
                self.key(SELECT)
        self.draw()
        self.sync()

    def closeEvent(self, event):
        QApplication.instance().removeEventFilter(self)
        self.timer.stop()
        if self.adapter:
            self.adapter.stop()
        if self.lab:
            self.lab.stop()
        self.release()
        if self.stopping:
            self.stopping.wait(5)
        if self.own_inputs:
            self.sampler.stop()
            self.limits.stop()
        event.accept()


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Tiivoo Studio opens in local preview by default."
    )
    parser.add_argument(
        "--connect", action="store_true", help="Request live temporary frames"
    )
    parser.add_argument(
        "--address", help="Restrict the device to this exact BLE address"
    )
    parser.add_argument(
        "--agents",
        action="store_true",
        help="Enable local Codex and Claude usage and activity monitoring",
    )
    controls = parser.add_mutually_exclusive_group()
    controls.add_argument(
        "--adapter", action="store_true", help="Use the optional Pico HID adapter"
    )
    controls.add_argument(
        "--usb-tracks",
        action="store_true",
        help="Use real USB Previous/Next as Left/Right in live USB audio. Media playback may also change.",
    )
    controls.add_argument(
        "--switch-lab",
        action="store_true",
        help="Simulate candidate switch contacts and optionally observe USB media reports",
    )
    parser.add_argument("--tile", help="Use a local 128 x 128 PNG in the Radio slot")
    parser.add_argument(
        "--trace-input",
        action="store_true",
        help="Log 15 minutes of USB and BLE event metadata with --usb-tracks",
    )
    for flag in ("home", "minimized", "verify", "snapshot"):
        parser.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    if args.trace_input and not args.usb_tracks:
        parser.error("--trace-input requires --usb-tracks")
    from .tile import Tile

    if args.tile and not args.tile.lower().endswith(".png"):
        parser.error("--tile must point to a PNG file")
    (HOME / ".work").mkdir(parents=True, exist_ok=True)
    adapter = None
    if args.adapter and not args.snapshot:
        from tiivoo2.controls import DirectControls

        adapter = DirectControls()
    if args.usb_tracks and not args.snapshot:
        from tiivoo2.controls import UsbTrackControls
        from tiivoo2.input_trace import InputTrace

        adapter = UsbTrackControls(
            InputTrace(HOME / ".work") if args.trace_input else None
        )

    app = QApplication(sys.argv)
    app.setApplicationName("Tiivoo Studio Adapter" if args.adapter else "Tiivoo Studio")
    app.setStyle("Fusion")
    if not getattr(sys, "frozen", False):
        app.setWindowIcon(QIcon(str(ROOT / "studio" / "studio.ico")))
    single = QLockFile(str(HOME / ".work" / "tiivoo-studio.lock"))
    single.setStaleLockTime(0)
    snapshot = "--snapshot" in sys.argv
    if not snapshot and not single.tryLock(0):
        QMessageBox.information(
            None,
            "Tiivoo Studio",
            "Tiivoo Studio is already open. Check the Windows taskbar.",
        )
        return 0
    window = Studio(
        auto=not snapshot and args.connect,
        home=args.home,
        agents=args.agents and not snapshot,
        tile=Tile(args.tile) if args.tile else None,
        prefs_path=HOME / "custom.json" if args.tile else PREFS,
        address=args.address,
        adapter=adapter,
        switch_lab=args.switch_lab,
        verify="--verify" in sys.argv,
    )
    if snapshot:
        window.setAttribute(Qt.WA_DontShowOnScreen)

        def save():
            ok = window.grab().save(str(HOME / ".work" / "studio-window.png"))
            window.close()
            app.exit(0 if ok else 1)

        QTimer.singleShot(6500, save)
    if "--minimized" in sys.argv:
        window.showMinimized()
    else:
        window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
