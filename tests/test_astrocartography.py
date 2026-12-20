import json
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
    find_line_crossings,
    find_nearby_cities,
    find_radar_cities,
    inspect_city_lines,
    inspect_latitude_crossings,
    inspect_point_lines,
    inspect_point_zeniths,
    normalize_longitude,
    resolve_relocated_locations,
)
from portal.astrocartography_interpretations import describe_line, intensity_label
from portal.astrocartography_pdf import (
    build_city_regional_crops,
    render_astrocartography_pdf,
)
from portal.astrocartography_svg import render_map_svg
from portal.locations import get_location, list_cities_in_bbox, search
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
        self.assertNotIn('Método: <code>', html)
        self.assertNotIn('>Zodiacal<', html)
        self.assertIn('id="astro-leaflet-map"', html)
        map_json = json.loads(
            re.search(r'<script id="astro-map-data" type="application/json">(.*?)</script>', html, re.S).group(1)
        )
        self.assertEqual(map_json['method'], 'in_mundo')
        labels = {item['label'] for item in map_json['lines']}
        for angle in ('MC', 'IC', 'ASC', 'DSC'):
            self.assertIn(f'Sol · {angle}', labels)
        self.assertIn('name="method" value="in_mundo"', html)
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
        map_json = json.loads(
            re.search(r'<script id="astro-map-data" type="application/json">(.*?)</script>', html, re.S).group(1)
        )
        self.assertEqual(map_json['method'], 'zodiacal')

    def test_distance_intensity_tiers_and_1000km_cutoff(self):
        self.assertIn('Influência intensa', intensity_label(0.0))
        self.assertIn('Influência intensa', intensity_label(250.0))
        self.assertIn('Influência média', intensity_label(250.1))
        self.assertIn('Influência média', intensity_label(500.0))
        self.assertIn('Influência fraca', intensity_label(500.1))
        self.assertIn('Influência fraca', intensity_label(750.0))
        self.assertIn('Influência muito fraca', intensity_label(750.1))
        self.assertIn('Influência muito fraca', intensity_label(1000.0))
        self.assertIn('Fora da faixa', intensity_label(1000.1))

        astro_data = calculate_astrocartography(self.exact_chart, EPHE, method='in_mundo', bodies=['sun'])
        all_lines = inspect_point_lines(astro_data, -23.55, -46.63, limit=10)
        filtered = inspect_point_lines(astro_data, -23.55, -46.63, limit=10, max_distance_km=1000.0)
        self.assertTrue(all(item['distance_km'] <= 1000.0 for item in filtered))
        self.assertTrue(any(item['distance_km'] > 1000.0 for item in all_lines))
        self.assertLess(len(filtered), len(all_lines))

    def test_criteria_6_and_8_filter_bodies_and_validation(self):
        client, token, _ = self.app_client()
        url = self.create_case(client, token)

        filtered = client.get(
            f'{url}/astrocartografia?method=in_mundo&bodies=sun&bodies=sun&bodies=south_node&filter_applied=1'
        )
        self.assertEqual(filtered.status_code, 200)
        html = filtered.get_data(as_text=True)
        map_json = json.loads(
            re.search(r'<script id="astro-map-data" type="application/json">(.*?)</script>', html, re.S).group(1)
        )
        labels = [item['label'] for item in map_json['lines']]
        self.assertEqual(labels.count('Sol · MC'), 1)
        self.assertIn('Nodo Sul · MC', labels)
        self.assertNotIn('Plutão · MC', labels)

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
        default_map = json.loads(
            re.search(r'<script id="astro-map-data" type="application/json">(.*?)</script>', default_html, re.S).group(1)
        )
        self.assertEqual(default_map['region'], 'south_america')
        for region_key in ('south_america', 'europe', 'north_america', 'asia_oceania'):
            self.assertIn(f'value="{region_key}"', default_html)
        self.assertEqual(default_map['birth_point']['name'], 'Maceió')

        europe_resp = client.get(f'{url}/astrocartografia?region=europe')
        self.assertEqual(europe_resp.status_code, 200)
        europe_html = europe_resp.get_data(as_text=True)
        europe_map = json.loads(
            re.search(r'<script id="astro-map-data" type="application/json">(.*?)</script>', europe_html, re.S).group(1)
        )
        self.assertEqual(europe_map['region'], 'europe')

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
        self.assertIn('Brasil', default_radar_html.split('Radar de Cidades', 1)[1].split('Mapas relocados', 1)[0])
        self.assertEqual(client.get(f'{url}/astrocartografia?radius_km=0').status_code, 400)
        self.assertEqual(client.get(f'{url}/astrocartografia?radius_km=1500').status_code, 400)

        empty_resp = client.get(f'{url}/astrocartografia?radius_km=10&country=Atlantis')
        self.assertEqual(empty_resp.status_code, 200)
        self.assertIn('Nenhuma cidade com população', empty_resp.get_data(as_text=True))

    def test_criterion_12_inspect_small_city_regardless_of_population(self):
        client, token = self.app_client()
        url = self.create_case(client, token)
        chart_id = int(url.rsplit('/', 1)[-1])
        small_places = client.get('/localidades?q=Laufnitzgraben').get_json()
        self.assertTrue(small_places)
        small = small_places[0]

        resp = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/inspecionar?location_id={small["id"]}'
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertEqual(payload['location']['name'], 'Laufnitzgraben')
        self.assertTrue(payload['lines'])
        self.assertGreaterEqual(payload['lines'][0]['distance_km'], 0.0)

        self.assertEqual(
            client.get(
                f'/api/mapas/{chart_id}/astrocartografia/inspecionar?location_id=nonexistent-city-id'
            ).status_code,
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
        self.assertEqual(len(relocated['house_axes']), 6)
        self.assertEqual(relocated['house_axes'][0]['axis_label'], 'Casas 1 / 7')
        self.assertTrue(relocated['nearest_lines'])
        self.assertTrue(all(item['distance_km'] <= 1000.0 for item in relocated['nearest_lines']))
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
        added_map = json.loads(
            re.search(r'<script id="astro-map-data" type="application/json">(.*?)</script>', added_html, re.S).group(1)
        )
        relocated_names = [item['name'] for item in added_map['relocated_points']]
        self.assertIn(lisbon_canonical, relocated_names)

        removed = client.get(
            f'{url}/astrocartografia?region=europe&relocated_location_ids={lisbon["id"]}&remove_relocated_id={lisbon["id"]}'
        )
        self.assertEqual(removed.status_code, 200)
        self.assertIn('Nenhuma cidade adicionada à curadoria ainda', removed.get_data(as_text=True))
        self.assertEqual(client.get(url).get_data(as_text=True), natal_before)

        madrid = search(DATA / 'catalog.sqlite', 'Madrid')[0]
        four_ok = client.get(
            f'{url}/astrocartografia?relocated_location_ids={lisbon["id"]}'
            f'&relocated_location_ids={tokyo["id"]}&relocated_location_ids={sao_paulo["id"]}'
            f'&relocated_location_ids={paris["id"]}'
        )
        self.assertEqual(four_ok.status_code, 200)

        five_bad = client.get(
            f'{url}/astrocartografia?relocated_location_ids={lisbon["id"]}'
            f'&relocated_location_ids={tokyo["id"]}&relocated_location_ids={sao_paulo["id"]}'
            f'&relocated_location_ids={paris["id"]}&relocated_location_ids={madrid["id"]}'
        )
        self.assertEqual(five_bad.status_code, 400)
        self.assertIn('máximo 4', five_bad.get_data(as_text=True))

        nonexistent = client.get(f'{url}/astrocartografia?relocated_location_ids=missing-city-999')
        self.assertEqual(nonexistent.status_code, 400)
        self.assertIn('Localidade não encontrada', nonexistent.get_data(as_text=True))

        with self.assertRaises(ValueError):
            resolve_relocated_locations(
                DATA / 'catalog.sqlite',
                [lisbon['id'], tokyo['id'], sao_paulo['id'], paris['id'], madrid['id']],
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

        # Page counts via WeasyPrint (inclui Página 2 de Curadoria quando há notas ou cidades):
        # 0 cidades + 1 região + notas -> 3 páginas; 1 cidade + 1 região -> 4; 3 cidades + 1 região -> 6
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
        self.assertEqual(len(doc0.pages), 3)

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
        self.assertEqual(len(doc1.pages), 4)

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
        self.assertEqual(len(doc3.pages), 6)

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
        self.assertRegex(info, r'Pages:\s+6')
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


class AstrocartographyInteractiveMapTests(unittest.TestCase):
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
                'name': 'Pessoa Mapa Interativo',
                'birth_date': '1990-07-15',
                'birth_time': '10:30',
                'location_id': place['id'],
            },
        )
        self.assertEqual(response.status_code, 302)
        return int(response.location.rsplit('/', 1)[-1])

    def test_list_cities_in_bbox_and_antimeridian_wrap(self):
        br_cities = list_cities_in_bbox(
            DATA / 'catalog.sqlite',
            lon_min=-50.0,
            lon_max=-40.0,
            lat_min=-25.0,
            lat_max=-20.0,
            min_population=500000,
            limit=20,
        )
        self.assertTrue(br_cities)
        names = [city['name'] for city in br_cities]
        self.assertIn('São Paulo', names)
        pops = [city['population'] for city in br_cities]
        self.assertEqual(pops, sorted(pops, reverse=True))

        pacific_wrap = list_cities_in_bbox(
            DATA / 'catalog.sqlite',
            lon_min=170.0,
            lon_max=195.0,
            lat_min=-45.0,
            lat_max=25.0,
            min_population=100000,
            limit=20,
        )
        self.assertTrue(pacific_wrap)
        for city in pacific_wrap:
            lon = float(city['longitude'])
            self.assertTrue(lon >= 170.0 or lon <= -165.0)

        with self.assertRaises(ValueError):
            list_cities_in_bbox(
                DATA / 'catalog.sqlite',
                lon_min=-10,
                lon_max=10,
                lat_min=-10,
                lat_max=10,
                limit=0,
            )

    def test_inspect_point_lines_validation_and_accuracy(self):
        astro_data = calculate_astrocartography(self.exact_chart, EPHE, bodies=['sun'])
        sun_mc = next(line for line in astro_data['lines'] if line['body'] == 'sun' and line['angle'] == 'MC')
        mc_lon = sun_mc['points'][0][1]

        matches = inspect_point_lines(astro_data, -23.55, mc_lon + 360.0, limit=4)
        self.assertEqual(matches[0]['body'], 'sun')
        self.assertEqual(matches[0]['angle'], 'MC')
        self.assertLess(matches[0]['distance_km'], 1.0)

        with self.assertRaises(ValueError):
            inspect_point_lines(astro_data, 95.0, 0.0)

    def test_interactive_api_endpoints_and_static_assets(self):
        client, token = self.app_client()
        chart_id = self.create_case(client, token)

        data_resp = client.get(f'/api/mapas/{chart_id}/astrocartografia/dados?method=zodiacal&bodies=sun&bodies=venus')
        self.assertEqual(data_resp.status_code, 200)
        payload = data_resp.get_json()
        self.assertEqual(payload['method'], 'zodiacal')
        self.assertEqual(payload['bodies'], ['sun', 'venus'])
        self.assertEqual(len(payload['lines']), 8)
        self.assertEqual(payload['birth_point']['name'], 'Maceió')

        self.assertEqual(
            client.get(f'/api/mapas/{chart_id}/astrocartografia/dados?method=invalid').status_code,
            400,
        )

        cities_world = client.get('/api/astrocartografia/cidades?min_lat=-60&max_lat=60&min_lon=-180&max_lon=180&zoom=2')
        self.assertEqual(cities_world.status_code, 200)
        world_json = cities_world.get_json()
        self.assertEqual(world_json['min_population'], 1000000)
        self.assertTrue(world_json['cities'])

        cities_local = client.get('/api/astrocartografia/cidades?min_lat=-24.5&max_lat=-22.5&min_lon=-47.5&max_lon=-45.5&zoom=10')
        self.assertEqual(cities_local.status_code, 200)
        local_json = cities_local.get_json()
        self.assertEqual(local_json['min_population'], 5000)
        self.assertTrue(local_json['cities'])

        inspect_free = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/inspecionar?lat=-23.55&lon=-46.63&bodies=sun&bodies=venus'
        )
        self.assertEqual(inspect_free.status_code, 200)
        free_json = inspect_free.get_json()
        self.assertIsNone(free_json['location'])
        self.assertTrue(free_json['lines'])

        lisbon = next(item for item in client.get('/localidades?q=Lisboa').get_json() if item['country'] == 'Portugal')
        inspect_city = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/inspecionar?location_id={lisbon["id"]}'
        )
        self.assertEqual(inspect_city.status_code, 200)
        city_json = inspect_city.get_json()
        self.assertEqual(city_json['location']['id'], lisbon['id'])
        self.assertTrue(city_json['lines'])

        self.assertEqual(
            client.get(f'/api/mapas/{chart_id}/astrocartografia/inspecionar').status_code,
            400,
        )
        self.assertEqual(
            client.get(f'/api/mapas/{chart_id}/astrocartografia/inspecionar?lat=120&lon=0').status_code,
            400,
        )

        world_geom = client.get('/api/mapas/geometria/world')
        self.assertEqual(world_geom.status_code, 200)
        self.assertTrue(world_geom.get_json()['features'])

        for asset in (
            '/static/vendor/leaflet/leaflet.js',
            '/static/vendor/leaflet/leaflet.css',
            '/static/astro_map.js',
            '/static/astro_map.css',
        ):
            with client.get(asset) as asset_resp:
                self.assertEqual(asset_resp.status_code, 200)

        self.assertEqual(
            client.get(
                f'/api/mapas/{chart_id}/astrocartografia/dados',
                headers={'Host': 'evil.example'},
            ).status_code,
            403,
        )

    def test_page_layout_order_header_actions_relocated_autocomplete_and_dynamic_radar_api(self):
        client, token = self.app_client()
        chart_id = self.create_case(client, token)

        html = client.get(f'/mapas/{chart_id}/astrocartografia').get_data(as_text=True)

        header_html = html.split('<header class="site">', 1)[1].split('</header>', 1)[0]
        self.assertIn(f'href="/mapas/{chart_id}"', header_html)
        self.assertIn('Voltar ao mapa natal', header_html)
        self.assertIn('Atendimentos', header_html)

        self.assertNotIn('Consultar distância de qualquer cidade', html)
        self.assertNotIn('Atualizar mapa e configurações do PDF', html)
        self.assertIn('id="astro-radar-details"', html)
        self.assertIn('id="astro-relocated-details"', html)
        self.assertIn('id="exportar-pdf"', html)
        self.assertIn('Entrega para o Cliente', html)
        self.assertIn('id="astro-pdf-form"', html)
        self.assertIn('id="pdf-country-search"', html)
        self.assertIn('id="pdf-country-results"', html)
        self.assertIn('id="relocated-search"', html)
        self.assertIn('id="relocated-search-results"', html)
        self.assertIn('id="relocated-selected-id"', html)
        self.assertNotIn('id="relocated-select"', html)

        countries_br = client.get('/api/paises?q=br').get_json()
        self.assertIn('Brasil', countries_br)
        countries_pt = client.get('/api/paises?q=port').get_json()
        self.assertIn('Portugal', countries_pt)
        countries_de = client.get('/api/paises?q=alem').get_json()
        self.assertIn('Alemanha', countries_de)
        countries_us = client.get('/api/paises?q=estados').get_json()
        self.assertIn('Estados Unidos', countries_us)
        countries_ch = client.get('/api/paises?q=suica').get_json()
        self.assertIn('Suíça', countries_ch)
        countries_nl = client.get('/api/paises?q=holanda').get_json()
        self.assertIn('Países Baixos', countries_nl)
        self.assertEqual(client.get('/api/paises?q=b').get_json(), [])

        radar_pt_country = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/radar?country=Estados%20Unidos&radius_km=400'
        )
        self.assertEqual(radar_pt_country.status_code, 200)
        us_radar_json = radar_pt_country.get_json()
        self.assertEqual(us_radar_json['title_scope'], 'País: Estados Unidos')
        self.assertTrue(us_radar_json['cities'])

        pos_title = html.index('<h1>Astrocartografia de')
        pos_map = html.index('id="mapa-interativo"')
        pos_radar = html.index('id="radar-cidades"')
        pos_relocated = html.index('id="mapas-relocados"')
        pos_config = html.index('id="configuracoes-pdf"')
        pos_pdf = html.index('Síntese geral e ações de entrega')
        self.assertTrue(pos_title < pos_map < pos_relocated < pos_radar < pos_config < pos_pdf)

        radar_point = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/radar?lat=-23.55&lon=-46.63&label=São%20Paulo&radius_km=250'
        )
        self.assertEqual(radar_point.status_code, 200)
        point_json = radar_point.get_json()
        self.assertEqual(point_json['title_scope'], 'Arredores de São Paulo')
        self.assertEqual(point_json['radius_km'], 250)
        self.assertIsInstance(point_json['cities'], list)

        radar_region = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/radar?region=europe&radius_km=250'
        )
        self.assertEqual(radar_region.status_code, 200)
        region_json = radar_region.get_json()
        self.assertEqual(region_json['title_scope'], 'Europa')
        self.assertIsInstance(region_json['cities'], list)

        radar_empty_angles = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/radar?region=europe&angles_applied=1'
        )
        self.assertEqual(radar_empty_angles.status_code, 200)
        self.assertEqual(radar_empty_angles.get_json()['cities'], [])

        self.assertEqual(
            client.get(
                f'/api/mapas/{chart_id}/astrocartografia/radar?lat=120&lon=0'
            ).status_code,
            400,
        )

    def test_zeniths_pdf_svg_crossings_and_inspector_interpretations(self):
        astro_data = calculate_astrocartography(self.exact_chart, EPHE, method='in_mundo')
        zeniths = astro_data['zeniths']
        self.assertEqual(len(zeniths), len(DEFAULT_BODIES))

        sun_zenith = next(item for item in zeniths if item['body'] == 'sun')
        sun_mc = next(line for line in astro_data['lines'] if line['body'] == 'sun' and line['angle'] == 'MC')
        sun_asc = next(line for line in astro_data['lines'] if line['body'] == 'sun' and line['angle'] == 'ASC')
        sun_dsc = next(line for line in astro_data['lines'] if line['body'] == 'sun' and line['angle'] == 'DSC')
        self.assertEqual(sun_mc['points'][0][0], -85.0)
        self.assertEqual(sun_mc['points'][-1][0], 85.0)
        self.assertAlmostEqual(sun_asc['points'][0][0], sun_dsc['points'][0][0], places=3)
        self.assertAlmostEqual(sun_asc['points'][0][1], sun_dsc['points'][0][1], places=3)
        self.assertAlmostEqual(sun_asc['points'][-1][0], sun_dsc['points'][-1][0], places=3)
        self.assertAlmostEqual(sun_asc['points'][-1][1], sun_dsc['points'][-1][1], places=3)
        self.assertAlmostEqual(sun_zenith['longitude'], sun_mc['points'][0][1], places=3)
        self.assertTrue(-25.0 <= sun_zenith['latitude'] <= 25.0)

        svg = render_map_svg(astro_data, MAPS, scale='110m')
        self.assertIn('class="zenith-marker"', svg)
        self.assertIn('Zênite de Sol', svg)

        crossings = find_line_crossings(astro_data)
        self.assertTrue(crossings)
        sample_cross = crossings[0]
        matched_crossings = inspect_latitude_crossings(astro_data, sample_cross['latitude'], max_lat_diff=0.5)
        self.assertTrue(any(item['label'] == sample_cross['label'] for item in matched_crossings))

        nearby_z = inspect_point_zeniths(
            astro_data,
            sun_zenith['latitude'],
            sun_zenith['longitude'],
            max_distance_km=50.0,
        )
        self.assertTrue(nearby_z)
        self.assertEqual(nearby_z[0]['body'], 'sun')
        self.assertLess(nearby_z[0]['distance_km'], 1.0)

        client, token = self.app_client()
        chart_id = self.create_case(client, token)

        data_json = client.get(f'/api/mapas/{chart_id}/astrocartografia/dados').get_json()
        self.assertEqual(len(data_json['zeniths']), len(DEFAULT_BODIES))

        inspect_z = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/inspecionar'
            f'?lat={sun_zenith["latitude"]}&lon={sun_zenith["longitude"]}'
        )
        self.assertEqual(inspect_z.status_code, 200)
        z_json = inspect_z.get_json()
        self.assertTrue(z_json['lines'])
        self.assertIn('interpretation', z_json['lines'][0])
        self.assertTrue(z_json['lines'][0]['interpretation']['summary'])
        self.assertTrue(z_json['zeniths'])
        self.assertEqual(z_json['zeniths'][0]['body'], 'sun')
        self.assertIn('Zênite de Sol', z_json['zeniths'][0]['interpretation']['title'])

        inspect_c = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/inspecionar'
            f'?lat={sample_cross["latitude"]}&lon=0.0'
        )
        self.assertEqual(inspect_c.status_code, 200)
        c_json = inspect_c.get_json()
        self.assertEqual(c_json['paran_orb'], 2.0)
        self.assertTrue(c_json['crossings'])
        self.assertTrue(c_json['crossings'][0]['interpretation'])
        self.assertTrue(c_json['crossings'][0]['human_label'])
        self.assertTrue(c_json['crossings'][0]['human_summary'])

        inspect_c_orb1 = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/inspecionar'
            f'?lat={sample_cross["latitude"]}&lon=0.0&paran_orb=1'
        )
        self.assertEqual(inspect_c_orb1.status_code, 200)
        self.assertEqual(inspect_c_orb1.get_json()['paran_orb'], 1.0)

    def test_multiple_regions_selection_and_pdf_pages(self):
        client, token = self.app_client()
        chart_id = self.create_case(client, token)

        empty_regions = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'in_mundo',
                'regions_submitted': '1',
                'bodies': ['sun', 'moon'],
                'radius_km': '250',
            },
        )
        self.assertEqual(empty_regions.status_code, 302)
        empty_draft_id = int(re.search(r'draft_id=(\d+)', empty_regions.location).group(1))
        empty_preview = client.get(f'/astrocartografia/{empty_draft_id}/previa')
        self.assertEqual(empty_preview.status_code, 200)
        self.assertNotIn('Recorte regional ·', empty_preview.get_data(as_text=True))

        all_region_keys = list(REGIONS.keys())
        resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'in_mundo',
                'regions_submitted': '1',
                'regions': all_region_keys,
                'bodies': ['sun', 'moon'],
                'radius_km': '250',
                'notes': 'Leitura multirregional.',
            },
        )
        self.assertEqual(resp.status_code, 302)
        draft_id = int(re.search(r'draft_id=(\d+)', resp.location).group(1))

        page_html = client.get(resp.location).get_data(as_text=True)
        for key in all_region_keys:
            self.assertRegex(
                page_html,
                rf'name="regions"\s+value="{key}"\s+checked',
            )

        preview_resp = client.get(f'/astrocartografia/{draft_id}/previa')
        self.assertEqual(preview_resp.status_code, 200)
        preview_html = preview_resp.get_data(as_text=True)
        for info in REGIONS.values():
            self.assertIn(f'Recorte regional · {info["label"]}', preview_html)

        _, document = render_astrocartography_pdf(
            self.exact_chart,
            {'name': 'Pessoa Multi', 'birth_label': '15/07/1990 10:30', 'location_label': 'Maceió, AL, Brasil'},
            {
                'method': 'in_mundo',
                'regions': ['south_america', 'europe'],
                'bodies': ['sun'],
                'radius_km': 250,
                'notes': 'Teste 2 regiões',
            },
            MAPS,
            DATA / 'catalog.sqlite',
            EPHE,
        )
        self.assertEqual(len(document.pages), 4)


class AstrocartographyDualInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (DATA / 'catalog.sqlite').exists() or not (EPHE / 'sepl_18.se1').exists():
            raise unittest.SkipTest('catálogo e efemérides locais não configurados')
        cls.exact_chart = calculate_exact(datetime(1990, 7, 15, 10, 30), MACEIO, EPHE)

    def app_client(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        path = Path(tmpdir.name)
        shutil.copy(DATA / 'catalog.sqlite', path / 'catalog.sqlite')
        os.symlink(EPHE, path / 'ephe')
        os.symlink(MAPS, path / 'maps')
        client = create_app(path).test_client()
        client.get('/')
        with client.session_transaction() as sess:
            token = sess['csrf']
        return client, token, path

    def create_case(self, client, token):
        maceio_loc = search(DATA / 'catalog.sqlite', 'Maceio')[0]
        resp = client.post(
            '/calcular',
            data={
                'csrf': token,
                'name': 'Marina Silva',
                'time_certainty': 'exact',
                'birth_date': '1990-07-15',
                'birth_time': '10:30',
                'location_id': maceio_loc['id'],
            },
        )
        return int(resp.location.rsplit('/', 1)[-1])

    def test_layer2_natal_context_and_methodology_nodes(self):
        from portal.astrocartography_methodology import (
            CLIENT_ASTRO_GLOSSARY,
            GOALS,
            build_natal_context,
        )

        ctx = build_natal_context(self.exact_chart)
        self.assertIn(ctx['sect'], ('diurnal', 'nocturnal'))
        self.assertIn('sun', ctx['by_body'])
        self.assertIn('north_node', ctx['by_body'])
        self.assertIn('south_node', ctx['by_body'])
        self.assertIn('highlights', ctx)
        self.assertIsInstance(ctx['highlights']['positives'], list)
        self.assertIsInstance(ctx['highlights']['attentions'], list)
        self.assertEqual(len(GOALS), 7)

        glossary_bodies = {
            item['body']
            for group in CLIENT_ASTRO_GLOSSARY
            for item in group['items']
        }
        self.assertIn('north_node', glossary_bodies)
        self.assertIn('south_node', glossary_bodies)

    def test_curation_4_cities_share_link_isolation_and_pdf_bridge(self):
        client, token, path = self.app_client()
        chart_id = self.create_case(client, token)

        lisbon = search(DATA / 'catalog.sqlite', 'Lisbon')[0]
        tokyo = search(DATA / 'catalog.sqlite', 'Tokyo')[0]
        paris = search(DATA / 'catalog.sqlite', 'Paris')[0]
        madrid = search(DATA / 'catalog.sqlite', 'Madrid')[0]

        save_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'in_mundo',
                'regions_submitted': '1',
                'bodies': list(DEFAULT_BODIES) + ['north_node', 'south_node'],
                'radius_km': '200',
                'relocated_location_ids': [lisbon['id'], tokyo['id'], paris['id'], madrid['id']],
                f'curated_goal_{lisbon["id"]}': 'lar',
                f'curated_horizon_{lisbon["id"]}': 'moradia',
                f'curated_note_{lisbon["id"]}': 'Excelente equilíbrio para construir raízes com leveza.',
                f'curated_goal_{tokyo["id"]}': 'carreira',
                f'curated_horizon_{tokyo["id"]}': 'temporada',
                f'curated_note_{tokyo["id"]}': 'Ritmo forte de crescimento profissional por 1 a 2 anos.',
                'notes': 'Síntese geral do atendimento.',
                'generate_share': '1',
            },
        )
        self.assertEqual(save_resp.status_code, 302)
        draft_id = int(re.search(r'draft_id=(\d+)', save_resp.location).group(1))

        studio_html = client.get(save_resp.location).get_data(as_text=True)
        self.assertIn('<h2>Mapa Natal</h2>', studio_html)
        self.assertNotIn('Contexto Natal', studio_html)
        self.assertNotIn('Mapa Natal · Camada 2', studio_html)
        self.assertNotIn('Casas Placidus', studio_html)
        self.assertIn('<h2>Mapa AstroCartoGráfico</h2>', studio_html)
        self.assertNotIn('Mapa astrocartográfico interativo', studio_html)
        self.assertIn('id="studio-sect-info-btn"', studio_html)
        self.assertIn('id="studio-sect-info-popover"', studio_html)
        self.assertIn('studio-sect-planet-row', studio_html)
        self.assertIn('studio-sign-badge', studio_html)
        self.assertIn('Astros no Mapa AstroCartoGráfico', studio_html)
        guide_pos = studio_html.index('Guia do Astrólogo')
        transits_pos = studio_html.index('Trânsitos nos Relocados')
        copy_pos = studio_html.index('Copiar link do cliente')
        open_pos = studio_html.index('Abrir Visão do Cliente')
        self.assertLess(guide_pos, transits_pos)
        self.assertLess(transits_pos, copy_pos)
        self.assertLess(copy_pos, open_pos)
        self.assertIn('id="studio-goal-select"', studio_html)
        self.assertIn('id="astro-inspector-info-btn"', studio_html)
        self.assertIn('studio-natal-wheel', studio_html)
        self.assertIn('Pontos positivos · Linhas favoráveis', studio_html)
        self.assertIn('Pontos de atenção · Tensões natais', studio_html)
        self.assertIn('Guia do Astrólogo', studio_html)
        self.assertNotIn('Guia do Astrólogo (4 Camadas)', studio_html)
        self.assertIn('/cliente/astrocartografia/', studio_html)

        store = Storage(path / 'atendimentos.sqlite')
        share = store.get_astrocartography_share_for_chart(chart_id)
        self.assertIsNotNone(share)
        share_token = share['token']

        client_resp = client.get(
            f'/cliente/astrocartografia/{share_token}',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(client_resp.status_code, 200)
        client_html = client_resp.get_data(as_text=True)
        self.assertIn('Locais Selecionados para Você', client_html)
        self.assertIn('Principais linhas planetárias neste local', client_html)
        self.assertIn('client-line-glyph', client_html)
        self.assertIn('id="guide-momento-do-ceu"', client_html)
        self.assertLess(
            client_html.index('Como ler seu mapa'),
            client_html.index('Instalar app'),
        )
        self.assertIn('Excelente equilíbrio para construir raízes com leveza.', client_html)
        self.assertIn('Explore seu mapa', client_html)
        self.assertIn('client-goal-select', client_html)
        self.assertNotIn('O que você quer explorar?', client_html)
        self.assertNotIn('Explore seu Mapa por Intenção', client_html)
        self.assertIn('Nodo Norte', client_html)
        self.assertIn('Nodo Sul', client_html)
        self.assertNotIn(f'/mapas/{chart_id}', client_html)
        self.assertNotIn('Atendimentos', client_html)

        inspect_resp = client.get(
            f'/api/cliente/astrocartografia/{share_token}/inspecionar?location_id={lisbon["id"]}&goal=lar',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(inspect_resp.status_code, 200)
        inspect_json = inspect_resp.get_json()
        self.assertTrue(inspect_json['is_curated'])
        self.assertEqual(
            inspect_json['curated_note'],
            'Excelente equilíbrio para construir raízes com leveza.',
        )
        self.assertIn('profile_label', inspect_json['lines'][0]['interpretation'])

        self.assertEqual(
            client.get('/cliente/astrocartografia/token-invalido', headers={'Host': 'portal.externo.example'}).status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/mapas/{chart_id}/astrocartografia', headers={'Host': 'portal.externo.example'}).status_code,
            403,
        )

        preview_resp = client.get(f'/astrocartografia/{draft_id}/previa')
        self.assertEqual(preview_resp.status_code, 200)
        preview_html = preview_resp.get_data(as_text=True)
        self.assertIn('Os 4 Cenários da Vida', preview_html)
        self.assertIn('Os 3 Ritmos', preview_html)
        self.assertIn('Lazer', preview_html)
        self.assertIn('Trabalho', preview_html)
        self.assertNotIn('>Fluxo<', preview_html)
        self.assertNotIn('>Construção<', preview_html)
        self.assertIn('Curadoria do Astrólogo', preview_html)
        self.assertIn('Excelente equilíbrio para construir raízes com leveza.', preview_html)
        self.assertIn(f'/cliente/astrocartografia/{share_token}', preview_html)
        self.assertNotIn('Recorte regional ·', preview_html)

        for page_html in (studio_html, client_html):
            self.assertNotIn('id="astro-base-tiles"', page_html)
            self.assertNotIn('id="astro-base-offline"', page_html)
            self.assertNotIn('data-astro-region=', page_html)
            self.assertNotIn('data-astro-angle=', page_html)
            self.assertNotIn('data-astro-body=', page_html)
            self.assertIn('Lazer', page_html)
            self.assertIn('Trabalho', page_html)
            map_payload = json.loads(
                re.search(
                    r'<script id="astro-map-data" type="application/json">(.*?)</script>',
                    page_html,
                    re.S,
                ).group(1)
            )
            self.assertIn('astro-glyph-svg', map_payload['body_glyph_svgs']['venus'])
            self.assertIn('astro-glyph-svg', map_payload['body_glyph_svgs']['mars'])
            self.assertEqual(map_payload['energy_profiles']['fluxo']['label'], 'Lazer')
            self.assertEqual(map_payload['energy_profiles']['construcao']['label'], 'Trabalho')

    def test_relocated_cities_auto_persist_and_reload_without_draft_id(self):
        client, token, _ = self.app_client()
        chart_id = self.create_case(client, token)

        lisbon = search(DATA / 'catalog.sqlite', 'Lisbon')[0]
        tokyo = search(DATA / 'catalog.sqlite', 'Tokyo')[0]

        add_lisbon = client.post(
            f'/mapas/{chart_id}/astrocartografia/cidades',
            data={
                'csrf': token,
                'action': 'add',
                'location_id': lisbon['id'],
            },
        )
        self.assertEqual(add_lisbon.status_code, 302)

        # Returning to /astrocartografia WITHOUT ?draft_id= must restore Lisbon automatically.
        reopened = client.get(f'/mapas/{chart_id}/astrocartografia')
        self.assertEqual(reopened.status_code, 200)
        reopened_html = reopened.get_data(as_text=True)
        self.assertIn(lisbon['name'], reopened_html)
        self.assertIn('<h2>Mapas Relocados</h2>', reopened_html)
        self.assertNotIn('Curadoria e Mapas Relocados', reopened_html)
        self.assertLess(
            reopened_html.index('id="mapas-relocados"'),
            reopened_html.index('id="radar-cidades"'),
        )
        self.assertIn('1/4 cidades', reopened_html)
        self.assertNotIn('1 peso em 4', reopened_html)

        # Save a custom note for Lisbon and general notes.
        save_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'in_mundo',
                'regions_submitted': '1',
                'bodies': list(DEFAULT_BODIES),
                'radius_km': '200',
                'relocated_location_ids': [lisbon['id']],
                f'curated_goal_{lisbon["id"]}': 'lar',
                f'curated_horizon_{lisbon["id"]}': 'moradia',
                f'curated_note_{lisbon["id"]}': 'Nota fixa de Lisboa.',
                'notes': 'Síntese geral preservada.',
            },
        )
        self.assertEqual(save_resp.status_code, 302)

        # Adding Tokyo via POST /cidades must preserve Lisbon's note and general notes.
        add_tokyo = client.post(
            f'/mapas/{chart_id}/astrocartografia/cidades',
            data={
                'csrf': token,
                'action': 'add',
                'location_id': tokyo['id'],
            },
        )
        self.assertEqual(add_tokyo.status_code, 302)

        after_add = client.get(f'/mapas/{chart_id}/astrocartografia').get_data(as_text=True)
        self.assertIn('2/4 cidades', after_add)
        self.assertIn('Nota fixa de Lisboa.', after_add)
        self.assertIn('Síntese geral preservada.', after_add)
        self.assertIn(tokyo['name'], after_add)

        # Removing Lisbon persists immediately and leaves Tokyo + general notes intact.
        remove_lisbon = client.post(
            f'/mapas/{chart_id}/astrocartografia/cidades',
            data={
                'csrf': token,
                'action': 'remove',
                'location_id': lisbon['id'],
            },
        )
        self.assertEqual(remove_lisbon.status_code, 302)

        after_remove = client.get(f'/mapas/{chart_id}/astrocartografia').get_data(as_text=True)
        self.assertIn('1/4 cidades', after_remove)
        self.assertIn(tokyo['name'], after_remove)
        self.assertIn('Síntese geral preservada.', after_remove)
        self.assertNotIn('Nota fixa de Lisboa.', after_remove)

    def test_parans_exclude_south_node_and_interpret_angles(self):
        from portal.astrocartography import ALL_BODIES
        from portal.astrocartography_interpretations import (
            describe_crossing,
            describe_crossing_client,
        )

        exact_chart = calculate_exact(datetime(1990, 7, 15, 10, 30), MACEIO, EPHE)
        astro_data = calculate_astrocartography(
            exact_chart,
            EPHE,
            bodies=list(ALL_BODIES),
            method='in_mundo',
        )
        crossings = find_line_crossings(astro_data)
        self.assertTrue(crossings)
        self.assertFalse(
            any(
                item['body_a'] == 'south_node' or item['body_b'] == 'south_node'
                for item in crossings
            ),
            'Nodo Sul nunca deve aparecer em parans.',
        )
        self.assertTrue(
            any(
                item['body_a'] == 'north_node' or item['body_b'] == 'north_node'
                for item in crossings
            ),
            'Nodo Norte deve continuar participando de parans com outros planetas.',
        )

        reading_mc_asc = describe_crossing('sun', 'MC', 'venus', 'ASC')
        self.assertIn('carreira', reading_mc_asc)
        self.assertIn('imagem pública', reading_mc_asc)
        self.assertIn('Vênus no Ascendente', reading_mc_asc)

        reading_jup_ic = describe_crossing('jupiter', 'IC', 'mercury', 'ASC')
        self.assertIn('expansão', reading_jup_ic)
        self.assertIn('criatividade', reading_jup_ic)
        self.assertIn('viagens', reading_jup_ic)
        self.assertIn('estrangeiras', reading_jup_ic)
        self.assertIn('lar', reading_jup_ic)
        self.assertIn('raízes', reading_jup_ic)
        self.assertIn('familiar', reading_jup_ic)

        client_reading = describe_crossing_client('jupiter', 'IC', 'mercury', 'ASC')
        self.assertEqual(client_reading['human_summary'], reading_jup_ic)

    def test_client_horizon_guidance_and_all_lines_option(self):
        # Criterion 4: describe_line with horizon returns contextual guidance and stays backwards-compatible
        legacy = describe_line('venus', 'MC', 120.0, goal_id='carreira')
        self.assertEqual(legacy['horizon_guidance'], '')

        viagem = describe_line('venus', 'MC', 120.0, goal_id='carreira', horizon='viagem')
        self.assertIn('viagem curta', viagem['horizon_guidance'].lower())

        moradia_pluto = describe_line('pluto', 'MC', 120.0, goal_id='carreira', horizon='moradia')
        self.assertIn('moradia', moradia_pluto['horizon_guidance'].lower())
        self.assertIn('profunda', moradia_pluto['horizon_guidance'].lower())

        fallback = describe_line('venus', 'MC', 120.0, horizon='invalido')
        self.assertIn('moradia', fallback['horizon_guidance'].lower())

        # Criteria 1, 2, 4, 5: client page and inspect API
        client, token, path = self.app_client()
        chart_id = self.create_case(client, token)
        lisbon = search(DATA / 'catalog.sqlite', 'Lisbon')[0]

        share_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/compartilhar',
            data={'csrf': token},
            follow_redirects=False,
        )
        self.assertEqual(share_resp.status_code, 302)
        store = Storage(path / 'atendimentos.sqlite')
        share = store.get_astrocartography_share_for_chart(chart_id)
        share_token = share['token']

        page_resp = client.get(
            f'/cliente/astrocartografia/{share_token}',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(page_resp.status_code, 200)
        html = page_resp.get_data(as_text=True)

        idx_all = html.index('<option value="__all__" selected>Todas as linhas</option>')
        idx_clean = html.index('<option value="">Mapa limpo (ocultar linhas)</option>')
        idx_first_goal = html.index('<option value="carreira">')
        self.assertLess(idx_all, idx_clean)
        self.assertLess(idx_clean, idx_first_goal)

        self.assertIn('data-astro-horizon="viagem"', html)
        self.assertIn('data-astro-horizon="temporada"', html)
        self.assertIn('data-astro-horizon="moradia"', html)
        self.assertIn('id="studio-horizon-tip"', html)

        inspect_viagem = client.get(
            f'/api/cliente/astrocartografia/{share_token}/inspecionar'
            f'?location_id={lisbon["id"]}&goal=__all__&horizon=viagem',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(inspect_viagem.status_code, 200)
        payload = inspect_viagem.get_json()
        self.assertEqual(payload['horizon'], 'viagem')
        self.assertTrue(payload['lines'])
        self.assertIn('viagem curta', payload['lines'][0]['interpretation']['horizon_guidance'].lower())

        inspect_invalid = client.get(
            f'/api/cliente/astrocartografia/{share_token}/inspecionar'
            f'?location_id={lisbon["id"]}&horizon=desconhecido',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(inspect_invalid.status_code, 200)
        self.assertEqual(inspect_invalid.get_json()['horizon'], 'moradia')

    def test_client_radar_section_and_endpoints(self):
        client, token, path = self.app_client()
        chart_id = self.create_case(client, token)
        lisbon = search(DATA / 'catalog.sqlite', 'Lisbon')[0]

        share_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/compartilhar',
            data={'csrf': token},
            follow_redirects=False,
        )
        self.assertEqual(share_resp.status_code, 302)
        store = Storage(path / 'atendimentos.sqlite')
        share = store.get_astrocartography_share_for_chart(chart_id)
        share_token = share['token']

        page_resp = client.get(
            f'/cliente/astrocartografia/{share_token}',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(page_resp.status_code, 200)
        html = page_resp.get_data(as_text=True)

        idx_map = html.index('id="explorar-mapa"')
        idx_radar = html.index('id="radar-cidades"')
        idx_saved = html.index('id="locais-salvos"')
        self.assertLess(idx_map, idx_radar)
        self.assertLess(idx_radar, idx_saved)
        self.assertIn(f'/api/cliente/astrocartografia/{share_token}/radar', html)
        self.assertIn(f'/api/cliente/astrocartografia/{share_token}/paises', html)

        radar_default = client.get(
            f'/api/cliente/astrocartografia/{share_token}/radar?region=south_america&radius_km=250',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(radar_default.status_code, 200)
        default_payload = radar_default.get_json()
        self.assertIn('cities', default_payload)
        self.assertIn('mode', default_payload)
        self.assertEqual(default_payload['radius_km'], 250)

        radar_goal = client.get(
            f'/api/cliente/astrocartografia/{share_token}/radar?region=world&radius_km=300&goal=carreira',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(radar_goal.status_code, 200)
        self.assertEqual(radar_goal.get_json()['radius_km'], 300)

        radar_clean = client.get(
            f'/api/cliente/astrocartografia/{share_token}/radar?lat={lisbon["latitude"]}&lon={lisbon["longitude"]}&radius_km=250&line_keys_applied=1',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(radar_clean.status_code, 200)
        clean_payload = radar_clean.get_json()
        self.assertEqual(clean_payload['mode'], 'location')

        countries_resp = client.get(
            f'/api/cliente/astrocartografia/{share_token}/paises?q=Bra',
            headers={'Host': 'portal.externo.example'},
        )
        self.assertEqual(countries_resp.status_code, 200)
        self.assertIn('Brasil', countries_resp.get_json())

    def test_client_saved_places_crud_limits_dedup_and_isolation(self):
        client, token, path = self.app_client()
        chart_a = self.create_case(client, token)
        chart_b = self.create_case(client, token)
        lisbon = search(DATA / 'catalog.sqlite', 'Lisbon')[0]

        # Pin Lisbon in chart_a curation to verify client saves never alter astrologer curation
        add_curated = client.post(
            f'/mapas/{chart_a}/astrocartografia/cidades',
            data={
                'csrf': token,
                'action': 'add',
                'location_id': lisbon['id'],
            },
            follow_redirects=False,
        )
        self.assertEqual(add_curated.status_code, 302)

        client.post(f'/mapas/{chart_a}/astrocartografia/compartilhar', data={'csrf': token})
        client.post(f'/mapas/{chart_b}/astrocartografia/compartilhar', data={'csrf': token})
        store = Storage(path / 'atendimentos.sqlite')
        token_a = store.get_astrocartography_share_for_chart(chart_a)['token']
        token_b = store.get_astrocartography_share_for_chart(chart_b)['token']
        draft_before = store.latest_astrocartography_draft(chart_a)['data']

        ext_headers = {'Host': 'portal.externo.example'}

        # Initial empty state
        initial_html = client.get(
            f'/cliente/astrocartografia/{token_a}',
            headers=ext_headers,
        ).get_data(as_text=True)
        self.assertIn('id="locais-salvos"', initial_html)
        self.assertIn('Você ainda não salvou nenhum local', initial_html)

        # Non-JSON rejected with 415
        bad_ct = client.post(
            f'/api/cliente/astrocartografia/{token_a}/locais-salvos',
            data='plain text',
            content_type='text/plain',
            headers=ext_headers,
        )
        self.assertEqual(bad_ct.status_code, 415)

        # Invalid coordinates rejected with 400
        bad_lat = client.post(
            f'/api/cliente/astrocartografia/{token_a}/locais-salvos',
            json={'latitude': 95, 'longitude': -46.63, 'name': 'Fora'},
            headers=ext_headers,
        )
        self.assertEqual(bad_lat.status_code, 400)

        # Save catalog city -> 201
        save_city = client.post(
            f'/api/cliente/astrocartografia/{token_a}/locais-salvos',
            json={
                'location_id': lisbon['id'],
                'latitude': lisbon['latitude'],
                'longitude': lisbon['longitude'],
                'goal_id': 'lar',
                'horizon': 'temporada',
            },
            headers=ext_headers,
        )
        self.assertEqual(save_city.status_code, 201)
        city_place = save_city.get_json()['place']
        self.assertEqual(city_place['location_id'], lisbon['id'])
        self.assertIn('Lisbon', city_place['name'])
        self.assertEqual(city_place['goal_id'], 'lar')
        self.assertEqual(city_place['horizon'], 'temporada')
        self.assertEqual(city_place['horizon_short_label'], 'Temporada')
        self.assertTrue(len(city_place['nearest_lines']) <= 2)

        # Duplicate catalog city -> 409 already_saved
        dup_city = client.post(
            f'/api/cliente/astrocartografia/{token_a}/locais-salvos',
            json={
                'location_id': lisbon['id'],
                'latitude': lisbon['latitude'],
                'longitude': lisbon['longitude'],
            },
            headers=ext_headers,
        )
        self.assertEqual(dup_city.status_code, 409)
        self.assertEqual(dup_city.get_json()['code'], 'already_saved')

        # Save free point with custom name and goal_id="__all__" normalized to ""
        save_free = client.post(
            f'/api/cliente/astrocartografia/{token_a}/locais-salvos',
            json={
                'latitude': -23.5505,
                'longitude': -46.6333,
                'name': '  Praia favorita  ',
                'goal_id': '__all__',
                'horizon': 'viagem',
            },
            headers=ext_headers,
        )
        self.assertEqual(save_free.status_code, 201)
        free_place = save_free.get_json()['place']
        self.assertIsNone(free_place['location_id'])
        self.assertEqual(free_place['name'], 'Praia favorita')
        self.assertEqual(free_place['goal_id'], '')
        self.assertEqual(free_place['goal_short_label'], '')
        self.assertEqual(free_place['horizon'], 'viagem')

        # Duplicate free point within 0.005 deg -> 409 already_saved
        dup_free = client.post(
            f'/api/cliente/astrocartografia/{token_a}/locais-salvos',
            json={
                'latitude': -23.5520,
                'longitude': -46.6350,
                'name': 'Mesmo lugar',
            },
            headers=ext_headers,
        )
        self.assertEqual(dup_free.status_code, 409)
        self.assertEqual(dup_free.get_json()['code'], 'already_saved')

        # Save free point with empty name -> fallback coordinate label
        save_unnamed = client.post(
            f'/api/cliente/astrocartografia/{token_a}/locais-salvos',
            json={
                'latitude': -10.12,
                'longitude': -40.34,
                'name': '   ',
            },
            headers=ext_headers,
        )
        self.assertEqual(save_unnamed.status_code, 201)
        unnamed_place = save_unnamed.get_json()['place']
        self.assertIn('Ponto salvo', unnamed_place['name'])
        self.assertIn('-10.12', unnamed_place['name'])

        # Reload renders newest-first and preserves saved places
        reloaded_html = client.get(
            f'/cliente/astrocartografia/{token_a}',
            headers=ext_headers,
        ).get_data(as_text=True)
        self.assertLess(
            reloaded_html.index(unnamed_place['name']),
            reloaded_html.index('Praia favorita'),
        )
        self.assertLess(
            reloaded_html.index('Praia favorita'),
            reloaded_html.index(city_place['name']),
        )

        # Isolation: token_b cannot see or delete token_a's saved places; invalid token -> 404
        html_b = client.get(
            f'/cliente/astrocartografia/{token_b}',
            headers=ext_headers,
        ).get_data(as_text=True)
        self.assertNotIn('Praia favorita', html_b)

        cross_del = client.delete(
            f'/api/cliente/astrocartografia/{token_b}/locais-salvos/{free_place["id"]}',
            headers=ext_headers,
        )
        self.assertEqual(cross_del.status_code, 404)

        invalid_token_post = client.post(
            '/api/cliente/astrocartografia/token-invalido/locais-salvos',
            json={'latitude': 0, 'longitude': 0},
            headers=ext_headers,
        )
        self.assertEqual(invalid_token_post.status_code, 404)

        # Delete works for owner token
        del_ok = client.delete(
            f'/api/cliente/astrocartografia/{token_a}/locais-salvos/{free_place["id"]}',
            headers=ext_headers,
        )
        self.assertEqual(del_ok.status_code, 200)
        self.assertTrue(del_ok.get_json()['deleted'])

        # Limit of 30 saved places -> 31st returns 422 limit_reached
        share_b = store.get_astrocartography_share_by_token(token_b)
        for i in range(30):
            store.add_client_saved_place(
                share_b['id'],
                location_id=None,
                name=f'Ponto {i}',
                latitude=-30.0 + i * 1.5,
                longitude=-50.0 + i * 1.5,
            )
        over_limit = client.post(
            f'/api/cliente/astrocartografia/{token_b}/locais-salvos',
            json={'latitude': 45.0, 'longitude': 10.0, 'name': 'Trigésimo primeiro'},
            headers=ext_headers,
        )
        self.assertEqual(over_limit.status_code, 422)
        self.assertEqual(over_limit.get_json()['code'], 'limit_reached')

        # Astrologer curation draft untouched
        draft_after = store.latest_astrocartography_draft(chart_a)['data']
        self.assertEqual(draft_before, draft_after)

    def test_city_regional_crops_clustering_and_pdf_preview(self):
        sao_paulo = get_location(DATA / 'catalog.sqlite', search(DATA / 'catalog.sqlite', 'São Paulo', limit=1)[0]['id'])
        rio = get_location(DATA / 'catalog.sqlite', search(DATA / 'catalog.sqlite', 'Rio de Janeiro', limit=1)[0]['id'])
        lisbon = get_location(DATA / 'catalog.sqlite', search(DATA / 'catalog.sqlite', 'Lisboa', limit=1)[0]['id'])

        crops = build_city_regional_crops([sao_paulo, rio, lisbon])
        self.assertEqual(len(crops), 2)
        self.assertIn('São Paulo', crops[0]['title'])
        self.assertIn('Rio de Janeiro', crops[0]['title'])
        self.assertEqual(len(crops[0]['cities']), 2)
        self.assertEqual(len(crops[1]['cities']), 1)
        self.assertEqual(crops[1]['title'], 'Lisbon, Portugal')

        for crop in crops:
            lon_min, lon_max, lat_min, lat_max = crop['bbox']
            for city in crop['cities']:
                self.assertLessEqual(lon_min, city['longitude'])
                self.assertGreaterEqual(lon_max, city['longitude'])
                self.assertLessEqual(lat_min, city['latitude'])
                self.assertGreaterEqual(lat_max, city['latitude'])

        client, token, _ = self.app_client()
        chart_id = self.create_case(client, token)

        save_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'in_mundo',
                'regions_submitted': '1',
                'include_city_crops': '1',
                'bodies': ['sun', 'moon', 'venus', 'jupiter'],
                'radius_km': '150',
                'relocated_location_ids': [sao_paulo['id'], rio['id'], lisbon['id']],
            },
        )
        self.assertEqual(save_resp.status_code, 302)
        draft_id = int(re.search(r'draft_id=(\d+)', save_resp.location).group(1))

        studio_html = client.get(save_resp.location).get_data(as_text=True)
        self.assertIn('id="pdf-include-city-crops"', studio_html)
        self.assertIn('2 recortes automáticos:', studio_html)

        preview_resp = client.get(f'/astrocartografia/{draft_id}/previa')
        self.assertEqual(preview_resp.status_code, 200)
        preview_html = preview_resp.get_data(as_text=True)
        self.assertIn(f'Recorte regional · {crops[0]["title"]}', preview_html)
        self.assertIn(f'Recorte regional · {crops[1]["title"]}', preview_html)
        self.assertNotIn('Recorte regional · Europa', preview_html)
        self.assertNotIn('Recorte regional · América do Sul / Brasil', preview_html)

    def test_radar_location_fallback_relocated_attributes_and_pdf_radar_markers(self):
        maragogi = next(
            item
            for item in search(DATA / 'catalog.sqlite', 'Maragogi', limit=10)
            if item['country'] == 'Brasil'
        )
        maceio = next(
            item
            for item in search(DATA / 'catalog.sqlite', 'Maceió', limit=10)
            if item['region'] == 'AL' and item['country'] == 'Brasil'
        )

        # 1) Fallback por proximidade ao local quando não há linha ativa
        fallback_cities, mode = find_radar_cities(
            {'lines': []},
            DATA / 'catalog.sqlite',
            radius_km=150,
            bbox=(-49.0, -21.0, -17.0, -1.0),
            reference_points=[(maragogi['latitude'], maragogi['longitude'])],
            exclude_ids={maragogi['id']},
            fallback_limit=14,
        )
        self.assertEqual(mode, 'location')
        self.assertTrue(len(fallback_cities) >= 5)
        self.assertTrue(all(city['population'] >= 100000 for city in fallback_cities))
        self.assertTrue(all(city['line_label'] == 'Sem linha ativa' for city in fallback_cities))
        distances = [city['distance_km'] for city in fallback_cities]
        self.assertEqual(distances, sorted(distances))
        self.assertIn('Maceió', [city['name'] for city in fallback_cities[:5]])

        # Excluir a própria cidade selecionada quando ela tem >= 100k habitantes
        maceio_fallback, maceio_mode = find_radar_cities(
            {'lines': []},
            DATA / 'catalog.sqlite',
            radius_km=150,
            bbox=(-49.0, -21.0, -17.0, -1.0),
            reference_points=[(maceio['latitude'], maceio['longitude'])],
            exclude_ids={maceio['id']},
            fallback_limit=10,
        )
        self.assertEqual(maceio_mode, 'location')
        self.assertNotIn(maceio['id'], [city['id'] for city in maceio_fallback])

        # 2) SVG renderiza radar-marker sem duplicar relocated_points
        svg = render_map_svg(
            {'lines': [], 'zeniths': []},
            MAPS,
            bbox=(-49.0, -21.0, -17.0, -1.0),
            scale='50m',
            width=760,
            height=440,
            relocated_points=[maragogi],
            radar_points=fallback_cities[:8],
            clip_id='test-radar-markers',
        )
        self.assertIn('class="relocated-marker"', svg)
        self.assertIn('class="radar-marker"', svg)
        self.assertIn('Maceió', svg)

        # 3) API /radar retorna fallback quando ponto selecionado não tem linha ativa
        client, token, _ = self.app_client()
        chart_id = self.create_case(client, token)
        radar_fallback_resp = client.get(
            f'/api/mapas/{chart_id}/astrocartografia/radar'
            f'?lat={maragogi["latitude"]}&lon={maragogi["longitude"]}'
            f'&label=Maragogi&location_id={maragogi["id"]}&angles_applied=1'
        )
        self.assertEqual(radar_fallback_resp.status_code, 200)
        radar_payload = radar_fallback_resp.get_json()
        self.assertEqual(radar_payload['mode'], 'location')
        self.assertTrue(len(radar_payload['cities']) >= 5)
        self.assertIn('Maceió', [c['name'] for c in radar_payload['cities'][:5]])

        # 4) Página do astrólogo traz atributos de sincronização nos cards relocados + prévia PDF plota cidades no recorte
        save_resp = client.post(
            f'/mapas/{chart_id}/astrocartografia/rascunho',
            data={
                'csrf': token,
                'method': 'in_mundo',
                'regions_submitted': '1',
                'include_city_crops': '1',
                'bodies': ['pluto'],
                'radius_km': '50',
                'relocated_location_ids': [maragogi['id']],
            },
        )
        self.assertEqual(save_resp.status_code, 302)
        draft_id = int(re.search(r'draft_id=(\d+)', save_resp.location).group(1))

        studio_html = client.get(save_resp.location).get_data(as_text=True)
        self.assertIn(f'data-relocated-card="{maragogi["id"]}"', studio_html)
        self.assertIn('data-relocated-lat="', studio_html)
        self.assertIn('data-relocated-lon="', studio_html)
        self.assertIn('data-relocated-label="', studio_html)
        self.assertIn('id="astro-radar-mode-note"', studio_html)
        self.assertIn('id="astro-radar-col-distance"', studio_html)

        preview_resp = client.get(f'/astrocartografia/{draft_id}/previa')
        self.assertEqual(preview_resp.status_code, 200)
        preview_html = preview_resp.get_data(as_text=True)
        self.assertIn('Recorte regional · Maragogi', preview_html)
        self.assertIn('Cidades próximas ao local selecionado', preview_html)
        self.assertIn('class="radar-marker"', preview_html)
        self.assertIn('Maceió', preview_html)
