import os
import unittest
from datetime import datetime, timezone

from portal.natal import calculate_instant
from portal.report import first_page


class ReportTests(unittest.TestCase):
    def test_first_page_uses_chart_and_escapes_personal_text(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, path)
        html = first_page(chart, 'Ana <Silva> %%LOCATION%%', '15 de julho de 1990, 10h30', 'Maceió, AL')
        self.assertIn('Mapa natal de Ana &lt;Silva&gt; %%LOCATION%%', html)
        self.assertIn('22 pontos no total', html)
        self.assertIn('Aquário / Leão', html)
        self.assertNotIn('<Silva>', html)
