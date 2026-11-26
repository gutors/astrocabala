import os
import unittest
from datetime import datetime

from portal.service import calculate_exact


class ServiceTests(unittest.TestCase):
    def test_exact_birth_includes_timezone_provenance_and_historical_warning(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        location = {'name': 'São Paulo', 'region': 'SP', 'country': 'Brasil', 'latitude': -23.55,
                    'longitude': -46.63, 'timezone': 'America/Sao_Paulo', 'source': 'IBGE', 'source_version': 'teste'}
        chart = calculate_exact(datetime(2018, 12, 1, 12), location, path)
        self.assertEqual(chart['utc'], '2018-12-01T14:00:00+00:00')
        self.assertEqual(chart['birth']['timezone_rules']['version'], '2025.2')
        historical = calculate_exact(datetime(1960, 12, 1, 12), location, path)
        self.assertTrue(historical['birth']['historical_review_required'])
        reviewed = calculate_exact(datetime(1960, 12, 1, 12), location, path,
                                   historical_review={'kind': 'correction', 'offset_seconds': -10800, 'source': 'Fonte consultada'})
        self.assertEqual(reviewed['utc'], '1960-12-01T15:00:00+00:00')
        self.assertFalse(reviewed['birth']['historical_review_required'])
