import os
import unittest
import json
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET

from portal.domain import element_score
from portal.report import elements_page, first_page
from portal.service import calculate_range
from portal.wheel import wheel_svg


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not cls.path:
            raise unittest.SkipTest('arquivos Swiss não configurados')
        cls.location = {'name': 'Maceió', 'region': 'AL', 'country': 'Brasil', 'latitude': -9.665,
                        'longitude': -35.735, 'timezone': 'America/Maceio', 'source': 'IBGE', 'source_version': 'teste'}

    def test_unknown_day_omits_angles_and_shows_moon_crossing(self):
        start = datetime(1990, 7, 15)
        chart = calculate_range(start, start + timedelta(days=1), self.location, self.path, unknown=True)
        self.assertIsNone(chart['points']['ascendant'])
        self.assertIsNone(chart['points']['midheaven'])
        self.assertIsNone(chart['houses'])
        self.assertEqual(chart['points']['moon']['possible_signs'], ['aries', 'taurus'])
        self.assertIsNone(chart['points']['moon']['sign'])
        self.assertIsNone(chart['points']['north_node']['sign'])
        self.assertIsNone(chart['points']['south_node']['sign'])
        self.assertEqual(chart['points']['north_node']['possible_signs'], ['aquarius'])
        score = element_score({key: value['sign'] for key, value in chart['points'].items() if value})
        self.assertEqual(score['confirmed'], 14)
        self.assertIn('north_node', score['pending'])
        html = first_page(chart, 'Ana', '15 de julho de 1990', 'Maceió, AL')
        el_html = elements_page(chart)
        self.assertIn('Pontuação parcial: 14 de 22 pontos', el_html)
        self.assertIn('Pendente (amostras: Aquário)', html)
        self.assertIn('os extremos indicados são amostrados', html)
        self.assertNotIn('%%UNCERTAINTY_NOTE%%', html)
        root = ET.fromstring(wheel_svg(chart))
        ns = {'s': 'http://www.w3.org/2000/svg'}
        self.assertFalse([node for node in root.findall('s:text', ns) if 'planet' in node.get('class', '').split()])

    def test_documented_single_offset_requires_full_window_coverage(self):
        start = datetime(1960, 1, 1, 10)
        with self.assertRaises(ValueError):
            calculate_range(start, start + timedelta(hours=2), self.location, self.path,
                            historical_review={'kind': 'correction', 'offset_seconds': -10800, 'source': 'Registro'})

    def test_two_documented_offsets_cover_separate_segments(self):
        start, split, end = datetime(1960, 1, 1, 10), datetime(1960, 1, 1, 11), datetime(1960, 1, 1, 12)
        review = {'kind': 'corrections', 'segments': [
            {'start': start, 'end': split, 'offset_seconds': -7200, 'source': 'Fonte A'},
            {'start': split, 'end': end, 'offset_seconds': -10800, 'source': 'Fonte B'}]}
        chart = calculate_range(start, end, self.location, self.path, historical_review=review)
        self.assertEqual([segment['offset_seconds'] for segment in chart['birth']['offset_segments']], [-7200, -10800])
        self.assertEqual(len(chart['utc_window']['segments']), 2)
        json.dumps(chart)

    def test_approximate_window_exposes_angle_and_house_variation(self):
        start, end = datetime(1990, 7, 15, 10, 30), datetime(1990, 7, 15, 12, 30)
        chart = calculate_range(start, end, self.location, self.path)
        self.assertEqual(chart['uncertainty'], 'approximate')
        self.assertIsNone(chart['points']['north_node']['sign'])
        self.assertIsNone(chart['points']['south_node']['sign'])
        self.assertEqual(len(chart['house_ranges']), 12)
        self.assertLess(chart['house_ranges'][0]['minimum'], chart['house_ranges'][0]['maximum'])
        self.assertIn('libra', chart['points']['ascendant']['possible_signs'])
        self.assertIn('scorpio', chart['points']['ascendant']['possible_signs'])
        self.assertIsNone(chart['points']['ascendant']['sign'])
