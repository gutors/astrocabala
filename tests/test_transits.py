"""Testes do módulo de trânsitos: motor, persistência, rotas do astrólogo, visão do cliente e PDF."""

import re
import shutil
import tempfile
import unittest
from pathlib import Path

from portal.app import create_app
from portal.storage import Storage
from portal.transits import (
    OUTER_PLANETS,
    build_six_month_timeline,
    calculate_transits,
    house_for_longitude,
    merge_curated_transits,
    natal_house_rulerships,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
EPHE_DIR = REPO_ROOT / 'data' / 'ephe'


def _sample_chart():
    return {
        'schema_version': 1,
        'utc': '1991-05-14T11:42:00+00:00',
        'coordinates': {'latitude': -30.0346, 'longitude': -51.2177},
        'birth': {
            'local': '1991-05-14T08:42:00',
            'timezone': 'America/Sao_Paulo',
            'historical_review_required': False,
            'location': {
                'name': 'Porto Alegre',
                'region': 'RS',
                'country': 'Brasil',
                'latitude': -30.0346,
                'longitude': -51.2177,
                'timezone': 'America/Sao_Paulo',
                'source': 'test',
                'source_version': '1',
            },
        },
        'houses': [
            108.4, 138.4, 168.4, 198.4, 228.4, 258.4,
            288.4, 318.4, 348.4, 18.4, 48.4, 78.4,
        ],
        'points': {
            'sun': {'longitude': 53.2, 'sign': 'taurus', 'retrograde': False, 'speed': 0.96},
            'moon': {'longitude': 74.1, 'sign': 'gemini', 'retrograde': False, 'speed': 13.1},
            'mercury': {'longitude': 36.7, 'sign': 'taurus', 'retrograde': False, 'speed': 1.2},
            'venus': {'longitude': 97.3, 'sign': 'cancer', 'retrograde': False, 'speed': 1.1},
            'mars': {'longitude': 116.8, 'sign': 'cancer', 'retrograde': False, 'speed': 0.6},
            'jupiter': {'longitude': 125.5, 'sign': 'leo', 'retrograde': False, 'speed': 0.1},
            'saturn': {'longitude': 306.2, 'sign': 'aquarius', 'retrograde': False, 'speed': 0.04},
            'uranus': {'longitude': 283.9, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.02},
            'neptune': {'longitude': 286.6, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.01},
            'pluto': {'longitude': 228.9, 'sign': 'scorpio', 'retrograde': True, 'speed': -0.02},
            'north_node': {'longitude': 291.0, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.05},
            'south_node': {'longitude': 111.0, 'sign': 'cancer', 'retrograde': True, 'speed': -0.05},
            'ascendant': {'longitude': 108.4, 'sign': 'cancer', 'retrograde': None, 'speed': None},
            'midheaven': {'longitude': 18.4, 'sign': 'aries', 'retrograde': None, 'speed': None},
        },
        'aspects': [],
        'warnings': [],
    }


class TransitsEngineTests(unittest.TestCase):
    def test_house_for_longitude_and_rulerships(self):
        cusps = _sample_chart()['houses']
        self.assertEqual(house_for_longitude(110.0, cusps), 1)
        self.assertEqual(house_for_longitude(350.0, cusps), 9)
        self.assertEqual(house_for_longitude(10.0, cusps), 9)
        self.assertEqual(house_for_longitude(20.0, cusps), 10)
        self.assertIsNone(house_for_longitude(110.0, None))

        rulers = natal_house_rulerships(cusps)
        self.assertIn('moon', rulers)
        self.assertIn(1, rulers['moon'])

    @unittest.skipUnless(EPHE_DIR.exists(), 'Swiss Ephemeris indisponível no ambiente')
    def test_calculate_transits_focuses_on_five_outer_planets_by_default(self):
        chart = _sample_chart()
        result = calculate_transits(chart, target_date='2026-12-09', ephemeris_path=EPHE_DIR)
        self.assertEqual(result['reference_date_iso'], '2026-12-09')
        self.assertEqual([item['planet_key'] for item in result['outer_houses']], list(OUTER_PLANETS))
        self.assertTrue(all(item['is_outer'] for item in result['aspects']))
        for item in result['outer_houses']:
            self.assertIn(item['house_num'], range(1, 13))
            self.assertTrue(item['summary'])

        with_fast = calculate_transits(
            chart,
            target_date='2026-12-09',
            ephemeris_path=EPHE_DIR,
            include_fast=True,
        )
        sky_keys = {p['key'] for p in with_fast['sky_points']}
        self.assertIn('mars', sky_keys)
        self.assertIn('venus', sky_keys)

    @unittest.skipUnless(EPHE_DIR.exists(), 'Swiss Ephemeris indisponível no ambiente')
    def test_timeline_and_curation_merge(self):
        chart = _sample_chart()
        result = calculate_transits(chart, target_date='2026-12-09', ephemeris_path=EPHE_DIR)
        first_id = result['aspects'][0]['id'] if result['aspects'] else None
        draft = {
            'pinned_ids': [first_id] if first_id else [],
            'pdf_ids': [first_id] if first_id else [],
            'notes': {first_id: 'Nota personalizada do teste.'} if first_id else {},
            'general_message': 'Síntese geral do semestre.',
        }
        merge_curated_transits(result, draft)
        self.assertEqual(result['general_message'], 'Síntese geral do semestre.')
        if first_id:
            self.assertTrue(result['aspects'][0]['pinned_client'])
            self.assertTrue(result['aspects'][0]['include_pdf'])
            self.assertEqual(result['aspects'][0]['astrologer_note'], 'Nota personalizada do teste.')

        timeline = build_six_month_timeline(result['aspects'], result['reference_date_iso'])
        self.assertEqual(len(timeline['months']), 6)


class TransitsRoutesTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp(prefix='transits_test_'))
        if EPHE_DIR.exists():
            shutil.copytree(EPHE_DIR, self.tmpdir / 'ephe')
        self.app = create_app(data_dir=self.tmpdir)
        self.app.config['TESTING'] = True
        self.store = Storage(self.tmpdir / 'atendimentos.sqlite')

        # Cria usuário local e atendimento/mapa de teste
        user_id = self.store.ensure_admin('local@localhost')
        appt_id = self.store.create_appointment(
            {
                'name': 'Mariana Alencar',
                'birth_label': '14/05/1991, 08h42',
                'location_label': 'Porto Alegre, RS, Brasil',
                'question': 'Como aproveitar melhor o próximo semestre?',
                'gender': 'female',
            },
            owner_user_id=user_id,
        )
        self.chart_id = self.store.save_chart(appt_id, _sample_chart())

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _get_csrf(self, client):
        resp = client.get(f'/mapas/{self.chart_id}/transitos')
        self.assertEqual(resp.status_code, 200)
        match = re.search(r'name="csrf" value="([^"]+)"', resp.get_data(as_text=True))
        self.assertIsNotNone(match)
        return match.group(1)

    @unittest.skipUnless(EPHE_DIR.exists(), 'Swiss Ephemeris indisponível no ambiente')
    def test_studio_save_share_and_public_client_view(self):
        client = self.app.test_client()

        # 1. Página de edição exibe o botão Trânsitos e a seção opcional
        edit_resp = client.get(f'/mapas/{self.chart_id}')
        self.assertEqual(edit_resp.status_code, 200)
        edit_html = edit_resp.get_data(as_text=True)
        self.assertIn(f'/mapas/{self.chart_id}/transitos', edit_html)
        self.assertIn('Trânsitos do Momento no PDF', edit_html)

        # 2. Estúdio do astrólogo + API JSON
        csrf = self._get_csrf(client)
        api_resp = client.get(f'/api/mapas/{self.chart_id}/transitos?date=2026-12-09')
        self.assertEqual(api_resp.status_code, 200)
        payload = api_resp.get_json()
        self.assertEqual(len(payload['outer_houses']), 5)

        first_id = payload['aspects'][0]['id'] if payload['aspects'] else ''

        # 3. Salvar curadoria
        save_resp = client.post(
            f'/mapas/{self.chart_id}/transitos/salvar',
            data={
                'csrf': csrf,
                'reference_date': '2026-12-09',
                'pinned_ids': [first_id] if first_id else [],
                'pdf_ids': [first_id] if first_id else [],
                f'note_{first_id}': 'Nota especial da consulta.',
                'general_message': 'Foco em maturidade e revisão de acordos.',
            },
            follow_redirects=True,
        )
        self.assertEqual(save_resp.status_code, 200)
        self.assertIn('Curadoria de trânsitos salva com sucesso.', save_resp.get_data(as_text=True))

        # 4. Gerar link do cliente
        share_resp = client.post(
            f'/mapas/{self.chart_id}/transitos/compartilhar',
            data={'csrf': csrf},
            follow_redirects=True,
        )
        self.assertEqual(share_resp.status_code, 200)
        share = self.store.get_transit_share_for_chart(self.chart_id)
        self.assertIsNotNone(share)
        token = share['token']

        # 5. Visão do Cliente funciona em cliente novo (sem sessão) e retorna 404 para token inválido
        public_client = self.app.test_client()
        client_resp = public_client.get(f'/cliente/transitos/{token}')
        self.assertEqual(client_resp.status_code, 200)
        client_html = client_resp.get_data(as_text=True)
        self.assertIn('Trânsitos de Mariana Alencar', client_html)
        self.assertIn('Foco em maturidade e revisão de acordos.', client_html)
        self.assertIn('Mapa do Ciclo', client_html)

        manifest_resp = public_client.get(f'/cliente/transitos/{token}/manifest.webmanifest')
        self.assertEqual(manifest_resp.status_code, 200)
        self.assertEqual(manifest_resp.get_json()['start_url'], f'/cliente/transitos/{token}')

        not_found = public_client.get('/cliente/transitos/token-inexistente')
        self.assertEqual(not_found.status_code, 404)

    @unittest.skipUnless(EPHE_DIR.exists(), 'Swiss Ephemeris indisponível no ambiente')
    def test_review_includes_selected_transits_in_pdf_preview(self):
        client = self.app.test_client()
        csrf = self._get_csrf(client)
        api_resp = client.get(f'/api/mapas/{self.chart_id}/transitos?date=2026-12-09')
        aspects = api_resp.get_json()['aspects']
        if not aspects:
            self.skipTest('Sem aspectos lentos ativos na data de referência')
        first_id = aspects[0]['id']

        rev_resp = client.post(
            f'/mapas/{self.chart_id}/revisar',
            data={
                'csrf': csrf,
                'version': '0',
                'points': ['ascendant', 'sun', 'moon'],
                'comment_ascendant': 'Leitura do ascendente.',
                'comment_sun': 'Leitura do sol.',
                'comment_moon': 'Leitura da lua.',
                'elements': 'Equilíbrio elementar.',
                'tikun': '',
                'question': 'Como aproveitar melhor o semestre?',
                'answer': 'Com foco e constância.',
                'transit_reference_date': '2026-12-09',
                'transit_pdf_ids': [first_id],
                f'transit_note_{first_id}': 'Leitura curada para o relatório PDF.',
                'transit_general_message': 'Síntese de trânsitos no PDF.',
            },
        )
        self.assertEqual(rev_resp.status_code, 200)
        rev = self.store.latest_revision(self.chart_id)
        self.assertIsNotNone(rev)
        preview_resp = client.get(f'/revisoes/{rev["id"]}/previa')
        self.assertEqual(preview_resp.status_code, 200)
        preview_html = preview_resp.get_data(as_text=True)
        self.assertIn('Trânsitos do Momento', preview_html)
        self.assertIn('Leitura curada para o relatório PDF.', preview_html)
        self.assertIn('Síntese de trânsitos no PDF.', preview_html)


if __name__ == '__main__':
    unittest.main()
