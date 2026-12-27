"""Read plan windows. No chat content, keys, estimates, or billing operations."""

import json
import os
import subprocess
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from threading import Event, Thread, Timer
from time import time
from types import SimpleNamespace

FIVE_HOURS, WEEK = 300, 10080

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ["LOCALAPPDATA"]) / "TiivooStudio"


class LocalOnly:
    """Default empty provider. Do not inspect any account or session files."""

    codex = claude = None
    activity = SimpleNamespace(latest=(SimpleNamespace(state="unknown"),) * 2)

    def start(self):
        pass

    def stop(self):
        pass


BRIDGE = HOME / ".work" / "claude-limits.json"


@dataclass(frozen=True)
class Window:
    minutes: int
    used: float
    reset: int | None = None

    @property
    def left(self):
        return 100 - self.used

    @property
    def label(self):
        if self.minutes % 1440 == 0:
            return f"{self.minutes // 1440}d"
        if self.minutes % 60 == 0:
            return f"{self.minutes // 60}h"
        return f"{self.minutes}m"


@dataclass(frozen=True)
class Report:
    source: str
    seen: float
    windows: tuple[Window, ...]

    def current(self, now):
        # A reset makes the last value unknown, never assume 100% available.
        ttl = 6 * 60 if self.source in ("Codex", "Claude /usage") else 20 * 60
        if not -5 <= now - self.seen < ttl:
            return ()
        return tuple(w for w in self.windows if w.reset is None or w.reset > now)


def number(x):
    return type(x) in (int, float) and -(10**14) <= x <= 10**14 and isfinite(x)


def window(minutes, used, reset=None):
    if type(minutes) is not int or not 1 <= minutes <= 525600:
        return None
    if not number(used) or not 0 <= used <= 100:
        return None
    if reset is not None and (type(reset) is not int or not 0 < reset < 32_503_680_000):
        return None
    return Window(minutes, used, reset)


def codex_report(raw, now):
    if not isinstance(raw, dict):
        return None
    buckets = raw.get("rateLimitsByLimitId")
    main = (
        buckets.get("codex")
        if isinstance(buckets, dict) and buckets
        else raw.get("rateLimits")
    )
    if not isinstance(main, dict) or main.get("limitId") not in ("codex", None):
        return None
    result = {}
    for key in ("primary", "secondary"):
        entry = main.get(key)
        if isinstance(entry, dict):
            w = window(
                entry.get("windowDurationMins"),
                entry.get("usedPercent"),
                entry.get("resetsAt"),
            )
            if w:
                result[w.minutes] = w
    if not result:
        return None
    return Report("Codex", now, tuple(result[k] for k in sorted(result)))


def claude_report(rate_limits, seen):
    if (
        not isinstance(rate_limits, dict)
        or not number(seen)
        or not 0 <= seen < 32_503_680_000
    ):
        return None
    result = []
    for key, duration in (("five_hour", FIVE_HOURS), ("seven_day", WEEK)):
        obj = rate_limits.get(key)
        if isinstance(obj, dict):
            w = window(duration, obj.get("used_percentage"), obj.get("resets_at"))
            if w:
                result.append(w)
    return Report("Claude Code", seen, tuple(result)) if result else None


def desktop_report(raw):
    # Observed locally in Claude Desktop. This file is not a public API.
    # Only use version 2, one workspace, and the last complete sample.
    if not isinstance(raw, dict) or raw.get("version") != 2:
        return None
    rows = raw.get("samples")
    if not isinstance(rows, list) or not rows or not isinstance(rows[-1], dict):
        return None
    last = rows[-1]
    org = last.get("org")
    if (
        not isinstance(org, str)
        or not org
        or any(not isinstance(s, dict) or s.get("org") != org for s in rows)
    ):
        return None
    stamp, usage = last.get("t"), last.get("u")
    if (
        not number(stamp)
        or not 0 <= stamp < 32_503_680_000_000
        or not isinstance(usage, dict)
    ):
        return None
    items = [
        window(FIVE_HOURS, usage.get("fh")),
        window(WEEK, usage.get("sd")),
    ]
    windows = tuple(w for w in items if w)
    return Report("Desktop snapshot", stamp / 1000, windows) if windows else None


def read_small(path):
    try:
        with path.open("rb") as file:
            data = file.read(1024 * 1024 + 1)
        if len(data) <= 1024 * 1024:
            return json.loads(data)
    except (OSError, ValueError, RecursionError):
        pass
    return None


def read_claude():
    history = Path(os.environ["APPDATA"]) / "Claude" / "plan-usage-history.json"
    snapshot = desktop_report(read_small(history))
    raw = read_small(BRIDGE)
    line = (
        claude_report(raw.get("rate_limits"), raw.get("observed"))
        if isinstance(raw, dict)
        else None
    )
    # Never splice windows from two different accounts or snapshots.
    return max(
        (r for r in (snapshot, line) if r and r.seen <= time() + 5),
        key=lambda r: r.seen,
        default=None,
    )


def read_codex():
    """Ask the installed CLI for just the limit response over private stdio."""
    exe = (
        Path(os.environ["LOCALAPPDATA"])
        / "Programs"
        / "OpenAI"
        / "Codex"
        / "bin"
        / "codex.exe"
    )
    proc = subprocess.Popen(
        [str(exe), "app-server", "--listen", "stdio://"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
        cwd=HOME,
    )
    timeout = Timer(15, proc.kill)
    timeout.daemon = True
    timeout.start()

    def send(item):
        proc.stdin.write(json.dumps(item).encode() + b"\n")
        proc.stdin.flush()

    try:
        send(
            {
                "id": 1,
                "method": "initialize",
                "params": {
                    "clientInfo": {
                        "name": "tiivoo_studio",
                        "title": "Tiivoo Studio",
                        "version": "1.0",
                    }
                },
            }
        )
        for line in proc.stdout:
            msg = json.loads(line)
            if not isinstance(msg, dict) or "error" in msg:
                break
            if msg.get("id") == 1:
                send({"method": "initialized", "params": {}})
                send(
                    {
                        "method": "account/rateLimits/read",
                        "id": 2,
                        "params": {"excludeResetCreditDetails": True},
                    }
                )
            elif msg.get("id") == 2:
                return codex_report(msg.get("result"), time())
    finally:
        try:
            proc.stdin.close()
            proc.wait(timeout=1.5)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
            proc.wait()
        finally:
            timeout.cancel()
            proc.stdout.close()
    return None


class Limits:
    """No provider calls on the hardware sampling thread or the BLE thread."""

    def __init__(self):
        from .agent_watch import Activity
        from .claude_live import UsageReader

        self.codex = self.claude = None
        self.halt = Event()
        self.reader = UsageReader(self.halt)
        self.activity = Activity(self.halt, self.reader)
        self.refreshes = [0, 0]
        self.workers = []

    def start(self):
        self.activity.start()
        for index, name in enumerate(("codex", "claude")):
            worker = Thread(
                target=self._loop,
                args=(index, name),
                name=name + " limits",
                daemon=True,
            )
            self.workers.append(worker)
            worker.start()

    def _loop(self, index, name):
        fetch = read_codex if index == 0 else self.reader.refresh
        due = 0
        previous = 0
        last_end = 0
        failed = 0
        try:
            while not self.halt.is_set():
                now = time()
                activity = self.activity.latest[index]
                # Recheck sooner on completion, with a floor between queries.
                if (
                    activity.last_end > last_end
                    and previous
                    and now - activity.last_end < 60
                    and not failed
                ):
                    due = min(due, max(previous + 60, now + 3))
                last_end = activity.last_end
                if now >= due or now < previous:
                    try:
                        report = fetch()
                    except Exception:  # noqa: BLE001 - provider errors must not halt the monitor
                        report = None
                        if index:
                            self.reader.close()
                    previous = time()
                    if report:
                        setattr(self, name, report)
                        self.refreshes[index] += 1
                        failed = 0
                    else:
                        failed += 1
                    interval = (
                        120 if not failed else min(300, 60 * 2 ** min(3, failed - 1))
                    )
                    due = previous + interval
                    if report:
                        for w in report.current(previous):
                            if w.reset:
                                due = min(due, max(previous + 30, w.reset + 2))
                if index and (
                    self.claude is None
                    or not self.claude.current(now)
                    or self.claude.source != "Claude /usage"
                ):
                    try:
                        other = read_claude()
                        if (
                            other
                            and other.current(now)
                            and (not self.claude or other.seen > self.claude.seen)
                        ):
                            self.claude = other
                    except (OSError, KeyError, ValueError):
                        self.claude = None
                self.halt.wait(1)
        finally:
            if index:
                self.reader.close()

    def stop(self):
        self.halt.set()
        if self.workers:
            self.workers[-1].join(timeout=2)
