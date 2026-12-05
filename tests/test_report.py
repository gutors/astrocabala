import os
import unittest
from datetime import datetime, timezone

from portal.natal import calculate_instant
from portal.report import POINT_LABELS, comments_page, elements_page, first_page, tikun_page


class ReportTests(unittest.TestCase):
    def test_first_page_uses_chart_and_escapes_personal_text(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, path)
        html = first_page(chart, 'Ana <Silva> %%LOCATION%%', '15 de julho de 1990, 10h30', 'Maceió, AL')
        self.assertIn('Mapa natal de Ana &lt;Silva&gt; %%LOCATION%%', html)
        self.assertIn('Principais aspectos', html)
        self.assertIn('Aquário / Leão', html)
        self.assertNotIn('<Silva>', html)
        self.assertNotIn('22 pontos no total', html)
        self.assertEqual(POINT_LABELS[0][0], 'ascendant')
        self.assertIn('class="map-details"', html)
        self.assertIn('<span class="rx">℞</span></span>Saturno', html)
        self.assertNotIn('′ ℞</dd>', html)
        # Aspectos usam símbolos de planetas, excluem Nodo Norte/Sul e seguem ordem Sol -> Plutão
        self.assertNotIn('Nodo Norte Oposição Nodo Sul', html)
        self.assertIn('title="Sol Conjunção Júpiter"', html)
        self.assertLess(
            html.index('title="Sol Quadratura Lua"'),
            html.index('title="Lua Quadratura Júpiter"'),
        )
        self.assertIn('<span class="aspect-planet" title="Saturno">♄<span class="rx">℞</span></span>', html)

    def test_elements_and_tikun_pages_render_full_details(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, path)
        el_html = elements_page(chart)
        self.assertIn('22 pontos no total', el_html)
        self.assertIn('Leitura e recomendações práticas', el_html)
        self.assertIn('class="el-icon"', el_html)
        self.assertNotIn('efetiv', el_html.lower())
        custom_el_html = elements_page(
            chart,
            'Fogo — Excesso (12 pontos)\nResumo de fogo.\nRecomendações práticas:\n- Respirar fundo.',
        )
        self.assertIn('class="el-rec-card"', custom_el_html)
        self.assertIn('Fogo — Excesso (12 pontos)', custom_el_html)
        self.assertIn('class="el-rec-sub"', custom_el_html)
        tikun_html = tikun_page(chart, 'Observação do astrólogo.')
        self.assertIn('<h1>Tikun - Conserto da Alma</h1>', tikun_html)
        self.assertIn('O que é o Tikun (Conserto da Alma)?', tikun_html)
        self.assertIn('☊', tikun_html)
        self.assertIn('☋', tikun_html)
        self.assertIn('Em hebraico:', tikun_html)
        self.assertIn('Tikun em Aquário (Correção de Leão)', tikun_html)
        self.assertIn('Nodo Sul em Leão · O passado e os padrões que repetimos', tikun_html)
        self.assertIn('Nodo Norte em Aquário · A correção para o futuro', tikun_html)
        self.assertIn('background:#fbe8e6', tikun_html)
        self.assertIn('background:#fdf5da', tikun_html)
        self.assertIn('Observação do astrólogo.', tikun_html)

    def test_comments_page_shows_sign_and_point_descriptions(self):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            self.skipTest('arquivos Swiss não configurados')
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, path)
        html = comments_page(
            chart,
            [
                {'title': 'Sol', 'text': 'Leitura do Sol.'},
                {'title': 'Lua', 'text': 'Leitura da Lua.'},
                {'title': 'Ascendente', 'text': 'Leitura do Ascendente.'},
            ],
        )
        self.assertIn('Tríade da Personalidade', html)
        self.assertIn('Câncer', html)
        self.assertIn('Áries', html)
        self.assertIn('Libra', html)
        self.assertIn('class="comment-sign-sym"', html)
        self.assertIn('<span class="symbol-text">♋</span>', html)
        self.assertIn('<span class="symbol-text">♈</span>', html)
        self.assertIn('<span class="symbol-text">♎</span>', html)
        self.assertIn('O Sol representa a sua essência', html)
        self.assertIn('A Lua representa o seu mundo emocional', html)
        self.assertIn('O Ascendente representa a sua porta de entrada no mundo', html)
