"""Testes de Trânsitos sobre Mapas Relocados (Astrocartografia) — S1..S4."""

import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from portal.app import create_app
from portal.auth import AuthConfig
from portal.relocated_transits import (
    evaluate_city_relocated_transits,
    evaluate_relocated_transits,
    parse_transit_date,
    today_iso,
)
from portal.storage import Storage

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / 'data'
EPHE_DIR = DATA_DIR / 'ephe'
CATALOG_PATH = DATA_DIR / 'catalog.sqlite'
MAPS_DIR = DATA_DIR / 'maps'


def _sample_chart(*, uncertainty=None):
    chart = {
        'schema_version': 1,
        'utc': '1990-08-19T09:15:00+00:00',
        'coordinates': {'latitude': -25.4284, 'longitude': -49.2733},
        'birth': {
            'local': '1990-08-19T06:15:00',
            'timezone': 'America/Sao_Paulo',
            'historical_review_required': False,
            'location': {
                'name': 'Curitiba',
                'region': 'PR',
                'country': 'Brasil',
                'latitude': -25.4284,
                'longitude': -49.2733,
                'timezone': 'America/Sao_Paulo',
                'source': 'test',
                'source_version': '1',
            },
        },
        'houses': [
            148.0, 178.0, 208.0, 238.0, 268.0, 298.0,
            328.0, 358.0, 28.0, 58.0, 88.0, 118.0,
        ],
        'points': {
            'sun': {'longitude': 146.2, 'sign': 'leo', 'retrograde': False, 'speed': 0.96},
            'moon': {'longitude': 138.8, 'sign': 'leo', 'retrograde': False, 'speed': 13.1},
            'mercury': {'longitude': 168.4, 'sign': 'virgo', 'retrograde': False, 'speed': 1.2},
            'venus': {'longitude': 127.5, 'sign': 'leo', 'retrograde': False, 'speed': 1.1},
            'mars': {'longitude': 56.1, 'sign': 'taurus', 'retrograde': False, 'speed': 0.6},
            'jupiter': {'longitude': 121.3, 'sign': 'leo', 'retrograde': False, 'speed': 0.1},
            'saturn': {'longitude': 289.4, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.04},
            'uranus': {'longitude': 276.2, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.02},
            'neptune': {'longitude': 282.1, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.01},
            'pluto': {'longitude': 225.3, 'sign': 'scorpio', 'retrograde': False, 'speed': 0.02},
            'north_node': {'longitude': 306.0, 'sign': 'aquarius', 'retrograde': True, 'speed': -0.05},
            'south_node': {'longitude': 126.0, 'sign': 'leo', 'retrograde': True, 'speed': -0.05},
            'ascendant': {'longitude': 148.0, 'sign': 'leo', 'retrograde': None, 'speed': None},
            'midheaven': {'longitude': 58.0, 'sign': 'taurus', 'retrograde': None, 'speed': None},
        },
        'aspects': [],
        'warnings': [],
    }
    if uncertainty:
        chart['uncertainty'] = uncertainty
    return chart


def _sample_location(loc_id='florianopolis', name='Florianópolis', region='SC', country='Brasil', lat=-27.5954, lon=-48.5480):
    return {
        'id': loc_id,
        'name': name,
        'region': region,
        'country': country,
        'latitude': lat,
        'longitude': lon,
        'population': 500000,
    }


class RelocatedTransitsEngineTests(unittest.TestCase):
    """Testes unitários do motor de cálculo (S1-3)."""

    def test_parse_transit_date_bounds_and_format(self):
        self.assertEqual(parse_transit_date('2026-06-15').isoformat(), '2026-06-15')
        self.assertEqual(parse_transit_date('1900-01-01').isoformat(), '1900-01-01')
        self.assertEqual(parse_transit_date('2100-12-31').isoformat(), '2100-12-31')
        with self.assertRaises(ValueError):
            parse_transit_date('1899-12-31')
        with self.assertRaises(ValueError):
            parse_transit_date('2101-01-01')
        with self.assertRaises(ValueError):
            parse_transit_date('15/06/2026')
        with self.assertRaises(ValueError):
            parse_transit_date('not-a-date')

    @unittest.skipUnless(EPHE_DIR.exists(), 'Swiss Ephemeris indisponível')
    def test_axis_deduplication_conjunction_dsc_wins_over_opposition_asc(self):
        chart = _sample_chart()
        loc = _sample_location()
        # Mock relocated_chart com ASC=180°, DSC=0°, MC=90°, IC=270°
        fake_relocated = {
            'location': loc,
            'chart': {
                'houses': [180.0, 210.0, 240.0, 270.0, 300.0, 330.0, 0.0, 30.0, 60.0, 90.0, 120.0, 150.0],
                'points': chart['points'],
            },
            'nearest_lines': [],
        }
        # Saturno a 0.5° (conjunção exata ao DSC 0° e oposição exata ao ASC 180°),
        # Júpiter a 140° (fora de orbe de qualquer ângulo 0/90/180/270)
        fake_sky = {
            'saturn': {'key': 'saturn', 'name': 'Saturno', 'glyph': '♄', 'longitude': 0.5, 'retrograde': False, 'is_outer': True},
            'jupiter': {'key': 'jupiter', 'name': 'Júpiter', 'glyph': '♃', 'longitude': 140.0, 'retrograde': False, 'is_outer': True},
            'uranus': {'key': 'uranus', 'name': 'Urano', 'glyph': '♅', 'longitude': 45.0, 'retrograde': False, 'is_outer': True},
            'neptune': {'key': 'neptune', 'name': 'Netuno', 'glyph': '♆', 'longitude': 135.0, 'retrograde': False, 'is_outer': True},
            'pluto': {'key': 'pluto', 'name': 'Plutão', 'glyph': '♇', 'longitude': 225.0, 'retrograde': False, 'is_outer': True},
        }
        result = evaluate_city_relocated_transits(
            chart,
            loc,
            '2026-06-15',
            EPHE_DIR,
            include_fast=False,
            curated_city={'goal': 'amor', 'horizon': 'moradia'},
            sky=fake_sky,
            relocated_chart=fake_relocated,
        )
        saturn_horizon = [
            h for h in result['angle_hits']
            if h['planet_key'] == 'saturn' and h['angle_key'] in ('ASC', 'DSC')
        ]
        self.assertEqual(len(saturn_horizon), 1)
        self.assertEqual(saturn_horizon[0]['aspect_id'], 'conjunction')
        self.assertEqual(saturn_horizon[0]['angle_key'], 'DSC')
        # Júpiter fora de orbe não entra em angle_hits
        jupiter_hits = [h for h in result['angle_hits'] if h['planet_key'] == 'jupiter']
        self.assertEqual(jupiter_hits, [])
        self.assertEqual(len(result['slow_houses']), 5)
        self.assertIn(result['verdict']['status'], ('caution', 'harmonic', 'portal'))
        self.assertIn('<svg', result['biwheel_svg'])

    @unittest.skipUnless(EPHE_DIR.exists(), 'Swiss Ephemeris indisponível')
    def test_polar_latitude_degrades_gracefully_to_unavailable(self):
        chart = _sample_chart()
        polar_loc = _sample_location(
            loc_id='tromso',
            name='Tromsø',
            region='Troms',
            country='Noruega',
            lat=69.6492,
            lon=18.9553,
        )
        result = evaluate_city_relocated_transits(
            chart,
            polar_loc,
            '2026-06-15',
            EPHE_DIR,
            include_fast=True,
        )
        self.assertFalse(result['houses_available'])
        self.assertEqual(result['verdict']['status'], 'unavailable')
        self.assertEqual(result['angle_hits'], [])
        self.assertEqual(result['slow_houses'], [])
        self.assertEqual(result['biwheel_svg'], '')

    @unittest.skipUnless(EPHE_DIR.exists(), 'Swiss Ephemeris indisponível')
    def test_real_swisseph_evaluation_and_uncertainty_guard(self):
        chart = _sample_chart()
        loc = _sample_location()
        result = evaluate_relocated_transits(
            chart,
            [loc],
            EPHE_DIR,
            curated_by_id={loc['id']: {'goal': 'lar', 'horizon': 'moradia'}},
            transit_state={'global_date': '2026-06-15', 'include_fast': True, 'cities': {}},
        )
        self.assertEqual(result['global_date'], '2026-06-15')
        self.assertEqual(len(result['sky_strip']), 7)
        self.assertEqual(len(result['cities']), 1)
        city = result['cities'][0]
        self.assertTrue(city['houses_available'])
        self.assertEqual(len(city['slow_houses']), 5)
        self.assertIn(city['verdict']['status'], ('caution', 'harmonic', 'portal'))
        self.assertIn('<svg', city['biwheel_svg'])

        uncertain_chart = _sample_chart(uncertainty='unknown')
        with self.assertRaises(ValueError):
            evaluate_relocated_transits(uncertain_chart, [loc], EPHE_DIR)


class RelocatedTransitsS1RoutesTests(unittest.TestCase):
    """Testes de rotas S1: gancho na Astrocartografia, subpágina do Estúdio, API e guardas."""

    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix='relocated_transits_test_'))
        if EPHE_DIR.exists():
            os.symlink(EPHE_DIR, self.tmpdir / 'ephe')
        if CATALOG_PATH.exists():
            os.symlink(CATALOG_PATH, self.tmpdir / 'catalog.sqlite')
        if MAPS_DIR.exists():
            os.symlink(MAPS_DIR, self.tmpdir / 'maps')

        self.app = create_app(data_dir=self.tmpdir)
        self.app.config['TESTING'] = True
        self.store = Storage(self.tmpdir / 'atendimentos.sqlite')
        self.user_id = self.store.ensure_admin('local@localhost')

        self.appt_id = self.store.create_appointment(
            {
                'name': 'Camila Duarte',
                'birth_label': '19/08/1990, 06h15',
                'location_label': 'Curitiba, PR, Brasil',
                'question': 'Onde morar nos próximos anos?',
                'gender': 'female',
            },
            owner_user_id=self.user_id,
        )
        self.chart_id = self.store.save_chart(self.appt_id, _sample_chart())

        # Localidade real do catálogo offline
        from portal.locations import search
        matches = search(CATALOG_PATH, 'Florianópolis', limit=5) if CATALOG_PATH.exists() else []
        self.city_id = matches[0]['id'] if matches else None

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists(), 'Dados locais indisponíveis')
    def test_s1_empty_state_when_no_relocated_cities(self):
        client = self.app.test_client()
        resp = client.get(f'/mapas/{self.chart_id}/astrocartografia/transitos')
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('Nenhuma cidade foi fixada ainda', html)
        self.assertIn('Voltar à Astrocartografia', html)

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists(), 'Dados locais indisponíveis')
    def test_s1_studio_hook_subpage_defaults_and_live_api(self):
        self.assertIsNotNone(self.city_id)
        self.store.save_astrocartography_draft(
            self.chart_id,
            {
                'method': 'in_mundo',
                'region': 'south_america',
                'regions': ['south_america'],
                'bodies': ['sun', 'moon', 'mercury', 'venus', 'mars', 'jupiter', 'saturn', 'uranus', 'neptune', 'pluto'],
                'radius_km': 150,
                'country': '',
                'relocated_location_ids': [self.city_id],
                'curated_cities': [{'location_id': self.city_id, 'goal': 'lar', 'horizon': 'moradia', 'note': 'Ótima para lar.'}],
                'notes': '',
            },
        )
        client = self.app.test_client()

        # S1-1: Gancho na página principal de Astrocartografia
        main_resp = client.get(f'/mapas/{self.chart_id}/astrocartografia')
        self.assertEqual(main_resp.status_code, 200)
        main_html = main_resp.get_data(as_text=True)
        self.assertIn('Trânsitos nos Relocados', main_html)
        self.assertIn('Avaliar trânsitos locais', main_html)
        self.assertIn(f'/mapas/{self.chart_id}/astrocartografia/transitos?cidade={self.city_id}', main_html)

        # S1-2: Subpágina inicia com global_date=hoje e include_fast=True
        sub_resp = client.get(f'/mapas/{self.chart_id}/astrocartografia/transitos?cidade={self.city_id}')
        self.assertEqual(sub_resp.status_code, 200)
        sub_html = sub_resp.get_data(as_text=True)
        self.assertIn(f'value="{today_iso()}"', sub_html)
        self.assertIn('id="toggle-fast-triggers"', sub_html)
        self.assertIn('checked', sub_html)
        self.assertIn('relocated-transits-bootstrap', sub_html)

        # S1-6: API ao vivo recalcula com data específica e include_fast=0
        api_resp = client.get(
            f'/api/mapas/{self.chart_id}/astrocartografia/transitos?date=2026-06-15&include_fast=0'
        )
        self.assertEqual(api_resp.status_code, 200)
        payload = api_resp.get_json()
        self.assertEqual(payload['global_date'], '2026-06-15')
        self.assertFalse(payload['include_fast'])
        self.assertEqual(len(payload['sky_strip']), 5)
        self.assertEqual(len(payload['cities']), 1)
        self.assertIn('<svg', payload['cities'][0]['biwheel_svg'])

        # Data inválida -> 400
        bad_date = client.get(
            f'/api/mapas/{self.chart_id}/astrocartografia/transitos?date=1800-01-01'
        )
        self.assertEqual(bad_date.status_code, 400)

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists(), 'Dados locais indisponíveis')
    def test_s1_guards_uncertainty_auth_and_ownership(self):
        # Horário incerto -> 400
        uncertain_chart_id = self.store.save_chart(self.appt_id, _sample_chart(uncertainty='unknown'))
        client = self.app.test_client()
        self.assertEqual(
            client.get(f'/mapas/{uncertain_chart_id}/astrocartografia/transitos').status_code,
            400,
        )
        self.assertEqual(
            client.get(f'/api/mapas/{uncertain_chart_id}/astrocartografia/transitos?date=2026-06-15').status_code,
            400,
        )

        # Sem login e outro dono em modo autenticado
        auth_cfg = AuthConfig(
            admin_emails=('admin@example.com',),
            google_client_id='test-id',
            google_client_secret='test-secret',
        )
        auth_app = create_app(data_dir=self.tmpdir, auth_config=auth_cfg)
        auth_app.config['TESTING'] = True
        owner_id = self.store.create_user('dono@example.com', 'Dono', 'astrologer')
        other_id = self.store.create_user('outro@example.com', 'Outro', 'astrologer')
        other_appt = self.store.create_appointment(
            {
                'name': 'Cliente Privado',
                'birth_label': '19/08/1990, 06h15',
                'location_label': 'Curitiba, PR, Brasil',
            },
            owner_user_id=owner_id,
        )
        private_chart_id = self.store.save_chart(other_appt, _sample_chart())

        anon = auth_app.test_client()
        self.assertEqual(
            anon.get(f'/mapas/{private_chart_id}/astrocartografia/transitos').status_code,
            302,
        )
        self.assertEqual(
            anon.get(f'/api/mapas/{private_chart_id}/astrocartografia/transitos?date=2026-06-15').status_code,
            401,
        )

        # Logado como outro astrólogo -> 404 anti-enumeração
        with anon.session_transaction() as sess:
            sess['user_id'] = other_id
            sess['csrf'] = 'tok'
        self.assertEqual(
            anon.get(f'/mapas/{private_chart_id}/astrocartografia/transitos').status_code,
            404,
        )
        self.assertEqual(
            anon.get(f'/api/mapas/{private_chart_id}/astrocartografia/transitos?date=2026-06-15').status_code,
            404,
        )


if __name__ == '__main__':
    unittest.main()
