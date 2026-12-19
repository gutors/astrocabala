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

        # Mesmo quando goal_angle == 'ASC' (vitalidade), conjunção ao DSC deve vencer oposição ao ASC
        result_goal_asc = evaluate_city_relocated_transits(
            chart,
            loc,
            '2026-06-15',
            EPHE_DIR,
            include_fast=False,
            curated_city={'goal': 'vitalidade', 'horizon': 'moradia'},
            sky={
                **fake_sky,
                'saturn': {'key': 'saturn', 'name': 'Saturno', 'glyph': '♄', 'longitude': 0.0, 'retrograde': False, 'is_outer': True},
            },
            relocated_chart=fake_relocated,
        )
        saturn_horizon_asc = [
            h for h in result_goal_asc['angle_hits']
            if h['planet_key'] == 'saturn' and h['angle_key'] in ('ASC', 'DSC')
        ]
        self.assertEqual(len(saturn_horizon_asc), 1)
        self.assertEqual(saturn_horizon_asc[0]['id'], 'saturn_conjunction_DSC')
        # Júpiter fora de orbe não entra em angle_hits
        jupiter_hits = [h for h in result['angle_hits'] if h['planet_key'] == 'jupiter']
        self.assertEqual(jupiter_hits, [])
        self.assertEqual(len(result['slow_houses']), 5)
        self.assertIn(result['verdict']['status'], ('caution', 'harmonic', 'neutral'))
        self.assertIn(result['verdict']['pill_label'], ('Atenção', 'Favorável', 'Neutro'))
        self.assertIn('<svg', result['biwheel_svg'])

    @unittest.skipUnless(EPHE_DIR.exists(), 'Swiss Ephemeris indisponível')
    def test_angles_only_conjunction_within_2_deg_and_natal_cross_within_3_deg(self):
        chart = _sample_chart()
        # Define planetas natais específicos para testar o cruzamento (≤ 3°: ☌, □, ☍)
        chart['points'] = {
            'sun': {'longitude': 91.5, 'retrograde': False},     # ☌ Saturno (1.5° -> entra)
            'moon': {'longitude': 182.8, 'retrograde': False},   # □ Saturno (2.8° -> entra)
            'mercury': {'longitude': 270.2, 'retrograde': False},  # ☍ Saturno (0.2° -> entra primeiro)
            'venus': {'longitude': 210.0, 'retrograde': False},  # △ Saturno (trígono -> NÃO entra)
            'mars': {'longitude': 93.4, 'retrograde': False},    # ☌ Saturno (3.4° > 3.0° -> NÃO entra)
        }
        loc = _sample_location()
        # ASC=180°, DSC=0°, MC=90°, IC=270°
        fake_relocated = {
            'location': loc,
            'chart': {
                'houses': [180.0, 210.0, 240.0, 270.0, 300.0, 330.0, 0.0, 30.0, 60.0, 90.0, 120.0, 150.0],
                'points': chart['points'],
            },
            'nearest_lines': [],
        }
        fake_sky = {
            # Saturno a 90.0° -> conjunção exata ao MC (0.0° ≤ 2.0°)
            'saturn': {'key': 'saturn', 'name': 'Saturno', 'glyph': '♄', 'longitude': 90.0, 'retrograde': False, 'is_outer': True},
            # Júpiter a 92.2° -> 2.2° do MC (> 2.0° -> NÃO entra)
            'jupiter': {'key': 'jupiter', 'name': 'Júpiter', 'glyph': '♃', 'longitude': 92.2, 'retrograde': False, 'is_outer': True},
            # Urano a 120.0° -> 60° do ASC / 120° do DSC / 30° do MC (não é conjunção -> NÃO entra)
            'uranus': {'key': 'uranus', 'name': 'Urano', 'glyph': '♅', 'longitude': 120.0, 'retrograde': False, 'is_outer': True},
            # Netuno a 150.0° -> 60° do MC / 120° do IC (não é conjunção -> NÃO entra)
            'neptune': {'key': 'neptune', 'name': 'Netuno', 'glyph': '♆', 'longitude': 150.0, 'retrograde': False, 'is_outer': True},
            # Plutão a 45.0° -> fora de orbe de qualquer eixo
            'pluto': {'key': 'pluto', 'name': 'Plutão', 'glyph': '♇', 'longitude': 45.0, 'retrograde': False, 'is_outer': True},
        }
        result = evaluate_city_relocated_transits(
            chart,
            loc,
            '2026-06-15',
            EPHE_DIR,
            include_fast=False,
            curated_city={'goal': 'carreira', 'horizon': 'moradia'},
            sky=fake_sky,
            relocated_chart=fake_relocated,
        )
        self.assertEqual(len(result['angle_hits']), 1)
        hit = result['angle_hits'][0]
        self.assertEqual(hit['id'], 'saturn_conjunction_MC')
        self.assertEqual(hit['aspect_id'], 'conjunction')
        natal_cross = hit['natal_aspects']
        self.assertEqual(
            [(item['natal_key'], item['aspect_id']) for item in natal_cross],
            [
                ('mercury', 'opposition'),
                ('sun', 'conjunction'),
                ('moon', 'square'),
            ],
        )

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
        self.assertIn(city['verdict']['status'], ('caution', 'harmonic', 'neutral'))
        self.assertIn(city['verdict']['pill_label'], ('Atenção', 'Favorável', 'Neutro'))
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

        # S1-1: Gancho na página principal de Astrocartografia (botão único + resumo claro por cidade)
        main_resp = client.get(f'/mapas/{self.chart_id}/astrocartografia')
        self.assertEqual(main_resp.status_code, 200)
        main_html = main_resp.get_data(as_text=True)
        self.assertIn('Trânsitos nos Relocados', main_html)
        self.assertIn('Analisar trânsitos das cidades', main_html)
        self.assertIn(f'/mapas/{self.chart_id}/astrocartografia/transitos', main_html)
        self.assertNotIn('Avaliar trânsitos locais', main_html)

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


class RelocatedTransitsS2PersistenceTests(unittest.TestCase):
    """Testes S2: persistência, interseção de cidades, preservação entre rascunhos e rejeições."""

    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix='relocated_transits_s2_'))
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
            },
            owner_user_id=self.user_id,
        )
        self.chart_id = self.store.save_chart(self.appt_id, _sample_chart())

        from portal.locations import search
        fln = search(CATALOG_PATH, 'Florianópolis', limit=5) if CATALOG_PATH.exists() else []
        lis = search(CATALOG_PATH, 'Lisboa', limit=5) if CATALOG_PATH.exists() else []
        self.city_a = fln[0]['id'] if fln else None
        self.city_b = lis[0]['id'] if lis else None

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _get_csrf(self, client):
        resp = client.get(f'/mapas/{self.chart_id}/astrocartografia')
        self.assertEqual(resp.status_code, 200)
        match = re.search(r'name="csrf" value="([^"]+)"', resp.get_data(as_text=True))
        self.assertIsNotNone(match)
        return match.group(1)

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists(), 'Dados locais indisponíveis')
    def test_s2_save_intersect_restore_and_preserve_across_draft_and_cities(self):
        self.assertIsNotNone(self.city_a)
        self.assertIsNotNone(self.city_b)

        initial_draft_id = self.store.save_astrocartography_draft(
            self.chart_id,
            {
                'method': 'in_mundo',
                'region': 'south_america',
                'regions': ['south_america'],
                'bodies': ['sun', 'moon', 'mercury', 'venus', 'mars', 'jupiter', 'saturn', 'uranus', 'neptune', 'pluto'],
                'radius_km': 150,
                'country': '',
                'relocated_location_ids': [self.city_a],
                'curated_cities': [{'location_id': self.city_a, 'goal': 'lar', 'horizon': 'moradia', 'note': 'Nota natal A'}],
                'notes': 'Nota geral preservada',
            },
        )
        share_before = self.store.upsert_astrocartography_share(self.chart_id, initial_draft_id)

        client = self.app.test_client()
        csrf = self._get_csrf(client)

        # S2-7: Salvar com cidade extra (removida em outra aba) deve descartá-la pela interseção
        payload = {
            'global_date': '2026-06-15',
            'include_fast': False,
            'cities': {
                self.city_a: {
                    'use_custom_date': True,
                    'custom_date': '2026-12-15',
                    'include_in_client': True,
                    'excluded_transit_ids': ['saturn_square_IC'],
                    'timing_note': 'Aguarde 2027 para fechar contrato.',
                },
                'stale_removed_city': {
                    'use_custom_date': False,
                    'custom_date': '2026-06-15',
                    'include_in_client': True,
                    'excluded_transit_ids': [],
                    'timing_note': 'Não pode vazar.',
                },
            },
        }
        save_resp = client.post(
            f'/mapas/{self.chart_id}/astrocartografia/transitos/salvar',
            data={'csrf': csrf, 'payload': json.dumps(payload)},
            headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'},
        )
        self.assertEqual(save_resp.status_code, 200)
        save_json = save_resp.get_json()
        self.assertTrue(save_json['ok'])
        self.assertEqual(save_json['active_client_count'], 1)

        saved_draft = self.store.latest_astrocartography_draft(self.chart_id)
        self.assertEqual(saved_draft['id'], save_json['draft_id'])
        self.assertEqual(saved_draft['data']['notes'], 'Nota geral preservada')
        rt_saved = saved_draft['data']['relocated_transits']
        self.assertIn(self.city_a, rt_saved['cities'])
        self.assertNotIn('stale_removed_city', rt_saved['cities'])
        self.assertEqual(rt_saved['cities'][self.city_a]['timing_note'], 'Aguarde 2027 para fechar contrato.')

        share_after = self.store.get_astrocartography_share_for_chart(self.chart_id)
        self.assertEqual(share_after['token'], share_before['token'])
        self.assertEqual(share_after['draft_id'], save_json['draft_id'])

        # S2-8: Reabrir subpágina restaura exatamente o salvo
        reopen = client.get(f'/mapas/{self.chart_id}/astrocartografia/transitos')
        self.assertEqual(reopen.status_code, 200)
        reopen_html = reopen.get_data(as_text=True)
        self.assertIn('2026-06-15', reopen_html)
        self.assertIn('2026-12-15', reopen_html)
        self.assertIn('Aguarde 2027 para fechar contrato.', reopen_html)
        self.assertIn('saturn_square_IC', reopen_html)

        # S2-9: Salvar rascunho principal preserva relocated_transits
        draft_resp = client.post(
            f'/mapas/{self.chart_id}/astrocartografia/rascunho',
            data={
                'csrf': csrf,
                'method': 'in_mundo',
                'regions_submitted': '1',
                'regions': ['south_america'],
                'bodies': ['sun', 'moon', 'venus', 'jupiter', 'saturn'],
                'radius_km': '150',
                'country': '',
                'relocated_location_ids': [self.city_a],
                'notes': 'Nota geral atualizada',
                f'curated_goal_{self.city_a}': 'lar',
                f'curated_horizon_{self.city_a}': 'moradia',
                f'curated_note_{self.city_a}': 'Nota natal A editada',
            },
        )
        self.assertEqual(draft_resp.status_code, 302)
        after_main_save = self.store.latest_astrocartography_draft(self.chart_id)
        self.assertIn('relocated_transits', after_main_save['data'])
        self.assertEqual(
            after_main_save['data']['relocated_transits']['cities'][self.city_a]['timing_note'],
            'Aguarde 2027 para fechar contrato.',
        )

        # S2-10: Adicionar cidade B e remover cidade A preserva o restante e descarta a removida
        add_resp = client.post(
            f'/mapas/{self.chart_id}/astrocartografia/cidades',
            data={
                'csrf': csrf,
                'action': 'add',
                'location_id': self.city_b,
            },
        )
        self.assertEqual(add_resp.status_code, 302)
        after_add = self.store.latest_astrocartography_draft(self.chart_id)
        rt_after_add = after_add['data']['relocated_transits']
        self.assertIn(self.city_a, rt_after_add['cities'])
        self.assertIn(self.city_b, rt_after_add['cities'])
        self.assertEqual(
            rt_after_add['cities'][self.city_a]['timing_note'],
            'Aguarde 2027 para fechar contrato.',
        )

        rem_resp = client.post(
            f'/mapas/{self.chart_id}/astrocartografia/cidades',
            data={
                'csrf': csrf,
                'action': 'remove',
                'location_id': self.city_a,
            },
        )
        self.assertEqual(rem_resp.status_code, 302)
        after_rem = self.store.latest_astrocartography_draft(self.chart_id)
        rt_after_rem = after_rem['data']['relocated_transits']
        self.assertNotIn(self.city_a, rt_after_rem['cities'])
        self.assertIn(self.city_b, rt_after_rem['cities'])

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists(), 'Dados locais indisponíveis')
    def test_s2_rejects_bad_csrf_invalid_payload_uncertainty_and_other_owner(self):
        client = self.app.test_client()
        csrf = self._get_csrf(client)
        before = self.store.latest_astrocartography_draft(self.chart_id)

        # Sem CSRF -> 403
        no_csrf = client.post(
            f'/mapas/{self.chart_id}/astrocartografia/transitos/salvar',
            data={'payload': json.dumps({'global_date': '2026-06-15', 'include_fast': True, 'cities': {}})},
        )
        self.assertEqual(no_csrf.status_code, 403)

        # Data inválida -> 400
        bad_date = client.post(
            f'/mapas/{self.chart_id}/astrocartografia/transitos/salvar',
            data={'csrf': csrf, 'payload': json.dumps({'global_date': '1800-01-01', 'include_fast': True, 'cities': {}})},
            headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'},
        )
        self.assertEqual(bad_date.status_code, 400)

        # JSON malformado -> 400
        bad_json = client.post(
            f'/mapas/{self.chart_id}/astrocartografia/transitos/salvar',
            data={'csrf': csrf, 'payload': '{broken'},
            headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'},
        )
        self.assertEqual(bad_json.status_code, 400)
        self.assertEqual(self.store.latest_astrocartography_draft(self.chart_id), before)

        # Horário incerto -> 400
        uncertain_chart_id = self.store.save_chart(self.appt_id, _sample_chart(uncertainty='unknown'))
        unc_resp = client.post(
            f'/mapas/{uncertain_chart_id}/astrocartografia/transitos/salvar',
            data={'csrf': csrf, 'payload': json.dumps({'global_date': '2026-06-15', 'include_fast': True, 'cities': {}})},
            headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'},
        )
        self.assertEqual(unc_resp.status_code, 400)

        # Outro dono -> 404
        auth_cfg = AuthConfig(
            admin_emails=('admin@example.com',),
            google_client_id='test-id',
            google_client_secret='test-secret',
        )
        auth_app = create_app(data_dir=self.tmpdir, auth_config=auth_cfg)
        auth_app.config['TESTING'] = True
        owner_id = self.store.create_user('dono2@example.com', 'Dono 2', 'astrologer')
        other_id = self.store.create_user('outro2@example.com', 'Outro 2', 'astrologer')
        private_appt = self.store.create_appointment(
            {'name': 'Privado', 'birth_label': '19/08/1990', 'location_label': 'Curitiba'},
            owner_user_id=owner_id,
        )
        private_chart = self.store.save_chart(private_appt, _sample_chart())
        other_client = auth_app.test_client()
        with other_client.session_transaction() as sess:
            sess['user_id'] = other_id
            sess['csrf'] = 'tok-other'
        forbidden_resp = other_client.post(
            f'/mapas/{private_chart}/astrocartografia/transitos/salvar',
            data={'csrf': 'tok-other', 'payload': json.dumps({'global_date': '2026-06-15', 'include_fast': True, 'cities': {}})},
            headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'},
        )
        self.assertEqual(forbidden_resp.status_code, 404)

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists() and MAPS_DIR.exists(), 'Dados locais indisponíveis')
    def test_s2_fresh_session_subpage_bootstrap_csrf_and_pdf_preview_draft(self):
        self.store.save_astrocartography_draft(
            self.chart_id,
            {
                'method': 'in_mundo',
                'region': 'south_america',
                'regions': [],
                'bodies': ['sun', 'moon', 'venus', 'jupiter', 'saturn'],
                'radius_km': 150,
                'country': '',
                'relocated_location_ids': [self.city_a],
                'curated_cities': [{'location_id': self.city_a, 'goal': 'lar', 'horizon': 'moradia', 'note': 'Lar A'}],
                'notes': '',
            },
        )
        # Sessão completamente nova abre direto a subpágina de trânsitos
        fresh_client = self.app.test_client()
        sub_resp = fresh_client.get(f'/mapas/{self.chart_id}/astrocartografia/transitos')
        self.assertEqual(sub_resp.status_code, 200)
        html = sub_resp.get_data(as_text=True)
        self.assertIn('id="studio-pdf-preview-link"', html)

        match = re.search(
            r'<script id="relocated-transits-bootstrap" type="application/json">\s*(.*?)\s*</script>',
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        boot = json.loads(match.group(1))
        self.assertTrue(boot['csrf'])

        save_resp = fresh_client.post(
            f'/mapas/{self.chart_id}/astrocartografia/transitos/salvar',
            data={
                'csrf': boot['csrf'],
                'payload': json.dumps({
                    'global_date': '2026-06-15',
                    'include_fast': True,
                    'cities': {
                        self.city_a: {
                            'use_custom_date': False,
                            'custom_date': '2026-06-15',
                            'include_in_client': True,
                            'excluded_transit_ids': [],
                            'timing_note': 'Nota via sessão nova.',
                        },
                    },
                }),
            },
            headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'},
        )
        self.assertEqual(save_resp.status_code, 200)
        new_draft_id = save_resp.get_json()['draft_id']

        prev_resp = fresh_client.get(f'/astrocartografia/{new_draft_id}/previa')
        self.assertEqual(prev_resp.status_code, 200)
        prev_html = prev_resp.get_data(as_text=True)
        self.assertIn('Trânsitos sobre os Mapas Relocados', prev_html)
        self.assertIn('Nota via sessão nova.', prev_html)


class RelocatedTransitsS3ClientTests(unittest.TestCase):
    """Testes S3: visão do cliente, filtragem, subpágina de timing e simulação somente leitura."""

    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix='relocated_transits_s3_'))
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
            },
            owner_user_id=self.user_id,
        )
        self.chart_id = self.store.save_chart(self.appt_id, _sample_chart())

        from portal.locations import search
        fln = search(CATALOG_PATH, 'Florianópolis', limit=5) if CATALOG_PATH.exists() else []
        lis = search(CATALOG_PATH, 'Lisboa', limit=5) if CATALOG_PATH.exists() else []
        self.city_a = fln[0]['id'] if fln else None
        self.city_b = lis[0]['id'] if lis else None

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists(), 'Dados locais indisponíveis')
    def test_s3_hidden_when_no_city_enabled_and_404_on_subpage(self):
        draft_id = self.store.save_astrocartography_draft(
            self.chart_id,
            {
                'method': 'in_mundo',
                'region': 'south_america',
                'regions': ['south_america'],
                'bodies': ['sun', 'moon', 'venus', 'jupiter', 'saturn'],
                'radius_km': 150,
                'country': '',
                'relocated_location_ids': [self.city_a, self.city_b],
                'curated_cities': [
                    {'location_id': self.city_a, 'goal': 'lar', 'horizon': 'moradia', 'note': 'Lar A'},
                    {'location_id': self.city_b, 'goal': 'carreira', 'horizon': 'temporada', 'note': 'Carreira B'},
                ],
                'notes': '',
            },
        )
        share = self.store.upsert_astrocartography_share(self.chart_id, draft_id)
        client = self.app.test_client()

        main_resp = client.get(f'/cliente/astrocartografia/{share["token"]}')
        self.assertEqual(main_resp.status_code, 200)
        main_html = main_resp.get_data(as_text=True)
        self.assertNotIn('Momento do céu', main_html)
        self.assertNotIn('Ver momento do céu', main_html)

        sub_resp = client.get(f'/cliente/astrocartografia/{share["token"]}/transitos')
        self.assertEqual(sub_resp.status_code, 404)

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists(), 'Dados locais indisponíveis')
    def test_s3_enabled_city_hook_subpage_filtering_and_readonly_simulation(self):
        # Descobre um hit real de city_a em 2026-06-15 para testar exclusão
        from portal.locations import get_location
        loc_a = get_location(CATALOG_PATH, self.city_a)
        probe_eval = evaluate_city_relocated_transits(
            _sample_chart(),
            loc_a,
            '2026-06-15',
            EPHE_DIR,
            include_fast=True,
            curated_city={'goal': 'lar', 'horizon': 'moradia'},
        )
        excluded_hit = probe_eval['angle_hits'][0] if probe_eval['angle_hits'] else None

        draft_id = self.store.save_astrocartography_draft(
            self.chart_id,
            {
                'method': 'in_mundo',
                'region': 'south_america',
                'regions': ['south_america'],
                'bodies': ['sun', 'moon', 'venus', 'jupiter', 'saturn'],
                'radius_km': 150,
                'country': '',
                'relocated_location_ids': [self.city_a, self.city_b],
                'curated_cities': [
                    {'location_id': self.city_a, 'goal': 'lar', 'horizon': 'moradia', 'note': 'Lar A'},
                    {'location_id': self.city_b, 'goal': 'carreira', 'horizon': 'temporada', 'note': 'Carreira B'},
                ],
                'notes': '',
                'relocated_transits': {
                    'global_date': '2026-06-15',
                    'include_fast': True,
                    'cities': {
                        self.city_a: {
                            'use_custom_date': False,
                            'custom_date': '2026-06-15',
                            'include_in_client': True,
                            'excluded_transit_ids': [excluded_hit['id']] if excluded_hit else [],
                            'timing_note': 'Orientação curada exclusiva de Florianópolis.',
                        },
                        self.city_b: {
                            'use_custom_date': False,
                            'custom_date': '2026-06-15',
                            'include_in_client': False,
                            'excluded_transit_ids': [],
                            'timing_note': 'Nota oculta de Lisboa.',
                        },
                    },
                },
            },
        )
        share = self.store.upsert_astrocartography_share(self.chart_id, draft_id)
        token = share['token']
        client = self.app.test_client()

        # S3-12: Página principal do cliente exibe botão e faixa apenas para city_a
        main_resp = client.get(f'/cliente/astrocartografia/{token}')
        self.assertEqual(main_resp.status_code, 200)
        main_html = main_resp.get_data(as_text=True)
        self.assertIn('Momento do céu', main_html)
        self.assertIn(f'/cliente/astrocartografia/{token}/transitos#{self.city_a}', main_html)
        self.assertNotIn(f'/cliente/astrocartografia/{token}/transitos#{self.city_b}', main_html)

        # S3-14: Subpágina do cliente exibe apenas city_a, nota curada e controles de simulação
        sub_resp = client.get(f'/cliente/astrocartografia/{token}/transitos')
        self.assertEqual(sub_resp.status_code, 200)
        sub_html = sub_resp.get_data(as_text=True)
        self.assertIn('Orientação curada exclusiva de Florianópolis.', sub_html)
        self.assertNotIn('Nota oculta de Lisboa.', sub_html)
        self.assertIn('Simular outra época neste destino', sub_html)
        self.assertIn('Voltar à data da consulta', sub_html)
        if excluded_hit:
            # Verifica que o hit excluído não entrou na lista renderizada
            self.assertNotIn(excluded_hit['client_summary'], sub_html)

        # S3-15: Simulação somente leitura não altera astrocartography_drafts
        before_draft = self.store.latest_astrocartography_draft(self.chart_id)
        sim_resp = client.get(
            f'/api/cliente/astrocartografia/{token}/transitos?location_id={self.city_a}&date=2027-06-15'
        )
        self.assertEqual(sim_resp.status_code, 200)
        sim_json = sim_resp.get_json()
        self.assertEqual(sim_json['iso_date'], '2027-06-15')
        after_draft = self.store.latest_astrocartography_draft(self.chart_id)
        self.assertEqual(after_draft['id'], before_draft['id'])
        self.assertEqual(after_draft['data'], before_draft['data'])

        # S3-16: Erros esperados (token inválido -> 404, cidade não habilitada -> 404, data inválida -> 400)
        self.assertEqual(
            client.get(f'/api/cliente/astrocartografia/token-invalido/transitos?location_id={self.city_a}&date=2027-06-15').status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/api/cliente/astrocartografia/{token}/transitos?location_id={self.city_b}&date=2027-06-15').status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/api/cliente/astrocartografia/{token}/transitos?location_id={self.city_a}&date=invalid').status_code,
            400,
        )

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists(), 'Dados locais indisponíveis')
    def test_s3_saved_places_expose_timing_card_and_transits_simulation(self):
        draft_id = self.store.save_astrocartography_draft(
            self.chart_id,
            {
                'method': 'in_mundo',
                'region': 'south_america',
                'regions': ['south_america'],
                'bodies': ['sun', 'moon', 'mercury', 'venus', 'mars', 'jupiter', 'saturn', 'uranus', 'neptune', 'pluto'],
                'radius_km': 150,
                'country': '',
                'relocated_location_ids': [self.city_a],
                'curated_cities': [
                    {'location_id': self.city_a, 'goal': 'lar', 'horizon': 'moradia', 'note': 'Lar A'},
                ],
                'notes': '',
            },
        )
        share = self.store.upsert_astrocartography_share(self.chart_id, draft_id)
        token = share['token']
        client = self.app.test_client()

        # Cliente salva um local livre (Lisboa) via API
        save_resp = client.post(
            f'/api/cliente/astrocartografia/{token}/locais-salvos',
            json={
                'location_id': self.city_b,
                'goal_id': 'carreira',
                'horizon': 'moradia',
            },
        )
        self.assertEqual(save_resp.status_code, 201)
        saved_place = save_resp.get_json()['place']
        timing_id = saved_place['timing_id']
        self.assertTrue(timing_id.startswith('saved_'))
        self.assertIsNotNone(saved_place.get('timing'))
        self.assertIn('verdict', saved_place['timing'])

        # Página principal do cliente exibe card de Momento do Céu e botão para o local salvo
        main_resp = client.get(f'/cliente/astrocartografia/{token}')
        self.assertEqual(main_resp.status_code, 200)
        main_html = main_resp.get_data(as_text=True)
        self.assertIn(f'/cliente/astrocartografia/{token}/transitos#{timing_id}', main_html)
        self.assertIn(f'timing-info-{timing_id}', main_html)

        # Subpágina de trânsitos carrega o local salvo
        sub_resp = client.get(f'/cliente/astrocartografia/{token}/transitos')
        self.assertEqual(sub_resp.status_code, 200)
        sub_html = sub_resp.get_data(as_text=True)
        self.assertIn(f'data-crt-city-id="{timing_id}"', sub_html)
        self.assertIn('Local salvo', sub_html)

        # API de simulação aceita o local salvo e calcula outra data
        sim_resp = client.get(
            f'/api/cliente/astrocartografia/{token}/transitos?location_id={timing_id}&date=2027-06-15'
        )
        self.assertEqual(sim_resp.status_code, 200)
        sim_json = sim_resp.get_json()
        self.assertEqual(sim_json['location_id'], timing_id)
        self.assertEqual(sim_json['iso_date'], '2027-06-15')
        self.assertTrue(sim_json['is_saved_place'])

        # ID inexistente de local salvo -> 404
        self.assertEqual(
            client.get(
                f'/api/cliente/astrocartografia/{token}/transitos?location_id=saved_99999&date=2027-06-15'
            ).status_code,
            404,
        )


class RelocatedTransitsS4PdfTests(unittest.TestCase):
    """Testes S4: bloco opcional de Trânsitos sobre os Mapas Relocados no PDF."""

    @unittest.skipUnless(EPHE_DIR.exists() and CATALOG_PATH.exists() and MAPS_DIR.exists(), 'Dados locais indisponíveis')
    def test_s4_pdf_includes_section_only_when_city_enabled_and_filters_excluded(self):
        from portal.astrocartography_pdf import render_astrocartography_pdf
        from portal.locations import get_location, search

        fln = search(CATALOG_PATH, 'Florianópolis', limit=5)
        lis = search(CATALOG_PATH, 'Lisboa', limit=5)
        city_a = fln[0]['id']
        city_b = lis[0]['id']
        chart = _sample_chart()
        appointment = {
            'name': 'Camila Duarte',
            'birth_label': '19/08/1990, 06h15',
            'location_label': 'Curitiba, PR, Brasil',
        }

        base_draft = {
            'method': 'in_mundo',
            'region': 'south_america',
            'regions': [],
            'bodies': ['sun', 'moon', 'venus', 'jupiter', 'saturn'],
            'radius_km': 150,
            'country': '',
            'relocated_location_ids': [city_a, city_b],
            'curated_cities': [
                {'location_id': city_a, 'goal': 'lar', 'horizon': 'moradia', 'note': 'Lar A'},
                {'location_id': city_b, 'goal': 'carreira', 'horizon': 'temporada', 'note': 'Carreira B'},
            ],
            'notes': '',
        }

        # S4-18: Sem relocated_transits -> HTML sem bloco extra
        html_none, doc_none = render_astrocartography_pdf(
            chart,
            appointment,
            base_draft,
            MAPS_DIR,
            CATALOG_PATH,
            EPHE_DIR,
        )
        self.assertNotIn('Trânsitos sobre os Mapas Relocados', html_none)

        # S4-18: Com relocated_transits mas todas include_in_client=False -> sem bloco extra
        draft_all_hidden = {
            **base_draft,
            'relocated_transits': {
                'global_date': '2026-06-15',
                'include_fast': True,
                'cities': {
                    city_a: {'include_in_client': False, 'timing_note': 'Oculto A'},
                    city_b: {'include_in_client': False, 'timing_note': 'Oculto B'},
                },
            },
        }
        html_hidden, doc_hidden = render_astrocartography_pdf(
            chart,
            appointment,
            draft_all_hidden,
            MAPS_DIR,
            CATALOG_PATH,
            EPHE_DIR,
        )
        self.assertNotIn('Trânsitos sobre os Mapas Relocados', html_hidden)
        self.assertEqual(len(doc_hidden.pages), len(doc_none.pages))

        # S4-17: Com city_a habilitada e um trânsito excluído
        loc_a = get_location(CATALOG_PATH, city_a)
        probe = evaluate_city_relocated_transits(
            chart,
            loc_a,
            '2026-06-15',
            EPHE_DIR,
            include_fast=True,
            curated_city={'goal': 'lar', 'horizon': 'moradia'},
        )
        excluded_hit = probe['angle_hits'][0] if probe['angle_hits'] else None

        draft_enabled = {
            **base_draft,
            'relocated_transits': {
                'global_date': '2026-06-15',
                'include_fast': True,
                'cities': {
                    city_a: {
                        'use_custom_date': False,
                        'custom_date': '2026-06-15',
                        'include_in_client': True,
                        'excluded_transit_ids': [excluded_hit['id']] if excluded_hit else [],
                        'timing_note': 'Nota PDF exclusiva de Florianópolis.',
                    },
                    city_b: {
                        'use_custom_date': False,
                        'custom_date': '2026-06-15',
                        'include_in_client': False,
                        'excluded_transit_ids': [],
                        'timing_note': 'Nota PDF oculta de Lisboa.',
                    },
                },
            },
        }
        html_on, doc_on = render_astrocartography_pdf(
            chart,
            appointment,
            draft_enabled,
            MAPS_DIR,
            CATALOG_PATH,
            EPHE_DIR,
        )
        self.assertIn('Trânsitos sobre os Mapas Relocados', html_on)
        self.assertIn('class="biwheel-svg"', html_on)
        self.assertIn('Nota PDF exclusiva de Florianópolis.', html_on)
        self.assertNotIn('Nota PDF oculta de Lisboa.', html_on)
        self.assertGreater(len(doc_on.pages), len(doc_none.pages))
        if excluded_hit:
            self.assertNotIn(excluded_hit['client_summary'], html_on)


if __name__ == '__main__':
    unittest.main()
