"""Fold local lifecycle events into a small, content-free status for each app."""

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Thread
from time import time

import psutil

from .claude_live import HELPER_NAME, SESSIONS, desktop_cli, list_agents
from .plan_limits import read_small

DONE_SECONDS = 300
STALE_SECONDS = 3600
TAIL_SIZE = 4 * 1024 * 1024
END = {
    "task_complete": "done",
    "turn_completed": "done",
    "turn_aborted": "stopped",
    "task_cancelled": "stopped",
    "task_failed": "failed",
}
ASK = {
    "request_user_input",
    "request_user_input_async",
    "request_permissions",
    "exec_approval_request",
    "apply_patch_approval_request",
    "elicitation_request",
    "user_input_requested",
    "request_user_input_event",
    "approval_requested",
}
ANSWER = {
    "user_message",
    "user_input_response",
    "approval_response",
    "elicitation_response",
    "exec_approval_response",
    "apply_patch_approval_response",
}
LABELS = {
    "waiting": "Waiting for you",
    "working": "Working",
    "done": "Finished",
    "idle": "Idle",
    "unknown": "No signal",
    "stopped": "Stopped",
    "failed": "Failed",
}


@dataclass(frozen=True)
class Status:
    state: str = "unknown"
    working: int = 0
    waiting: int = 0
    last_end: float = 0
    last_result: str = ""

    @property
    def label(self):
        n = self.waiting if self.waiting else self.working
        return LABELS[self.state] + (f" ({n})" if n > 1 else "")


def aggregate(records, now, available=True):
    working = waiting = 0
    last = 0
    result = ""
    for state, stamp in records:
        if state == "working":
            working += 1
        elif state == "waiting":
            waiting += 1
        elif (
            state in ("done", "stopped", "failed")
            and 0 < stamp <= now + 5
            and stamp > last
        ):
            last = stamp
            result = state
    if waiting:
        state = "waiting"
    elif working:
        state = "working"
    elif result and now - last < DONE_SECONDS:
        state = result
    else:
        state = "idle" if available else "unknown"
    return Status(state, working, waiting, last, result)


# Match just the envelope, no transcript text parsing or prompt classification.
HEADER = re.compile(
    rb'^\{"timestamp":"([^"]{10,40})",[^{}]{0,130}"type":"(response_item|event_msg)","payload":\{"type":"([a-z_]+)"'
)
NAME = re.compile(rb'(?<!\\)"name":"([a-z_./]+)"')
CALL = re.compile(rb'(?<!\\)"call_id":"([a-zA-Z0-9_-]+)"')


class Events:
    def __init__(self):
        self.state = "idle"
        self.when = 0
        self.pending = None
        self.offset = 0

    def feed(self, header):
        match = HEADER.match(header)
        if not match:
            return
        try:
            stamp = datetime.fromisoformat(match[1].decode("ascii")).timestamp()
        except (ValueError, OverflowError, OSError):
            return
        name = match[3].decode("ascii")
        if name in END:
            self.state, self.pending = END[name], None
        elif name in ("task_started", "turn_started"):
            self.state, self.pending = "working", None
        elif name in ASK:
            self.state = "waiting"
        elif name in ANSWER or (name == "message" and b'"role":"user"' in header[:300]):
            self.state, self.pending = "working", None
        elif name == "function_call":
            matched = NAME.search(header)
            if matched and matched[1].decode("ascii").split(".")[-1] in ASK:
                self.state = "waiting"
                entry = CALL.search(header)
                self.pending = (
                    entry[1] if entry and not matched[1].endswith(b"_async") else None
                )
            elif self.state == "idle":
                self.state = "working"
        elif name == "function_call_output" and self.pending:
            entry = CALL.search(header)
            if entry and entry[1] == self.pending:
                self.state, self.pending = "working", None
        elif name == "item_completed" and b'"type":"UserMessage"' in header[:240]:
            self.state, self.pending = "working", None
        elif name in ("item_completed", "token_count"):
            # On first launch a long turn's start may be outside the tail.
            if self.state == "idle":
                self.state = "working"
            elif self.state not in ("working", "waiting"):
                return
        else:
            return
        self.when = stamp

    def read(self, path):
        size = path.stat().st_size
        if self.offset == size:
            return
        if size < self.offset or size - self.offset > TAIL_SIZE:
            self.__init__()
        start = max(self.offset, size - TAIL_SIZE)
        with path.open("rb") as stream:
            stream.seek(start)
            if start != self.offset:
                stream.readline(TAIL_SIZE)
                self.offset = stream.tell()
            while stream.tell() < size:
                header = stream.readline(4096)
                if not header:
                    break
                tail = header
                while tail and not tail.endswith(b"\n"):
                    tail = stream.readline(65536)
                if not tail:
                    break  # a writer may still be appending this event
                self.feed(header)
                self.offset = stream.tell()

    def record(self, now):
        state = self.state
        if (
            self.when > now + 5
            or state in ("working", "waiting")
            and now - self.when > STALE_SECONDS
        ):
            state = "idle"
        return state, self.when


class CodexWatch:
    def __init__(self, root=None):
        self.root = root or Path.home() / ".codex"
        self.sessions = (self.root / "sessions").resolve()
        self.files = {}
        self.checked = 0

    def discover(self, now):
        db = self.root / "state_5.sqlite"
        with_db = sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=0.18)
        try:
            rows = with_db.execute(
                "SELECT rollout_path FROM threads WHERE archived=0 AND updated_at_ms>? ORDER BY updated_at_ms DESC LIMIT 32",
                (int((now - 86400) * 1000),),
            ).fetchall()
        finally:
            with_db.close()
        current = {}
        for (name,) in rows:
            if not isinstance(name, str) or not name.endswith(".jsonl"):
                continue
            p = Path(name.removeprefix("\\\\?\\")).resolve()
            if not p.is_relative_to(self.sessions) or not p.is_file():
                continue
            current[p] = self.files.get(p) or Events()
        self.files = current
        self.checked = now

    def sample(self, now):
        if now - self.checked >= 2 or self.checked > now:
            self.discover(now)
        states = []
        for path, reader in self.files.items():
            try:
                reader.read(path)
                states.append(reader.record(now))
            except OSError:
                continue
        return aggregate(states, now, not self.files or bool(states))


def claude_state(row):
    phase = row.get("state")
    state = row.get("status")
    if phase == "blocked" or state == "waiting":
        return "waiting"
    if phase in ("failed", "stopped", "done"):
        return phase
    if state == "busy" or phase == "working":
        return "working"
    return "idle"


class ClaudeWatch:
    def __init__(self):
        self.snapshot = None
        self.seen_at = 0
        self.previous = {}
        self.terminal = ("idle", 0)

    def refresh(self, exclude):
        rows = list_agents(desktop_cli())
        clean = {}
        for row in rows:
            pid = row.get("pid")
            if (pid and pid == exclude) or row.get("name") == HELPER_NAME:
                continue
            key = pid or row.get("id")
            if isinstance(key, (int, str)):
                clean[key] = claude_state(row)
        self.snapshot = clean
        self.seen_at = time()

    def merge(self, rows, now, available=True):
        entries = []
        for key, (state, stamp) in rows.items():
            prior = self.previous.get(key)
            if state == "idle" and prior in ("working", "waiting"):
                self.terminal = ("done", now)
            elif state in ("done", "stopped", "failed") and prior and state != prior:
                self.terminal = (state, now)
            if state == "idle" and stamp and now - stamp < DONE_SECONDS:
                entries.append(("done", stamp))
            elif state in ("waiting", "working"):
                entries.append((state, stamp))
        self.previous = {k: v[0] for k, v in rows.items()}
        return aggregate([self.terminal, *entries], now, available)

    def sample(self, now, exclude):
        fresh = self.snapshot is not None and 0 <= now - self.seen_at < 100
        rows = {}
        if fresh:
            for key, state in self.snapshot.items():
                if key == exclude:
                    continue
                if isinstance(key, int) and not psutil.pid_exists(key):
                    continue
                rows[key] = (state, 0)
        # Desktop writes the same status on each transition. Overlay just its
        # live PID records between the less frequent official agent listings.
        for path in SESSIONS.glob("*.json"):
            if not path.stem.isdecimal():
                continue
            pid = int(path.stem)
            if pid == exclude or not 0 < pid < 2**31:
                continue
            row = read_small(path)
            if (
                not isinstance(row, dict)
                or row.get("pid") != pid
                or row.get("name") == HELPER_NAME
            ):
                continue
            try:
                if psutil.Process(pid).name().lower() != "claude.exe":
                    continue
            except psutil.Error:
                continue
            if row.get("status") not in ("busy", "waiting", "idle"):
                continue
            stamp = row.get("statusUpdatedAt")
            if type(stamp) is not int or not row.get("promptedAt"):
                stamp = 0
            state = claude_state(row)
            if row.get("kind") == "background" and pid in rows and state == "idle":
                continue
            rows[pid] = (state, stamp / 1000)
        return self.merge(rows, now, fresh or bool(rows))


class Activity:
    def __init__(self, halt, reader):
        self.halt = halt
        self.reader = reader
        self.codex = CodexWatch()
        self.claude = ClaudeWatch()
        self.latest = (Status(), Status())

    def start(self):
        for call in (self._agents, self._live):
            Thread(target=call, name=call.__name__, daemon=True).start()

    def _agents(self):
        while not self.halt.is_set():
            try:
                self.claude.refresh(self.reader.pid)
            except Exception:  # noqa: BLE001 - use available registry data
                self.claude.seen_at = 0
            self.halt.wait(45)

    def _live(self):
        while not self.halt.is_set():
            now = time()
            try:
                codex = self.codex.sample(now)
            except (OSError, sqlite3.Error, ValueError, RuntimeError):
                codex = Status()
            try:
                claude = self.claude.sample(now, self.reader.pid)
            except (OSError, ValueError, TypeError, OverflowError):
                claude = Status()
            self.latest = (codex, claude)
            self.halt.wait(0.75)
