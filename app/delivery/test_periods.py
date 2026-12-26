from datetime import date, time
from django.test import SimpleTestCase
from .periods import bounds, duration


class PeriodTests(SimpleTestCase):
    def test_calendar(self):
        self.assertEqual(bounds({"period": "week", "on": "2026-01-01"}),
                         (date(2025, 12, 29), date(2026, 1, 4)))
        self.assertEqual(bounds({"on": "2024-02-14"})[1], date(2024, 2, 29))
        with self.assertRaises(ValueError):
            bounds({"period": "custom", "from": "2026-01-02", "to": "2026-01-01"})

    def test_midnight_and_zero(self):
        self.assertEqual(duration(time(22, 30), time(1), None), 150)
        self.assertEqual(duration(time(22), time(1), 0), 0)
        self.assertIsNone(duration(time(22), None, None))
