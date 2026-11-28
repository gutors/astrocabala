import os
import re
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from portal.app import create_app
from portal.astrocartography import DEFAULT_BODIES, calculate_astrocartography, normalize_longitude
from portal.astrocartography_svg import render_map_svg
from portal.locations import search
from portal.service import calculate_exact

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
EPHE = ROOT / os.environ.get('SWISS_EPHEMERIS_PATH', 'data/ephe')
MAPS = DATA / 'maps'
MACEIO = {
    'name': 'Maceió',
    'region': 'AL',
    'country': 'Brasil',
    'latitude': -9.665,
    'longitude': -35.735,
    'timezone': 'America/Maceio',
    'source': 'IBGE',
    'source_version': 'teste',
}


class AstrocartographyS1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (DATA / 'catalog.sqlite').exists() or not (EPHE / 'sepl_18.se1').exists():
            raise unittest.SkipTest('catálogo e efemérides locais não configurados')
        cls.exact_chart = calculate_exact(datetime(1990, 7, 15, 10, 30), MACEIO, EPHE)

    def app_client(self, with_maps=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        (path / 'catalog.sqlite').symlink_to(DATA / 'catalog.sqlite')
        (path / 'ephe').symlink_to(EPHE)
        if with_maps and MAPS.exists():
            (path / 'maps').symlink_to(MAPS)
        app = create_app(path)
        app.testing = True
        client = app.test_client()
        initial = client.get('/')
        token = re.search(rb'name="csrf" value="([^"]+)"', initial.data).group(1).decode()
        return client, token, path

    def create_case(self, client, token, **overrides):
        place = next(
            item
            for item in search(DATA / 'catalog.sqlite', 'maceio')
            if item['source'] == 'IBGE' and item['region'] == 'AL'
        )
        payload = {
            'csrf': token,
            'name': 'Pessoa Astro',
            'birth_date': '1990-07-15',
            'birth_time': '10:30',
            'location_id': place['id'],
            'question': 'Onde morar?',
        }
        response = client.post('/calcular', data={**payload, **overrides})
        self.assertEqual(response.status_code, 302)
        return response.location

    def test_criteria_1_and_2_edit_link_and_uncertainty_rejection(self):
        client, token, _ = self.app_client()
        exact_url = self.create_case(client, token)
        exact_html = client.get(exact_url).get_data(as_text=True)
        self.assertIn(f'href="{exact_url}/astrocartografia"', exact_html)
        self.assertIn('Astrocartografia', exact_html)
        self.assertEqual(client.get(f'{exact_url}/astrocartografia').status_code, 200)

        for certainty in ('approximate', 'unknown'):
            extra = {'end_time': '12:30'} if certainty == 'approximate' else {}
            uncertain_url = self.create_case(client, token, time_certainty=certainty, **extra)
            uncertain_html = client.get(uncertain_url).get_data(as_text=True)
            self.assertIn('exige horário exato', uncertain_html)
            self.assertNotIn(f'href="{uncertain_url}/astrocartografia"', uncertain_html)
            resp = client.get(f'{uncertain_url}/astrocartografia')
            self.assertEqual(resp.status_code, 400)
            self.assertIn('exige horário exato', resp.get_data(as_text=True))

    def test_criteria_3_and_4_defaults_and_method_descriptions(self):
        client, token, _ = self.app_client()
        url = self.create_case(client, token)
        html = client.get(f'{url}/astrocartografia').get_data(as_text=True)
        self.assertIn('método <code>in_mundo</code>', html)
        self.assertIn('Astro.com', html)
        self.assertIn('mapa relocado', html)
        self.assertRegex(html, r'name="method" value="in_mundo"\s+checked')
        for body in DEFAULT_BODIES:
            self.assertRegex(html, f'name="bodies" value="{body}"\\s+checked')
        for node in ('north_node', 'south_node'):
            self.assertIn(f'name="bodies" value="{node}"', html)
            self.assertNotRegex(html, f'name="bodies" value="{node}"\\s+checked')

    def test_criterion_5_in_mundo_vs_zodiacal_accuracy_and_route(self):
        in_mundo = calculate_astrocartography(self.exact_chart, EPHE, method='in_mundo', bodies=['sun', 'pluto'])
        zodiacal = calculate_astrocartography(self.exact_chart, EPHE, method='zodiacal', bodies=['sun', 'pluto'])

        def asc_lon_at(data, body, lat):
            line = next(item for item in data['lines'] if item['body'] == body and item['angle'] == 'ASC')
            pt = min(line['points'], key=lambda item: abs(item[0] - lat))
            return pt[1]

        sun_diff = abs(normalize_longitude(asc_lon_at(in_mundo, 'sun', -23.55) - asc_lon_at(zodiacal, 'sun', -23.55)))
        pluto_diff = abs(normalize_longitude(asc_lon_at(in_mundo, 'pluto', -23.55) - asc_lon_at(zodiacal, 'pluto', -23.55)))
        self.assertLess(sun_diff, 0.01)
        self.assertGreater(pluto_diff, 8.0)

        client, token, _ = self.app_client()
        url = self.create_case(client, token)
        resp = client.get(f'{url}/astrocartografia?method=zodiacal&bodies=sun&bodies=pluto&filter_applied=1')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('método <code>zodiacal</code>', html)

    def test_criteria_6_and_8_filter_bodies_and_validation(self):
        client, token, _ = self.app_client()
        url = self.create_case(client, token)

        filtered = client.get(f'{url}/astrocartografia?method=in_mundo&bodies=sun&bodies=north_node&filter_applied=1')
        self.assertEqual(filtered.status_code, 200)
        html = filtered.get_data(as_text=True)
        self.assertIn('Sol · MC', html)
        self.assertIn('Nodo Norte · MC', html)
        self.assertNotIn('Plutão · MC', html)

        empty_bodies = client.get(f'{url}/astrocartografia?method=in_mundo&filter_applied=1')
        self.assertEqual(empty_bodies.status_code, 400)

        invalid_method = client.get(f'{url}/astrocartografia?method=invalid')
        self.assertEqual(invalid_method.status_code, 400)

    def test_criterion_7_offline_svg_and_missing_map_error(self):
        astro_data = calculate_astrocartography(self.exact_chart, EPHE, method='in_mundo', bodies=['sun'])
        with patch('socket.socket.connect', side_effect=AssertionError('rede proibida')):
            svg = render_map_svg(astro_data, MAPS, scale='110m')
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith('svg'))
        svg_without_ns = svg.replace('xmlns="http://www.w3.org/2000/svg"', '')
        self.assertNotIn('http://', svg_without_ns)
        self.assertNotIn('https://', svg_without_ns)

        with tempfile.TemporaryDirectory() as empty_dir:
            with self.assertRaises(FileNotFoundError) as ctx:
                render_map_svg(astro_data, empty_dir, scale='110m')
            self.assertIn('scripts/build_maps.py', str(ctx.exception))

        client, token, path = self.app_client(with_maps=False)
        url = self.create_case(client, token)
        resp = client.get(f'{url}/astrocartografia')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('scripts/build_maps.py', resp.get_data(as_text=True))
