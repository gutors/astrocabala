import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from portal.app import create_app
from portal.astrocartography import (
    DEFAULT_BODIES,
    REGIONS,
    calculate_astrocartography,
    calculate_relocated_chart,
    find_nearby_cities,
    inspect_city_lines,
    normalize_longitude,
    resolve_relocated_locations,
)
from portal.astrocartography_pdf import render_astrocartography_pdf
from portal.astrocartography_svg import render_map_svg
from portal.locations import get_location, search
from portal.service import calculate_exact
from portal.storage import Storage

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
            chart_id = int(uncertain_url.rsplit('/', 1)[-1])
            client.post(
                f'{uncertain_url}/revisar',
                data={'csrf': token, 'version': '0', 'points': ['sun'], 'answer': 'Texto preservado no fallback'},
            )
            uncertain_html = client.get(uncertain_url).get_data(as_text=True)
            self.assertIn('exige horário exato', uncertain_html)
            self.assertNotIn(f'href="{uncertain_url}/astrocartografia"', uncertain_html)
            resp = client.get(f'{uncertain_url}/astrocartografia')
            self.assertEqual(resp.status_code, 400)
            resp_html = resp.get_data(as_text=True)
            self.assertIn('exige horário exato', resp_html)
            self.assertIn('Texto preservado no fallback', resp_html)
            self.assertIn('Posições', resp_html)
            self.assertEqual(
                client.post(
                    f'/mapas/{chart_id}/astrocartografia/rascunho',
                    data={'csrf': token, 'method': 'in_mundo', 'region': 'south_america', 'bodies': ['sun']},
                ).status_code,
                400,
            )

    def test_criteria_3_and_4_defaults_and_method_descriptions(self):
        client, token, _ = self.app_client()
        url = self.create_case(client, token)
        html = client.get(f'{url}/astrocartografia').get_data(as_text=True)
        self.assertIn('método <code>in_mundo</code>', html)
        self.assertIn('Astro.com', html)
        self.assertIn('mapa relocado', html)
        for angle in ('MC', 'IC', 'ASC', 'DSC'):
            self.assertIn(f'<title>Sol · {angle}</title>', html)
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

        filtered = client.get(
            f'{url}/astrocartografia?method=in_mundo&bodies=sun&bodies=sun&bodies=south_node&filter_applied=1'
        )
        self.assertEqual(filtered.status_code, 200)
        html = filtered.get_data(as_text=True)
        world_section = html.split('Mapa-múndi astrocartográfico', 1)[1].split('Recorte regional', 1)[0]
        self.assertEqual(world_section.count('<title>Sol · MC</title>'), 1)
        self.assertIn('Nodo Sul · MC', world_section)
        self.assertNotIn('Plutão · MC', world_section)

        empty_bodies = client.get(f'{url}/astrocartografia?method=in_mundo&filter_applied=1')
        self.assertEqual(empty_bodies.status_code, 400)

        invalid_method = client.get(f'{url}/astrocartografia?method=invalid')
        self.assertEqual(invalid_method.status_code, 400)

        chart_id = int(url.rsplit('/', 1)[-1])
        self.assertEqual(
            client.post(
                f'/mapas/{chart_id}/astrocartografia/rascunho',
                data={'csrf': token, 'method': 'invalid', 'region': 'south_america', 'bodies': ['sun']},
            ).status_code,
            400,
        )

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


class AstrocartographyS2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (DATA / 'catalog.sqlite').exists() or not (EPHE / 'sepl_18.se1').exists():
            raise unittest.SkipTest('catálogo e efemérides locais não configurados')
        cls.exact_chart = calculate_exact(datetime(1990, 7, 15, 10, 30), MACEIO, EPHE)

    def app_client(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        (path / 'catalog.sqlite').symlink_to(DATA / 'catalog.sqlite')
        (path / 'ephe').symlink_to(EPHE)
        (path / 'maps').symlink_to(MAPS)
        app = create_app(path)
        app.testing = True
        client = app.test_client()
        initial = client.get('/')
        token = re.search(rb'name="csrf" value="([^"]+)"', initial.data).group(1).decode()
        return client, token

    def create_case(self, client, token):
        place = next(
            item
            for item in search(DATA / 'catalog.sqlite', 'maceio')
            if item['source'] == 'IBGE' and item['region'] == 'AL'
        )
        response = client.post(
            '/calcular',
            data={
                'csrf': token,
                'name': 'Pessoa Regional',
                'birth_date': '1990-07-15',
                'birth_time': '10:30',
                'location_id': place['id'],
            },
        )
        self.assertEqual(response.status_code, 302)
        return response.location

    def test_criteria_9_and_10_default_region_switch_and_fallback(self):
        client, token = self.app_client()
        url = self.create_case(client, token)

        default_resp = client.get(f'{url}/astrocartografia')
        self.assertEqual(default_resp.status_code, 200)
        default_html = default_resp.get_data(as_text=True)
        self.assertIn('Recorte regional · América do Sul / Brasil', default_html)
        for region_key in ('south_america', 'europe', 'north_america', 'asia_oceania'):
            self.assertIn(f'value="{region_key}"', default_html)
        self.assertIn('class="birth-marker"', default_html)

        europe_resp = client.get(f'{url}/astrocartografia?region=europe')
        self.assertEqual(europe_resp.status_code, 200)
        europe_html = europe_resp.get_data(as_text=True)
        self.assertIn('Recorte regional · Europa', europe_html)
        regional_section = europe_html.split('Recorte regional · Europa', 1)[1].split('Radar de cidades', 1)[0]
        self.assertNotIn('class="birth-marker"', regional_section)

        self.assertEqual(client.get(f'{url}/astrocartografia?region=invalid').status_code, 400)

        astro_data = calculate_astrocartography(self.exact_chart, EPHE, bodies=['sun'])
        with tempfile.TemporaryDirectory() as fallback_dir:
            shutil.copy(MAPS / 'world_110m.json', Path(fallback_dir) / 'world_110m.json')
            svg_fallback = render_map_svg(
                astro_data,
                fallback_dir,
                bbox=REGIONS['europe']['bbox'],
                scale='50m',
            )
            self.assertIn('<svg', svg_fallback)

        with tempfile.TemporaryDirectory() as empty_dir:
            with self.assertRaises(FileNotFoundError) as ctx:
                render_map_svg(astro_data, empty_dir, bbox=REGIONS['europe']['bbox'], scale='50m')
            self.assertIn('scripts/build_maps.py', str(ctx.exception))

    def test_criterion_11_city_radar_filtering_sorting_and_empty_state(self):
        astro_data = calculate_astrocartography(self.exact_chart, EPHE, bodies=['sun'])
        sun_mc = next(line for line in astro_data['lines'] if line['body'] == 'sun' and line['angle'] == 'MC')
        mc_lon = sun_mc['points'][0][1]

        exact_on_mc = inspect_city_lines(
            {'lines': [sun_mc]},
            {'latitude': -23.55, 'longitude': mc_lon},
        )
        self.assertLess(exact_on_mc[0]['distance_km'], 1.0)

        nearby = find_nearby_cities(astro_data, DATA / 'catalog.sqlite', radius_km=150)
        self.assertTrue(nearby)
        self.assertTrue(all(item['population'] >= 100000 for item in nearby))
        self.assertTrue(all(item['distance_km'] <= 150.0 for item in nearby))
        distances = [item['distance_km'] for item in nearby]
        self.assertEqual(distances, sorted(distances))

        for bad_radius in (0, 9, 1001, 1500):
            with self.assertRaises(ValueError):
                find_nearby_cities(astro_data, DATA / 'catalog.sqlite', radius_km=bad_radius)

        full_astro = calculate_astrocartography(self.exact_chart, EPHE)
        nearby_br = find_nearby_cities(
            full_astro,
            DATA / 'catalog.sqlite',
            radius_km=150,
            country='Brasil',
        )
        self.assertTrue(nearby_br)
        self.assertTrue(all(item['country'] == 'Brasil' for item in nearby_br))

        # Steep high-latitude ASC/DSC segment midpoint must not be skipped by pre-filter
        steep_line = {
            'lines': [{
                'body': 'moon',
                'angle': 'ASC',
                'points': [[64.0, 0.0], [65.0, 40.0]],
            }]
        }
        with tempfile.TemporaryDirectory() as tmp_db_dir:
            tmp_catalog = Path(tmp_db_dir) / 'cat.sqlite'
            import sqlite3
            with sqlite3.connect(tmp_catalog) as db:
                db.execute('''CREATE TABLE locations (id TEXT PRIMARY KEY, name TEXT, municipality TEXT,
                    municipality_code TEXT, is_seat INTEGER, population INTEGER, region TEXT, country TEXT,
                    latitude REAL, longitude REAL, timezone TEXT, timezone_source TEXT, source TEXT,
                    source_version TEXT, normalized TEXT)''')
                db.execute(
                    'INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    ('test-hi', 'Arctic Town', '', None, 1, 150000, 'North', 'Testland', 64.5, 20.0, 'UTC', 't', 't', '1', 'arctic town'),
                )
            hi_hits = find_nearby_cities(steep_line, tmp_catalog, radius_km=100)
            self.assertEqual([h['name'] for h in hi_hits], ['Arctic Town'])

        client, token = self.app_client()
        url = self.create_case(client, token)
        default_radar = client.get(f'{url}/astrocartografia')
        self.assertEqual(default_radar.status_code, 200)
        default_radar_html = default_radar.get_data(as_text=True)
        self.assertIn('Brasil', default_radar_html.split('Radar de cidades', 1)[1].split('Consultar distância', 1)[0])
        self.assertEqual(client.get(f'{url}/astrocartografia?radius_km=0').status_code, 400)
        self.assertEqual(client.get(f'{url}/astrocartografia?radius_km=1500').status_code, 400)

        empty_resp = client.get(f'{url}/astrocartografia?radius_km=10&country=Atlantis')
        self.assertEqual(empty_resp.status_code, 200)
        self.assertIn('Nenhuma cidade com população', empty_resp.get_data(as_text=True))

    def test_criterion_12_inspect_small_city_regardless_of_population(self):
        client, token = self.app_client()
        url = self.create_case(client, token)
        small_places = client.get('/localidades?q=Laufnitzgraben').get_json()
        self.assertTrue(small_places)
        small = small_places[0]

        resp = client.get(f'{url}/astrocartografia?inspect_location_id={small["id"]}')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('Laufnitzgraben', html)
        self.assertIn('km', html)

        self.assertEqual(
            client.get(f'{url}/astrocartografia?inspect_location_id=nonexistent-city-id').status_code,
            400,
        )


class AstrocartographyS3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (DATA / 'catalog.sqlite').exists() or not (EPHE / 'sepl_18.se1').exists():
            raise unittest.SkipTest('catálogo e efemérides locais não configurados')
        cls.exact_chart = calculate_exact(datetime(1990, 7, 15, 10, 30), MACEIO, EPHE)

    def app_client(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        (path / 'catalog.sqlite').symlink_to(DATA / 'catalog.sqlite')
        (path / 'ephe').symlink_to(EPHE)
        (path / 'maps').symlink_to(MAPS)
        app = create_app(path)
        app.testing = True
        client = app.test_client()
        initial = client.get('/')
        token = re.search(rb'name="csrf" value="([^"]+)"', initial.data).group(1).decode()
        return client, token

    def create_case(self, client, token):
        place = next(
            item
            for item in search(DATA / 'catalog.sqlite', 'maceio')
            if item['source'] == 'IBGE' and item['region'] == 'AL'
        )
        response = client.post(
            '/calcular',
            data={
                'csrf': token,
                'name': 'Pessoa Relocada',
                'birth_date': '1990-07-15',
                'birth_time': '10:30',
                'location_id': place['id'],
            },
        )
        self.assertEqual(response.status_code, 302)
        return response.location

    def test_criterion_13_relocated_lisbon_angles_and_planet_signs(self):
        lisbon = next(
            item
            for item in search(DATA / 'catalog.sqlite', 'Lisboa')
            if item['country'] == 'Portugal'
        )
        astro_data = calculate_astrocartography(self.exact_chart, EPHE, bodies=DEFAULT_BODIES)
        relocated = calculate_relocated_chart(self.exact_chart, lisbon, EPHE, astro_data)

        self.assertTrue(relocated['ascendant_label'].startswith('Libra 29°'))
        self.assertTrue(relocated['midheaven_label'].startswith('Leão 04°'))
        self.assertEqual(len(relocated['houses_formatted']), 12)
        self.assertTrue(relocated['nearest_lines'])
        self.assertIn('<svg', relocated['wheel_svg'])
        for body in DEFAULT_BODIES:
            self.assertEqual(
                relocated['chart']['points'][body]['sign'],
                self.exact_chart['points'][body]['sign'],
            )

    def test_criteria_14_15_16_add_remove_limit_invalid_and_svg_labels(self):
        client, token = self.app_client()
        url = self.create_case(client, token)
        natal_before = client.get(url).get_data(as_text=True)

        lisbon = next(item for item in client.get('/localidades?q=Lisboa').get_json() if item['country'] == 'Portugal')
        tokyo = next(item for item in client.get('/localidades?q=Tokyo').get_json() if item['country'] == 'Japan')
        sao_paulo = next(item for item in client.get('/localidades?q=Sao%20Paulo').get_json() if item['region'] == 'SP')
        paris = next(item for item in client.get('/localidades?q=Paris').get_json() if item['country'] == 'France')

        added = client.get(f'{url}/astrocartografia?region=europe&add_relocated_id={lisbon["id"]}')
        self.assertEqual(added.status_code, 200)
        added_html = added.get_data(as_text=True)
        self.assertIn('Libra 29°', added_html)
        self.assertIn('Leão 04°', added_html)

        lisbon_canonical = get_location(DATA / 'catalog.sqlite', lisbon['id'])['name']
        world_section = added_html.split('Mapa-múndi astrocartográfico', 1)[1].split('Recorte regional', 1)[0]
        regional_section = added_html.split('Recorte regional', 1)[1].split('Radar de cidades', 1)[0]
        self.assertIn('class="relocated-marker"', world_section)
        self.assertIn(lisbon_canonical, world_section)
        self.assertIn('class="relocated-marker"', regional_section)
        self.assertIn(lisbon_canonical, regional_section)

        removed = client.get(
            f'{url}/astrocartografia?region=europe&relocated_location_ids={lisbon["id"]}&remove_relocated_id={lisbon["id"]}'
        )
        self.assertEqual(removed.status_code, 200)
        self.assertIn('Nenhuma cidade relocada selecionada', removed.get_data(as_text=True))
        self.assertEqual(client.get(url).get_data(as_text=True), natal_before)

        three_ok = client.get(
            f'{url}/astrocartografia?relocated_location_ids={lisbon["id"]}'
            f'&relocated_location_ids={tokyo["id"]}&relocated_location_ids={sao_paulo["id"]}'
        )
        self.assertEqual(three_ok.status_code, 200)

        four_bad = client.get(
            f'{url}/astrocartografia?relocated_location_ids={lisbon["id"]}'
            f'&relocated_location_ids={tokyo["id"]}&relocated_location_ids={sao_paulo["id"]}'
            f'&relocated_location_ids={paris["id"]}'
        )
        self.assertEqual(four_bad.status_code, 400)
        self.assertIn('máximo 3', four_bad.get_data(as_text=True))

        nonexistent = client.get(f'{url}/astrocartografia?relocated_location_ids=missing-city-999')
        self.assertEqual(nonexistent.status_code, 400)
        self.assertIn('Localidade não encontrada', nonexistent.get_data(as_text=True))

        with self.assertRaises(ValueError):
            resolve_relocated_locations(
                DATA / 'catalog.sqlite',
                [lisbon['id'], tokyo['id'], sao_paulo['id'], paris['id']],
            )


class AstrocartographyS4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (DATA / 'catalog.sqlite').exists() or not (EPHE / 'sepl_18.se1').exists():
            raise unittest.SkipTest('catálogo e efemérides locais não configurados')
        cls.exact_chart = calculate_exact(datetime(1990, 7, 15, 10, 30), MACEIO, EPHE)

    def app_client(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        (path / 'catalog.sqlite').symlink_to(DATA / 'catalog.sqlite')
        (path / 'ephe').symlink_to(EPHE)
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
            'name': 'Pessoa Exportação',
            'birth_date': '1990-07-15',
            'birth_time': '10:30',
            'location_id': place['id'],
        }
        response = client.post('/calcular', data={**payload, **overrides})
        self.assertEqual(response.status_code, 302)
        return response.location

    def test_criteria_17_18_19_21_draft_preview_page_counts_and_export(self):
        client, token, path = self.app_client()
        url = self.create_case(client, token)
        chart_id = int(url.rsplit('/', 1)[-1])

        lisbon = next(item for item in client.get('/localidades?q=Lisboa').get_json() if item['country'] == 'Portugal')
        tokyo = next(item for item in client.get('/localidades?q=Tokyo').get_json() if item['country'] == 'Japan')
        sao_paulo = next(item for item in client.get('/localidades?q=Sao%20Paulo').get_json() if item['region'] == 'SP')

        # 0 relocated cities -> 2 pages
        draft0_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'zodiacal',
                'region': 'europe',
                'bodies': ['sun', 'venus'],
                'radius_km': '150',
                'notes': 'Nota autoral sem relocação.',
            },
        )
        self.assertEqual(draft0_resp.status_code, 302)
        draft0_id = int(re.search(r'draft_id=(\d+)', draft0_resp.location).group(1))
        draft_screen = client.get(draft0_resp.location).get_data(as_text=True)
        self.assertIn(f'/astrocartografia/{draft0_id}/previa', draft_screen)
        self.assertIn('Nota autoral sem relocação.', draft_screen)

        preview0 = client.get(f'/astrocartografia/{draft0_id}/previa')
        self.assertEqual(preview0.status_code, 200)
        preview0_html = preview0.get_data(as_text=True)
        self.assertIn('size: A4 landscape', preview0_html)
        self.assertIn('Nota autoral sem relocação.', preview0_html)
        self.assertIn('Zodiacal', preview0_html)
        self.assertIn('Recorte regional · Europa', preview0_html)
        self.assertIn('Radar de cidades próximas às linhas', preview0_html)

        # Page counts via WeasyPrint: 0 -> 2, 1 -> 3, 3 -> 5
        store = Storage(path / 'atendimentos.sqlite')
        saved_chart = store.get_chart(chart_id)
        appointment = store.get_appointment(saved_chart['appointment_id'])
        _, doc0 = render_astrocartography_pdf(
            saved_chart['data'],
            appointment,
            store.get_astrocartography_draft(draft0_id)['data'],
            MAPS,
            DATA / 'catalog.sqlite',
            EPHE,
        )
        self.assertEqual(len(doc0.pages), 2)

        _, doc1 = render_astrocartography_pdf(
            saved_chart['data'],
            appointment,
            {
                'method': 'in_mundo',
                'region': 'europe',
                'bodies': ['sun', 'venus'],
                'radius_km': 150,
                'relocated_location_ids': [lisbon['id']],
                'notes': 'Com 1 cidade.',
            },
            MAPS,
            DATA / 'catalog.sqlite',
            EPHE,
        )
        self.assertEqual(len(doc1.pages), 3)

        draft3_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'in_mundo',
                'region': 'south_america',
                'bodies': list(DEFAULT_BODIES),
                'radius_km': '150',
                'relocated_location_ids': [lisbon['id'], tokyo['id'], sao_paulo['id']],
                'notes': 'Com 3 cidades relocadas.',
            },
        )
        self.assertEqual(draft3_resp.status_code, 302)
        draft3_id = int(re.search(r'draft_id=(\d+)', draft3_resp.location).group(1))
        _, doc3 = render_astrocartography_pdf(
            saved_chart['data'],
            appointment,
            store.get_astrocartography_draft(draft3_id)['data'],
            MAPS,
            DATA / 'catalog.sqlite',
            EPHE,
        )
        self.assertEqual(len(doc3.pages), 5)

        # Offline export via WeasyPrint + _safe_fetch
        with patch('socket.socket.connect', side_effect=AssertionError('rede proibida')):
            exported = client.post(f'/astrocartografia/{draft3_id}/exportar', data={'csrf': token})
        self.assertEqual(exported.status_code, 302)
        self.assertIn('/astrocartografia/pdfs/', exported.location)
        pdf_resp = client.get(exported.location)
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp.mimetype, 'application/pdf')
        self.assertTrue(pdf_resp.data.startswith(b'%PDF-'))

        with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
            f.write(pdf_resp.data)
            f.flush()
            info = subprocess.check_output(['pdfinfo', f.name], text=True)
        self.assertRegex(info, r'Pages:\s+5')
        self.assertRegex(info, r'Page size:\s+841\.89 x 595\.2\d+ pts \(A4\)')

        # Export listed separately in Astrocartography, NOT in natal edit PDF list
        astro_page = client.get(f'/mapas/{chart_id}/astrocartografia').get_data(as_text=True)
        self.assertIn(exported.location, astro_page)
        natal_page = client.get(f'/mapas/{chart_id}').get_data(as_text=True)
        self.assertNotIn(exported.location, natal_page)

        # Security checks: CSRF & non-local host
        self.assertEqual(client.post(f'/astrocartografia/{draft3_id}/exportar', data={}).status_code, 403)
        self.assertEqual(
            client.get(f'/mapas/{chart_id}/astrocartografia', headers={'Host': 'evil.example'}).status_code,
            403,
        )

    def test_criterion_20_historical_review_blocks_export(self):
        client, token, _ = self.app_client()
        url = self.create_case(client, token, birth_date='1960-01-01')
        chart_id = int(url.rsplit('/', 1)[-1])

        draft_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'in_mundo',
                'region': 'south_america',
                'bodies': ['sun'],
                'radius_km': '150',
                'notes': 'Aguardando conferência histórica.',
            },
        )
        self.assertEqual(draft_resp.status_code, 302)
        draft_id = int(re.search(r'draft_id=(\d+)', draft_resp.location).group(1))
        screen = client.get(draft_resp.location).get_data(as_text=True)
        self.assertIn('conferência histórica', screen)
        self.assertNotIn('>Exportar PDF</button>', screen)

        blocked = client.post(f'/astrocartografia/{draft_id}/exportar', data={'csrf': token})
        self.assertEqual(blocked.status_code, 400)
        self.assertIn('Confirme o horário histórico', blocked.get_data(as_text=True))
