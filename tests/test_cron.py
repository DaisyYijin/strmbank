from __future__ import annotations

import unittest
from datetime import datetime

from app.cron import CronError, cron_matches, normalize_cron_expression


class CronTests(unittest.TestCase):
    def test_normalize_accepts_standard_five_fields_and_names(self) -> None:
        self.assertEqual(
            normalize_cron_expression(" */15 0 1 jan mon "),
            "*/15 0 1 JAN MON",
        )
        self.assertEqual(normalize_cron_expression(""), "")

    def test_invalid_expressions_are_rejected(self) -> None:
        for expression in (
            "* * * *",
            "* * * * * *",
            "60 * * * *",
            "* 24 * * *",
            "*/0 * * * *",
            "5-2 * * * *",
            "abc * * * *",
        ):
            with self.subTest(expression=expression):
                with self.assertRaises(CronError):
                    normalize_cron_expression(expression)

    def test_minute_hour_and_weekday_matching(self) -> None:
        self.assertTrue(
            cron_matches("*/15 * * * *", datetime(2026, 1, 5, 12, 30))
        )
        self.assertFalse(
            cron_matches("*/15 * * * *", datetime(2026, 1, 5, 12, 31))
        )
        self.assertTrue(
            cron_matches("30 4 * * *", datetime(2026, 1, 5, 4, 30))
        )
        self.assertFalse(
            cron_matches("30 4 * * *", datetime(2026, 1, 5, 4, 31))
        )
        # 2026-01-04 is Sunday; both 0 and 7 mean Sunday.
        self.assertTrue(cron_matches("0 0 * * 0", datetime(2026, 1, 4, 0, 0)))
        self.assertTrue(cron_matches("0 0 * * 7", datetime(2026, 1, 4, 0, 0)))
        self.assertFalse(cron_matches("0 0 * * 1", datetime(2026, 1, 4, 0, 0)))


if __name__ == "__main__":
    unittest.main()
