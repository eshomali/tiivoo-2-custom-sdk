"""Read Claude Code's own /usage in a dedicated restricted CLI process.

The only command is /usage. Never attach to a user's interactive session.
Only return numeric plan data. No credentials, message logs or screen dumps.
"""

import json
import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event
from time import monotonic, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psutil
import pyte
import winpty

from .plan_limits import FIVE_HOURS, WEEK, Report, read_small, window

SESSIONS = Path.home() / ".claude" / "sessions"
HELPER_NAME = "Headroom-Usage"
DESKTOP = Path(os.environ["APPDATA"]) / "Claude"
WEEK_HEADER = re.compile(r"^current week(?:\s*\(all models\))?$", re.IGNORECASE)
SESSION_HEADER = re.compile(r"^current session(?:\s*\(all models\))?$", re.IGNORECASE)
BAD = re.compile(
    r"as of\b|last known|last updated|rate.limit(?:ed|ing)|refreshing usage|failed to (?:load|refresh)|could not (?:fetch|load)|loading usage|unable to (?:load|refresh)|try again later",
    re.IGNORECASE,
)
TIME_RE = re.compile(
    r"^Resets\s+(?:(?P<month>[A-Za-z]{3})\s+(?P<day>\d{1,2}),?\s+)?(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ampm>am|pm)?\s*\((?P<tz>[\w/+\-]+)\)",
    re.IGNORECASE,
)


def reset_timestamp(text, now):
    m = TIME_RE.search(text)
    if not m:
        return None
    try:
        local = datetime.fromtimestamp(now, ZoneInfo(m["tz"]))
        h = int(m["h"])
        if m["ampm"]:
            if not 1 <= h <= 12:
                return None
            h = h % 12 + 12 * (m["ampm"].lower() == "pm")
        target = local.replace(hour=h, minute=int(m["m"] or 0), second=0, microsecond=0)
        if m["month"]:
            month = [
                "jan",
                "feb",
                "mar",
                "apr",
                "may",
                "jun",
                "jul",
                "aug",
                "sep",
                "oct",
                "nov",
                "dec",
            ].index(m["month"].lower()) + 1
            target = target.replace(
                year=local.year + (month == 1 and local.month == 12),
                month=month,
                day=int(m["day"]),
            )
        elif target < local - timedelta(hours=12):
            target += timedelta(days=1)
        if target > local + timedelta(days=8):
            return None
        return int(target.timestamp())
    except (ValueError, ZoneInfoNotFoundError, OverflowError):
        return None


def parse_usage(lines, now):
    rows = [s.strip() for s in lines if s.strip()]
    if any(BAD.search(s) for s in rows):
        return None
    windows = {}
    for i, s in enumerate(rows):
        if WEEK_HEADER.fullmatch(s):
            duration = WEEK
        elif SESSION_HEADER.fullmatch(s):
            duration = FIVE_HOURS
        else:
            continue
        # Never let a model-specific, credit or session-cost row fill a missing window.
        body = rows[i + 1 : i + 3]
        if not body:
            continue
        m = re.search(
            r"(?<![\d.])(\d{1,3}(?:\.\d+)?)%\s+(used|left|remaining)\b",
            body[0],
            re.IGNORECASE,
        )
        if not m:
            continue
        use = float(m[1])
        if m[2].lower() != "used":
            use = 100 - use
        reset = reset_timestamp(body[1], now) if len(body) > 1 else None
        w = window(duration, use, reset)
        if w and (w.reset is None or w.reset > now):
            windows[duration] = w
    if not windows:
        return None
    return Report("Claude /usage", now, tuple(windows[k] for k in sorted(windows)))


def desktop_cli():
    base = DESKTOP / "claude-code"
    options = []
    for path in base.glob("*/*/claude.exe"):
        ver = path.parents[1].name
        if not re.fullmatch(r"\d+\.\d+\.\d+", ver) or not re.fullmatch(
            r"[0-9a-f]{12}", path.parent.name
        ):
            continue
        if (
            not path.resolve().is_relative_to(base.resolve())
            or path.stat().st_size < 1_000_000
        ):
            continue
        options.append((tuple(map(int, ver.split("."))), path))
    for p in SESSIONS.glob("*.json"):
        row = read_small(p)
        if isinstance(row, dict) and row.get("entrypoint") == "claude-desktop":
            for _, path in options:
                if path.parents[1].name == row.get("version"):
                    return path
    return max(options, default=(None, None))[1]


def list_agents(exe):
    if not exe:
        raise FileNotFoundError("Claude Code unavailable")
    result = subprocess.run(
        [str(exe), "agents", "--json", "--all"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=12,
        check=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    rows = json.loads(result.stdout)
    if not isinstance(rows, list):
        raise TypeError("Missing Claude activity")
    return [row for row in rows if isinstance(row, dict)]


def local_folder(raw):
    if not isinstance(raw, str):
        return None
    p = Path(raw)
    if not p.is_absolute() or p.drive.upper() not in ("C:", "D:"):
        return None
    if p.is_dir():
        return p
    return None


def work_folder():
    # Start in an existing local Claude workspace. Claude enforces its usual
    # trust check. If the CLI requires any confirmation the reader stops.
    for p in sorted(SESSIONS.glob("*.json"), key=lambda f: f.name):
        row = read_small(p)
        if not isinstance(row, dict) or row.get("entrypoint") != "claude-desktop":
            continue
        folder = local_folder(row.get("cwd"))
        if folder:
            return folder
    history = DESKTOP / "claude-code-sessions"
    for p in sorted(
        history.glob("*/*/*.json"), key=lambda f: f.stat().st_mtime, reverse=True
    )[:10]:
        record = read_small(p)
        if isinstance(record, dict) and not record.get("isArchived"):
            folder = local_folder(record.get("cwd"))
            if folder:
                return folder
    return None


class UsageReader:
    def __init__(self, halt=None):
        self.halt = halt or Event()
        self.pty = None
        self.pid = None
        self.process = None
        self.ready = False

    def start(self):
        exe = desktop_cli()
        cwd = work_folder()
        if not exe or not cwd:
            raise FileNotFoundError("No local Claude workspace")
        self.screen = pyte.Screen(122, 46)
        self.stream = pyte.Stream(self.screen)
        self.pty = winpty.PTY(122, 46, backend=winpty.Backend.ConPTY)
        self.pty.spawn(
            str(exe),
            cwd=str(cwd),
            cmdline=f" --restricted --strict-mcp-config --name {HELPER_NAME} /usage",
        )
        self.pid = self.pty.pid
        self.process = psutil.Process(self.pid)
        self.ready = False

    def drain(self):
        for _ in range(80):
            chunk = self.pty.read(blocking=False)
            if not chunk:
                break
            self.stream.feed(chunk)
        return [s.strip() for s in self.screen.display if s.strip()]

    @staticmethod
    def safe_prompt(rows):
        view = "\n".join(rows).lower()
        return not any(
            s in view
            for s in (
                "trust this",
                "sign in",
                "permission required",
                "allow access",
                "esc to close",
                "do you want to",
                "enter to confirm",
            )
        ) and any(s in (">", "❯") for s in rows[-6:])

    def refresh(self):
        if self.pty and (not self.pty.isalive() or not self.ready):
            self.close()
        if self.pty:
            if not self.safe_prompt(self.drain()):
                self.close()
                return None
            self.ready = False
            self.pty.write("/usage")
            if self.halt.wait(0.25):
                return None
            # Only commit an exact slash command in our own, otherwise empty CLI.
            if not any(re.fullmatch(r"[❯>]\s*/usage", s) for s in self.drain()):
                self.close()
                return None
            self.pty.write("\r")
        else:
            self.start()
        deadline = monotonic() + 13
        candidate = None
        while (
            not self.halt.wait(0.09) and monotonic() < deadline and self.pty.isalive()
        ):
            rows = self.drain()
            low = "\n".join(rows).lower()
            if any(
                t in low
                for t in (
                    "trust this folder",
                    "trust the files",
                    "sign in to claude",
                    "confirm you trust",
                )
            ):
                break
            report = parse_usage(rows, time()) if "esc to close" in low else None
            if not report:
                candidate = None
                continue
            if candidate is None:
                candidate = monotonic()
                continue
            if monotonic() - candidate < 0.65:
                continue
            self.pty.write("\x1b")
            for _ in range(12):
                if self.halt.wait(0.11):
                    break
                if self.safe_prompt(self.drain()):
                    self.ready = True
                    break
            return report
        self.close()
        return None

    def close(self):
        p, self.pty = self.pty, None
        child, self.process = self.process, None
        self.ready = False
        try:
            if child and child.is_running():
                if p and p.isalive():
                    p.write("\x03")
                try:
                    child.wait(timeout=0.35)
                except psutil.TimeoutExpired:
                    if p and p.isalive():
                        p.write("\x03")
                    try:
                        child.wait(timeout=0.5)
                    except psutil.TimeoutExpired:
                        child.terminate()
        except (psutil.Error, winpty.WinptyError, RuntimeError, OSError):
            pass
        self.pid = None
