import unittest
from datetime import date, datetime, timedelta, timezone

from portal.civil_time import civil_day_window, offset_segments, resolve_window, validate_corrections


class TimeWindowTests(unittest.TestCase):
    def test_civil_day_has_23_hours_on_sao_paulo_spring_transition(self):
        start, end = civil_day_window(date(2018, 11, 4), 'America/Sao_Paulo')
        self.assertEqual(start, datetime(2018, 11, 4, 3, tzinfo=timezone.utc))
        self.assertEqual(end - start, timedelta(hours=23))

    def test_transition_window_records_both_offsets(self):
        start, end = civil_day_window(date(2019, 2, 16), 'America/Sao_Paulo')
        segments = offset_segments(start, end, 'America/Sao_Paulo')
        self.assertEqual([segment['offset_seconds'] for segment in segments], [-7200, -10800])
        self.assertEqual(segments[0]['end_utc'], datetime(2019, 2, 17, 2, tzinfo=timezone.utc))
        self.assertEqual(segments[0]['end_utc'], segments[1]['start_utc'])
        self.assertEqual(end - start, timedelta(hours=25))

    def test_ambiguous_and_nonexistent_limits_require_choice(self):
        with self.assertRaises(ValueError):
            resolve_window(datetime(2019, 2, 16, 23, 30), datetime(2019, 2, 17, 1), 'America/Sao_Paulo')
        start, _ = resolve_window(datetime(2019, 2, 16, 23, 30), datetime(2019, 2, 17, 1), 'America/Sao_Paulo',
                                  selected_start=datetime(2019, 2, 17, 2, 30, tzinfo=timezone.utc))
        self.assertEqual(start, datetime(2019, 2, 17, 2, 30, tzinfo=timezone.utc))
        with self.assertRaises(ValueError):
            resolve_window(datetime(2018, 11, 4, 0, 30), datetime(2018, 11, 4, 2), 'America/Sao_Paulo')

    def test_documented_offsets_must_cover_entire_window(self):
        start, middle, end = datetime(1950, 1, 1), datetime(1950, 1, 1, 12), datetime(1950, 1, 2)
        segments = [{'start': start, 'end': middle, 'offset_seconds': -7200, 'source': 'Fonte A'},
                    {'start': middle, 'end': end, 'offset_seconds': -10800, 'source': 'Fonte B'}]
        self.assertEqual(validate_corrections(segments, start, end), segments)
        with self.assertRaises(ValueError):
            validate_corrections(segments[:1], start, end)
        with self.assertRaises(ValueError):
            validate_corrections([{**segments[0], 'end': end, 'source': ''}], start, end)
