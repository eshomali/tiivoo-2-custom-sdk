"""Offline event, freshness, status priority and CLI output checks."""

import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

from studio.agent_watch import (
    HELPER_NAME,
    ClaudeWatch,
    Events,
    aggregate,
    claude_state,
)
from studio.claude_live import UsageReader, parse_usage
from studio.plan_limits import WEEK, Window

NOW = int(datetime(2026, 12, 26, 20, 0, tzinfo=UTC).timestamp())


def event(kind_name, **fields):
    kind = (
        "response_item"
        if kind_name in ("function_call", "function_call_output", "message")
        else "event_msg"
    )
    return (
        json.dumps(
            {
                "timestamp": "2026-12-26T20:00:00.000Z",
                "ordinal": 1,
                "type": kind,
                "payload": {"type": kind_name, **fields},
            },
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )


class StatusTests(unittest.TestCase):
    def test_codex_request_replied_and_finished(self):
        reader = Events()
        reader.feed(event("task_started"))
        self.assertEqual(reader.state, "working")
        reader.feed(
            event(
                "function_call",
                name_in_data="request_user_input_async",
                arguments="other",
            )
        )
        self.assertEqual(reader.state, "working")
        reader.feed(event("function_call", tool="other"))
        reader.feed(
            event("function_call", name="request_user_input_async", call_id="abc")
        )
        reader.feed(event("function_call_output", call_id="abc", output="accepted"))
        self.assertEqual(reader.state, "waiting")
        reader.feed(event("message", role="user"))
        self.assertEqual(reader.state, "working")
        reader.feed(event("task_complete"))
        self.assertEqual(aggregate([reader.record(NOW)], NOW).state, "done")
        self.assertEqual(aggregate([reader.record(NOW + 310)], NOW + 310).state, "idle")

    def test_permissions_and_cancel(self):
        reader = Events()
        reader.feed(event("exec_approval_request"))
        self.assertEqual(reader.state, "waiting")
        reader.feed(event("exec_approval_response"))
        self.assertEqual(reader.state, "working")
        reader.feed(event("turn_aborted"))
        self.assertEqual(reader.state, "stopped")

    def test_partial_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "turn.jsonl"
            partial = event("task_complete")
            path.write_bytes(
                event("task_started")
                + event("item_completed", unused="x" * 10000)
                + partial[:-3]
            )
            reader = Events()
            reader.read(path)
            self.assertEqual(reader.state, "working")
            with path.open("ab") as file:
                file.write(partial[-3:])
            reader.read(path)
            self.assertEqual(reader.state, "done")
            self.assertEqual(reader.offset, path.stat().st_size)

    def test_priority_and_timeout(self):
        r = aggregate(
            [("working", NOW), ("working", NOW), ("waiting", NOW), ("done", NOW)], NOW
        )
        self.assertEqual((r.state, r.waiting, r.working), ("waiting", 1, 2))
        e = Events()
        e.feed(event("task_started"))
        self.assertEqual(e.record(NOW + 4000)[0], "idle")

    def test_claude_transitions(self):
        w = ClaudeWatch()
        self.assertEqual(w.merge({1: ("idle", 0)}, NOW).state, "idle")
        self.assertEqual(w.merge({1: ("working", 0)}, NOW + 2).state, "working")
        self.assertEqual(w.merge({1: ("waiting", 0)}, NOW + 4).state, "waiting")
        self.assertEqual(w.merge({1: ("idle", 0)}, NOW + 6).state, "done")
        self.assertEqual(w.merge({1: ("idle", 0)}, NOW + 320).state, "idle")
        self.assertEqual(claude_state({"state": "blocked"}), "waiting")
        self.assertEqual(claude_state({"status": "busy"}), "working")
        self.assertEqual(claude_state({"state": "failed"}), "failed")

    def test_skip_readers(self):
        cw = ClaudeWatch()
        with (
            patch("studio.agent_watch.desktop_cli", return_value=None),
            patch(
                "studio.agent_watch.list_agents",
                return_value=[
                    {"pid": 10, "status": "waiting", "name": HELPER_NAME},
                    {"pid": 11, "status": "busy"},
                    {"pid": 12, "status": "idle"},
                ],
            ),
        ):
            cw.refresh(11)
        self.assertEqual(cw.snapshot, {12: "idle"})


class ClaudeUsageTests(unittest.TestCase):
    data: ClassVar[list[str]] = [
        "Current week (all models)",
        "████ 100% used",
        "Resets Dec 30, 3pm (America/New_York) · day 4 of 7",
        "Current week (Fable)",
        "┃ 0% used",
        "Resets Dec 30, 3pm (America/New_York)",
        "Usage credits",
        "24% used",
    ]

    def test_all_models_only(self):
        r = parse_usage(self.data, NOW)
        self.assertEqual(r.windows, (Window(WEEK, 100, 1798660800),))
        self.assertEqual(r.windows[0].left, 0)
        self.assertIsNone(parse_usage(self.data[3:], NOW))
        self.assertIsNone(
            parse_usage(["Current week (all models)"] + self.data[3:], NOW)
        )

    def test_stale_unavailable(self):
        for note in [
            "Refreshing usage…",
            "As of 2:00 PM",
            "rate limited",
            "failed to load usage",
        ]:
            self.assertIsNone(parse_usage(self.data + [note], NOW))
        self.assertIsNone(parse_usage(["Current week", "200% used"], NOW))
        self.assertFalse(UsageReader.safe_prompt(["trust this folder", ">"]))
        self.assertFalse(
            UsageReader.safe_prompt(["Continue?", "Enter to confirm", ">"])
        )

    def test_both_windows_and_year_rollover(self):
        r = parse_usage(
            [
                "Current session",
                "50.1% used",
                "Resets 4:30pm (America/New_York)",
                "Current week",
                "97% remaining",
                "Resets Jan 2, 8am (America/New_York)",
            ],
            NOW,
        )
        self.assertEqual(r.windows[0], Window(300, 50.1, NOW + 5400))
        self.assertEqual(r.windows[1].used, 3)
        self.assertEqual(datetime.fromtimestamp(r.windows[1].reset, UTC).year, 2027)
