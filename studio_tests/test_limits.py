"""Offline usage adapter, display and privacy checks."""

import unittest

from studio.plan_limits import (
    FIVE_HOURS,
    WEEK,
    Window,
    claude_report,
    codex_report,
    desktop_report,
)
from studio.studio_ui import remaining

NOW = 1798314300


class ReadingTests(unittest.TestCase):
    def test_codex_weekly_primary_by_duration(self):
        obj = {
            "primary": {
                "windowDurationMins": 10080,
                "usedPercent": 2,
                "resetsAt": NOW + 5000,
            }
        }
        result = codex_report(
            {"rateLimits": {"primary": {}}, "rateLimitsByLimitId": {"codex": obj}}, NOW
        )
        self.assertEqual(result.current(NOW), (Window(WEEK, 2, NOW + 5000),))
        self.assertNotIn(FIVE_HOURS, [w.minutes for w in result.current(NOW)])
        self.assertEqual(remaining(result.current(NOW)[0].left), "98%")
        self.assertFalse(result.current(NOW + 361))
        self.assertIsNone(codex_report({"rateLimitsByLimitId": {"misc": obj}}, NOW))
        self.assertEqual(codex_report({"rateLimits": obj}, NOW), result)

    def test_missing_and_invalid_values(self):
        for bad in [None, True, "9", 101, -1, float("nan"), float("inf"), 2**4096]:
            self.assertIsNone(
                claude_report({"seven_day": {"used_percentage": bad}}, NOW)
            )
        self.assertIsNone(
            codex_report({"rateLimits": {"primary": {"usedPercent": 90}}}, NOW)
        )
        self.assertIsNone(
            claude_report(
                {"five_hour": {"used_percentage": 42, "resets_at": "never"}}, NOW
            )
        )
        self.assertEqual(remaining(0), "0%")
        self.assertEqual(remaining(0.2), "<1%")
        self.assertEqual(remaining(99.97), ">99%")
        self.assertEqual(remaining(100), "100%")

    def test_rolling_reset_and_freshness(self):
        result = claude_report(
            {
                "five_hour": {"used_percentage": 100, "resets_at": NOW + 46},
                "seven_day": {"used_percentage": 0},
            },
            NOW,
        )
        self.assertEqual([w.left for w in result.current(NOW)], [0, 100])
        self.assertEqual(result.current(NOW + 46), (Window(WEEK, 0),))
        self.assertFalse(result.current(NOW + 1200))
        self.assertFalse(result.current(NOW - 30))

    def test_desktop_data(self):
        entry = {"org": "test", "t": NOW * 1000, "u": {"sd": 90, "fh": 42}}
        raw = {"version": 2, "samples": [entry]}
        r = desktop_report(raw)
        self.assertEqual(r.current(NOW), (Window(FIVE_HOURS, 42), Window(WEEK, 90)))
        self.assertFalse(r.current(NOW + 3600))
        self.assertIsNone(desktop_report({**raw, "version": 7}))
        self.assertIsNone(
            desktop_report({**raw, "samples": [entry, {**entry, "org": "other"}]})
        )
        self.assertIsNone(desktop_report({**raw, "samples": [{}]}))
