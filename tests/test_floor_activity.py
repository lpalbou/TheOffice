import unittest
from datetime import datetime, timezone
from theoffice.usage_stats import activity_periods


class FloorActivity(unittest.TestCase):
    def test_today_and_rolling_week_use_completion_times(self):
        at = datetime(2026, 11, 13, 12, tzinfo=timezone.utc)
        tasks = [dict(state='done', solved_at='2026-11-13T03:00:00+00:00'),
                 dict(state='done', solved_at='2026-11-08T03:00:00+00:00'),
                 dict(state='done', solved_at='2026-11-01T03:00:00+00:00'),
                 dict(state='ongoing', solved_at='2026-11-13T03:00:00+00:00'),
                 dict(state='done')]
        runs = {'today': dict(status='completed', finished='2026-11-13T01:00:00+00:00'),
                'week': dict(status='completed', finished='2026-11-09T01:00:00+00:00'),
                'failed': dict(status='failed', finished='2026-11-13T01:00:00+00:00')}
        result = activity_periods(tasks, runs, at)
        self.assertEqual(result['today'], dict(solved=1, runs=1))
        self.assertEqual(result['week'], dict(solved=2, runs=2))


if __name__ == '__main__': unittest.main()
