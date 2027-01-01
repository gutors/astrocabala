"""Testes da Central de Entrega do Cliente (S1–S3)."""

from contextlib import nullcontext
import copy
from datetime import datetime
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from portal.app import create_app
from portal.service import calculate_exact
from portal.auth import AuthConfig, SESSION_USER_KEY
from portal.delivery_hub import (
    build_hub_public_items,
    build_whatsapp_message,
    build_whatsapp_url,
    extract_first_name,
    is_share_allowed_by_hub,
    normalize_whatsapp_digits,
    validate_delivery_request,
)
from portal.email_service import EmailSendResult
from portal.storage import Storage


_EPHE_PATH = Path(__file__).resolve().parent.parent / 'data' / 'ephe'
_HAS_EPHE = (_EPHE_PATH / 'sepl_18.se1').exists()
_REAL_CHART_CACHE = None

# Fixture fiel de mapa calculado para ambientes de CI sem arquivos binários Swiss Ephemeris.
_STATIC_SAMPLE_CHART = {
    'schema_version': 1,
    'utc': '1991-05-14T11:40:00+00:00',
    'coordinates': {'latitude': -23.5505, 'longitude': -46.6333},
    'points': {
        'sun': {'longitude': 53.1872, 'sign': 'taurus', 'retrograde': False, 'speed': 0.9653},
        'moon': {'longitude': 57.2880, 'sign': 'taurus', 'retrograde': False, 'speed': 14.9084},
        'mercury': {'longitude': 27.2561, 'sign': 'aries', 'retrograde': False, 'speed': 1.0560},
        'venus': {'longitude': 96.0400, 'sign': 'cancer', 'retrograde': False, 'speed': 1.1055},
        'mars': {'longitude': 113.0185, 'sign': 'cancer', 'retrograde': False, 'speed': 0.5760},
        'jupiter': {'longitude': 126.5157, 'sign': 'leo', 'retrograde': False, 'speed': 0.1241},
        'saturn': {'longitude': 306.8362, 'sign': 'aquarius', 'retrograde': False, 'speed': 0.0044},
        'uranus': {'longitude': 283.5379, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.0207},
        'neptune': {'longitude': 286.5926, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.0131},
        'pluto': {'longitude': 228.8688, 'sign': 'scorpio', 'retrograde': True, 'speed': -0.0279},
        'north_node': {'longitude': 290.4684, 'sign': 'capricorn', 'retrograde': True, 'speed': -0.1278},
        'south_node': {'longitude': 110.4684, 'sign': 'cancer', 'retrograde': True, 'speed': -0.1278},
        'ascendant': {'longitude': 80.2395, 'sign': 'gemini', 'retrograde': None, 'speed': 321.5841},
        'midheaven': {'longitude': 0.0932, 'sign': 'aries', 'retrograde': None, 'speed': 393.4584},
    },
    'houses': [
        80.2395, 111.6808, 145.9276, 180.0932, 210.4792, 236.5142,
        260.2395, 291.6808, 325.9276, 0.0932, 30.4792, 56.5142,
    ],
    'aspects': [
        {'first': 'sun', 'second': 'moon', 'type': 'conjunction', 'orb': 4.1008},
        {'first': 'sun', 'second': 'mars', 'type': 'sextile', 'orb': 0.1687},
        {'first': 'jupiter', 'second': 'saturn', 'type': 'opposition', 'orb': 0.3205},
    ],
    'warnings': [],
    'conventions': {
        'zodiac': 'tropical',
        'houses': 'Placidus',
        'node': 'true',
        'positions': 'geocentric',
        'aspects_version': 1,
    },
    'engine': {
        'name': 'Swiss Ephemeris',
        'version': '2.10.03',
        'binding': 'pysweph',
        'binding_version': '2.10.3.6',
        'source': 'Swiss Ephemeris',
        'files': [],
    },
    'birth': {
        'local': '1991-05-14T08:40:00',
        'timezone': 'America/Sao_Paulo',
        'timezone_rules': {'provider': 'IANA tzdata', 'version': '2025.2'},
        'historical_review_required': False,
        'historical_review': None,
        'location': {
            'name': 'São Paulo',
            'region': 'SP',
            'country': 'BR',
            'latitude': -23.5505,
            'longitude': -46.6333,
            'timezone': 'America/Sao_Paulo',
            'source': 'manual',
            'source_version': '1',
        },
    },
}


def _sample_chart(*, uncertainty=False):
    global _REAL_CHART_CACHE
    if _REAL_CHART_CACHE is None:
        if _HAS_EPHE:
            location = _STATIC_SAMPLE_CHART['birth']['location']
            _REAL_CHART_CACHE = calculate_exact(
                datetime(1991, 5, 14, 8, 40),
                location,
                _EPHE_PATH,
            )
        else:
            _REAL_CHART_CACHE = copy.deepcopy(_STATIC_SAMPLE_CHART)
    chart = copy.deepcopy(_REAL_CHART_CACHE)
    if uncertainty:
        chart['uncertainty'] = 'unknown'
    return chart


class TestDeliveryHubRules(unittest.TestCase):
    def test_extract_first_name(self):
        self.assertEqual(extract_first_name('  Maria   Clara Silva '), 'Maria')
        self.assertEqual(extract_first_name(''), 'Cliente')
        self.assertEqual(extract_first_name(None), 'Cliente')

    def test_is_share_allowed_by_hub(self):
        self.assertTrue(is_share_allowed_by_hub(None, 'astro_map'))
        self.assertTrue(is_share_allowed_by_hub(None, 'transits'))
        hub = {
            'include_astro_map': True,
            'include_transits': False,
        }
        self.assertTrue(is_share_allowed_by_hub(hub, 'astro_map'))
        self.assertFalse(is_share_allowed_by_hub(hub, 'transits'))
        self.assertFalse(is_share_allowed_by_hub(hub, 'unknown'))

    def test_build_hub_public_items_respects_flags_and_uncertainty(self):
        hub = {
            'include_natal_pdf': True,
            'include_astro_map': True,
            'include_astro_pdf': True,
            'include_transits': True,
        }
        cards = build_hub_public_items(
            hub,
            token='tok-1',
            chart=_sample_chart(uncertainty=False),
            natal_export={'id': 1},
            astro_share={'token': 'astro-tok'},
            astro_export={'id': 2},
            transit_share={'token': 'trans-tok'},
        )
        self.assertEqual([c['key'] for c in cards], ['natal', 'astrocartography', 'transits'])
        self.assertEqual(len(cards[1]['actions']), 2)

        # Com horário incerto, Astrocartografia (mapa e PDF) não aparece.
        uncertain_cards = build_hub_public_items(
            hub,
            token='tok-1',
            chart=_sample_chart(uncertainty=True),
            natal_export={'id': 1},
            astro_share={'token': 'astro-tok'},
            astro_export={'id': 2},
            transit_share={'token': 'trans-tok'},
        )
        self.assertEqual([c['key'] for c in uncertain_cards], ['natal', 'transits'])


class TestDeliveryHubPublicS1(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        repo_data = Path(__file__).resolve().parent.parent / 'data'
        for name in ('ephe', 'maps', 'catalog.sqlite'):
            src = repo_data / name
            if src.exists():
                os.symlink(src, self.data_dir / name)
        self.auth_config = AuthConfig(
            admin_emails=('admin@example.com',),
            google_client_id='test-google-client-id',
            google_client_secret='test-google-secret',
        )
        self.app = create_app(
            data_dir=self.data_dir,
            auth_config=self.auth_config,
        )
        self.client = self.app.test_client()
        self.store = Storage(self.data_dir / 'atendimentos.sqlite')

    def tearDown(self):
        self.tmp.cleanup()

    def _seed_appointment_bundle(self, *, owner_id, uncertainty=False):
        appt_id = self.store.create_appointment(
            {
                'name': 'Maria Clara Silva',
                'birth_date': '1991-05-14',
                'birth_time': '08:40',
                'birth_label': '14/05/1991 · 08:40 · São Paulo, SP',
                'location_label': 'São Paulo, SP',
                'city': 'São Paulo, SP',
                'client_email': 'maria@example.com',
                'client_whatsapp': '(11) 98765-4321',
            },
            owner_user_id=owner_id,
        )
        chart_id = self.store.save_chart(appt_id, _sample_chart(uncertainty=uncertainty))
        rev_id, _ = self.store.save_revision(chart_id, {'comments': {}}, 0)
        natal_pdf_v1 = self.store.save_export(rev_id, '1', b'%PDF-1.4 natal-v1')
        natal_pdf_v2 = self.store.save_export(rev_id, '1', b'%PDF-1.4 natal-v2')

        astro_draft_id = self.store.save_astrocartography_draft(
            chart_id,
            {'method': 'in_mundo', 'region': 'south_america', 'cities': []},
        )
        astro_share = self.store.upsert_astrocartography_share(chart_id, astro_draft_id)
        astro_pdf_v1 = self.store.save_astrocartography_export(
            astro_draft_id,
            '2',
            b'%PDF-1.4 astro-v1',
        )
        astro_pdf_v2 = self.store.save_astrocartography_export(
            astro_draft_id,
            '2',
            b'%PDF-1.4 astro-v2',
        )

        transit_draft_id = self.store.save_transit_draft(
            chart_id,
            {'general_message': 'Ciclo importante', 'pinned_ids': []},
        )
        transit_share = self.store.upsert_transit_share(chart_id, transit_draft_id)

        return {
            'appointment_id': appt_id,
            'chart_id': chart_id,
            'revision_id': rev_id,
            'natal_pdf_v1': natal_pdf_v1,
            'natal_pdf_v2': natal_pdf_v2,
            'astro_draft_id': astro_draft_id,
            'astro_share': astro_share,
            'astro_pdf_v1': astro_pdf_v1,
            'astro_pdf_v2': astro_pdf_v2,
            'transit_draft_id': transit_draft_id,
            'transit_share': transit_share,
        }

    def test_ac1_ac3_public_hub_renders_only_enabled_items_and_serves_latest_pdfs(self):
        admin = self.store.get_user_by_email('admin@example.com')
        bundle = self._seed_appointment_bundle(owner_id=admin['id'])

        hub = self.store.upsert_client_delivery_hub(
            bundle['appointment_id'],
            include_natal_pdf=True,
            include_astro_map=True,
            include_astro_pdf=True,
            include_transits=False,
            personal_note='Comece pelo PDF do Mapa Natal.',
        )

        # Sem login: acessa a Central normalmente (200).
        resp = self.client.get(f"/cliente/entrega/{hub['token']}")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('Olá, Maria', html)
        self.assertIn('Comece pelo PDF do Mapa Natal.', html)
        self.assertIn('data-hub-card="natal"', html)
        self.assertIn('data-hub-card="astrocartography"', html)
        self.assertNotIn('data-hub-card="transits"', html)

        # Token inexistente retorna 404.
        missing = self.client.get('/cliente/entrega/token-inexistente-xyz')
        self.assertEqual(missing.status_code, 404)

        # Downloads públicos sem login devolvem o PDF mais recente (v2).
        natal_resp = self.client.get(f"/cliente/entrega/{hub['token']}/pdf/natal")
        self.assertEqual(natal_resp.status_code, 200)
        self.assertEqual(natal_resp.mimetype, 'application/pdf')
        self.assertEqual(natal_resp.data, b'%PDF-1.4 natal-v2')

        astro_resp = self.client.get(
            f"/cliente/entrega/{hub['token']}/pdf/astrocartografia"
        )
        self.assertEqual(astro_resp.status_code, 200)
        self.assertEqual(astro_resp.mimetype, 'application/pdf')
        self.assertEqual(astro_resp.data, b'%PDF-1.4 astro-v2')

    def test_ac2_white_label_hub_never_exposes_hardcoded_astrocabala(self):
        partner_id = self.store.create_user(
            'parceira@estrelas.com',
            'Ana Estrela',
            'astrologer',
            white_label_enabled=True,
        )
        logo_dir = self.data_dir / 'branding' / str(partner_id)
        logo_dir.mkdir(parents=True, exist_ok=True)
        (logo_dir / 'logo.png').write_bytes(b'\x89PNG\r\n\x1a\n')
        self.store.upsert_user_branding(
            partner_id,
            {
                'brand_name': 'Céu de Ana',
                'astrologer_name': 'Ana Estrela',
                'astrologer_role': 'Astróloga Autoral',
                'contact_email': 'contato@ceudeana.com.br',
                'whatsapp': '11999990000',
                'instagram': 'ceudeana',
                'website': 'https://ceudeana.com.br',
                'theme_id': 'noite',
                'logo_token': 'customlogotoken12345',
                'logo_filename': 'logo.png',
            },
        )
        bundle = self._seed_appointment_bundle(owner_id=partner_id)
        hub = self.store.upsert_client_delivery_hub(
            bundle['appointment_id'],
            include_natal_pdf=True,
        )

        resp = self.client.get(f"/cliente/entrega/{hub['token']}")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('Céu de Ana', html)
        self.assertIn('Ana Estrela', html)
        self.assertIn('contato@ceudeana.com.br', html)
        self.assertNotIn('AstroCabala', html)
        self.assertNotIn('astrocabala', html.lower())

    def test_ac4_unchecked_flags_block_pdfs_and_direct_interactive_shares(self):
        admin = self.store.get_user_by_email('admin@example.com')
        bundle = self._seed_appointment_bundle(owner_id=admin['id'])
        astro_token = bundle['astro_share']['token']
        transit_token = bundle['transit_share']['token']

        # Sem hub criado ainda: shares diretos continuam funcionando (retrocompatibilidade).
        self.assertEqual(
            self.client.get(f'/cliente/transitos/{transit_token}').status_code,
            200,
        )

        # Cria hub com todos os flags desmarcados.
        hub = self.store.upsert_client_delivery_hub(
            bundle['appointment_id'],
            include_natal_pdf=False,
            include_astro_map=False,
            include_astro_pdf=False,
            include_transits=False,
        )

        self.assertEqual(
            self.client.get(f"/cliente/entrega/{hub['token']}/pdf/natal").status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                f"/cliente/entrega/{hub['token']}/pdf/astrocartografia"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f'/cliente/astrocartografia/{astro_token}').status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f'/cliente/transitos/{transit_token}').status_code,
            404,
        )

        # Reabilita apenas trânsitos -> trânsitos volta a 200, demais continuam 404.
        self.store.upsert_client_delivery_hub(
            bundle['appointment_id'],
            include_natal_pdf=False,
            include_astro_map=False,
            include_astro_pdf=False,
            include_transits=True,
        )
        self.assertEqual(
            self.client.get(f'/cliente/transitos/{transit_token}').status_code,
            200,
        )
        self.assertEqual(
            self.client.get(f'/cliente/astrocartografia/{astro_token}').status_code,
            404,
        )

    def test_ac5_token_is_preserved_across_updates_and_timezone_recalculation(self):
        admin = self.store.get_user_by_email('admin@example.com')
        bundle = self._seed_appointment_bundle(owner_id=admin['id'])

        hub_initial = self.store.upsert_client_delivery_hub(
            bundle['appointment_id'],
            include_natal_pdf=True,
            include_astro_map=True,
            include_astro_pdf=False,
            include_transits=True,
            personal_note='Versão 1',
        )
        hub_updated = self.store.upsert_client_delivery_hub(
            bundle['appointment_id'],
            include_natal_pdf=True,
            include_astro_map=True,
            include_astro_pdf=True,
            include_transits=True,
            personal_note='Versão 2',
        )
        self.assertEqual(hub_initial['token'], hub_updated['token'])

        # Simula conferir-fuso (cria novo chart_id para o mesmo appointment_id).
        new_chart_id = self.store.save_recalculated_chart(
            bundle['chart_id'],
            _sample_chart(uncertainty=False),
        )
        self.assertNotEqual(new_chart_id, bundle['chart_id'])
        new_rev = self.store.latest_revision(new_chart_id)
        self.store.save_export(new_rev['id'], '1', b'%PDF-1.4 natal-after-tz')

        # Mesmo token segue válido e serve o PDF mais recente pós-recálculo.
        hub_after = self.store.get_client_delivery_hub_for_appointment(
            bundle['appointment_id']
        )
        self.assertEqual(hub_after['token'], hub_initial['token'])

        pdf_resp = self.client.get(f"/cliente/entrega/{hub_initial['token']}/pdf/natal")
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp.data, b'%PDF-1.4 natal-after-tz')

        # Página pública ainda mostra a Central com o mesmo token.
        page_resp = self.client.get(f"/cliente/entrega/{hub_initial['token']}")
        self.assertEqual(page_resp.status_code, 200)
        self.assertIn('Versão 2', page_resp.get_data(as_text=True))


class _FakeEmailProvider:
    name = 'listmonk'
    is_configured = True

    def __init__(self, *, should_fail=False):
        self.should_fail = should_fail
        self.sent = []
        self.synced = []

    def send_transactional(self, **kwargs):
        self.sent.append(kwargs)
        if self.should_fail:
            return EmailSendResult(
                ok=False,
                provider=self.name,
                error='Listmonk HTTP 500: erro simulado',
            )
        return EmailSendResult(ok=True, provider=self.name, message_id='msg-hub-1')

    def sync_admin_client(self, **kwargs):
        self.synced.append(kwargs)
        return EmailSendResult(ok=True, provider=self.name, message_id='sub-1')


class TestDeliveryHubApiS2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        repo_data = Path(__file__).resolve().parent.parent / 'data'
        for name in ('ephe', 'maps', 'catalog.sqlite'):
            src = repo_data / name
            if src.exists():
                os.symlink(src, self.data_dir / name)
        self.auth_config = AuthConfig(
            admin_emails=('admin@example.com',),
            google_client_id='test-google-client-id',
            google_client_secret='test-google-secret',
        )
        self.email_provider = _FakeEmailProvider()
        self.app = create_app(
            data_dir=self.data_dir,
            auth_config=self.auth_config,
            email_provider=self.email_provider,
        )
        self.client = self.app.test_client()
        self.store = Storage(self.data_dir / 'atendimentos.sqlite')

    def tearDown(self):
        self.tmp.cleanup()

    def _login(self, user_id, csrf='test-csrf-token'):
        with self.client.session_transaction() as sess:
            sess[SESSION_USER_KEY] = user_id
            sess['csrf'] = csrf
        return csrf

    def _seed_chart(self, *, owner_id, uncertainty=False, with_exports=True):
        appt_id = self.store.create_appointment(
            {
                'name': 'Maria Clara Silva',
                'birth_date': '1991-05-14',
                'birth_time': '08:40',
                'birth_label': '14/05/1991 · 08:40 · São Paulo, SP',
                'location_label': 'São Paulo, SP',
                'city': 'São Paulo, SP',
                'gender': 'female',
                'question': 'Qual meu próximo ciclo?',
            },
            owner_user_id=owner_id,
        )
        chart_id = self.store.save_chart(appt_id, _sample_chart(uncertainty=uncertainty))
        if with_exports:
            rev_id, _ = self.store.save_revision(chart_id, {'comments': []}, 0)
            self.store.save_export(rev_id, '1', b'%PDF-1.4 natal-ready')
            astro_draft_id = self.store.save_astrocartography_draft(
                chart_id,
                {'method': 'in_mundo', 'region': 'south_america', 'cities': []},
            )
            self.store.upsert_astrocartography_share(chart_id, astro_draft_id)
            self.store.save_astrocartography_export(
                astro_draft_id,
                '2',
                b'%PDF-1.4 astro-ready',
            )
            transit_draft_id = self.store.save_transit_draft(
                chart_id,
                {'general_message': '', 'pinned_ids': []},
            )
            self.store.upsert_transit_share(chart_id, transit_draft_id)
        return appt_id, chart_id

    def test_ac9_whatsapp_normalization_and_url_builder(self):
        self.assertEqual(normalize_whatsapp_digits('(11) 98765-4321'), '5511987654321')
        self.assertEqual(normalize_whatsapp_digits('+55 11 98765-4321'), '5511987654321')
        self.assertEqual(normalize_whatsapp_digits('+32 470 12 34 56'), '32470123456')
        self.assertEqual(normalize_whatsapp_digits('+1 415 555 0199'), '14155550199')
        self.assertEqual(normalize_whatsapp_digits('+45 12 34 56 78'), '4512345678')
        self.assertEqual(normalize_whatsapp_digits('+351 912 345 678'), '351912345678')
        with self.assertRaises(ValueError):
            normalize_whatsapp_digits('abc')
        with self.assertRaises(ValueError):
            normalize_whatsapp_digits('119876')

        msg = build_whatsapp_message(
            client_name='Maria Clara',
            hub_url='https://app.example.com/cliente/entrega/tok',
            brand_name='Céu de Ana',
            astrologer_name='Ana Estrela',
            items=['PDF · Mapa Natal Cabalístico'],
            personal_note='Boa leitura!',
        )
        self.assertIn('Olá, Maria!', msg)
        self.assertIn('Céu de Ana', msg)
        self.assertNotIn('AstroCabala', msg)
        url = build_whatsapp_url('5511987654321', msg)
        self.assertTrue(url.startswith('https://wa.me/5511987654321?text='))

    def test_ac7_ac13_send_email_whatsapp_and_partial_failure(self):
        partner_id = self.store.create_user(
            'parceira@estrelas.com',
            'Ana Estrela',
            'astrologer',
            white_label_enabled=True,
        )
        self.store.upsert_user_branding(
            partner_id,
            {
                'brand_name': 'Céu de Ana',
                'astrologer_name': 'Ana Estrela',
                'astrologer_role': 'Astróloga',
                'contact_email': 'contato@ceudeana.com.br',
                'whatsapp': '',
                'instagram': '',
                'website': '',
                'theme_id': 'noite',
                'logo_token': '',
                'logo_filename': '',
            },
        )
        appt_id, chart_id = self._seed_chart(owner_id=partner_id)
        csrf = self._login(partner_id)

        # 1) Canal email: sucesso (200), white-label, sem sync_admin_client.
        resp = self.client.post(
            f'/api/mapas/{chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'email',
                'client_email': 'maria@example.com',
                'client_whatsapp': '(11) 98765-4321',
                'include_natal_pdf': '1',
                'include_astro_map': '1',
                'include_astro_pdf': '0',
                'include_transits': '1',
                'personal_note': 'Nota especial',
            },
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.get_json()
        self.assertTrue(payload['ok'])
        self.assertTrue(payload['email_sent'])
        self.assertEqual(payload['whatsapp_url'], '')
        self.assertIn('/cliente/entrega/', payload['hub_url'])
        self.assertEqual(len(self.email_provider.sent), 1)
        self.assertEqual(len(self.email_provider.synced), 0)
        sent_mail = self.email_provider.sent[0]
        self.assertEqual(sent_mail['sender_name'], 'Céu de Ana')
        self.assertEqual(sent_mail['reply_to'], 'contato@ceudeana.com.br')
        self.assertNotIn('AstroCabala', sent_mail['html_body'])
        self.assertIn(payload['hub_url'], sent_mail['html_body'])

        # Contato persistido no atendimento (AC 13).
        saved_appt = self.store.get_appointment(appt_id)
        self.assertEqual(saved_appt['client_email'], 'maria@example.com')
        self.assertEqual(saved_appt['client_whatsapp'], '(11) 98765-4321')

        # 2) Canal whatsapp: gera wa.me sem chamar e-mail.
        wa_resp = self.client.post(
            f'/api/mapas/{chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'whatsapp',
                'client_email': 'maria@example.com',
                'client_whatsapp': '(11) 98765-4321',
                'include_natal_pdf': '1',
                'include_transits': '1',
            },
        )
        self.assertEqual(wa_resp.status_code, 200)
        wa_payload = wa_resp.get_json()
        self.assertTrue(wa_payload['whatsapp_url'].startswith('https://wa.me/5511987654321?text='))
        self.assertEqual(len(self.email_provider.sent), 1)

        # 3) Falha do provedor em channel='email' -> 502 + status='failed'.
        self.email_provider.should_fail = True
        fail_email = self.client.post(
            f'/api/mapas/{chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'email',
                'client_email': 'maria@example.com',
                'include_natal_pdf': '1',
            },
        )
        self.assertEqual(fail_email.status_code, 502)
        self.assertEqual(fail_email.get_json()['delivery']['status'], 'failed')

        # 4) Falha do provedor em channel='both' -> 200 + email_sent=False + whatsapp_url + status='partial'.
        partial = self.client.post(
            f'/api/mapas/{chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'both',
                'client_email': 'maria@example.com',
                'client_whatsapp': '+1 415 555 0199',
                'include_natal_pdf': '1',
            },
        )
        self.assertEqual(partial.status_code, 200)
        partial_data = partial.get_json()
        self.assertFalse(partial_data['email_sent'])
        self.assertTrue(bool(partial_data['email_error']))
        self.assertTrue(partial_data['whatsapp_url'].startswith('https://wa.me/14155550199?text='))
        self.assertEqual(partial_data['delivery']['status'], 'partial')
        self.assertEqual(partial_data['delivery']['channel'], 'both')

        # GET /api/mapas/<chart_id>/entrega retorna histórico com labels.
        state_resp = self.client.get(f'/api/mapas/{chart_id}/entrega')
        self.assertEqual(state_resp.status_code, 200)
        state = state_resp.get_json()
        self.assertEqual(len(state['deliveries']), 4)
        self.assertEqual(state['deliveries'][0]['channel_label'], 'E-mail + WhatsApp')
        self.assertEqual(state['deliveries'][0]['status_label'], 'Parcial')

    def test_ac8_ownership_and_csrf_protection(self):
        owner_id = self.store.create_user('dono@example.com', 'Dono', 'astrologer')
        intruder_id = self.store.create_user('intruso@example.com', 'Intruso', 'astrologer')
        _, chart_id = self._seed_chart(owner_id=owner_id)

        # Outro astrólogo não acessa GET nem POST (404).
        csrf_intruder = self._login(intruder_id)
        self.assertEqual(
            self.client.get(f'/api/mapas/{chart_id}/entrega').status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f'/api/mapas/{chart_id}/entrega/enviar',
                data={
                    'csrf': csrf_intruder,
                    'channel': 'whatsapp',
                    'client_whatsapp': '(11) 98765-4321',
                    'include_natal_pdf': '1',
                },
            ).status_code,
            404,
        )

        # Dono sem CSRF válido recebe 403.
        self._login(owner_id, csrf='valid-csrf')
        no_csrf = self.client.post(
            f'/api/mapas/{chart_id}/entrega/enviar',
            data={
                'csrf': 'wrong-csrf',
                'channel': 'whatsapp',
                'client_whatsapp': '(11) 98765-4321',
                'include_natal_pdf': '1',
            },
        )
        self.assertEqual(no_csrf.status_code, 403)

    def test_ac10_validation_errors_and_uncertainty_block(self):
        admin = self.store.get_user_by_email('admin@example.com')
        _, uncertain_chart_id = self._seed_chart(
            owner_id=admin['id'],
            uncertainty=True,
            with_exports=True,
        )
        csrf = self._login(admin['id'])

        # Nenhum item selecionado -> 400.
        r1 = self.client.post(
            f'/api/mapas/{uncertain_chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'email',
                'client_email': 'maria@example.com',
            },
        )
        self.assertEqual(r1.status_code, 400)

        # E-mail inválido em channel='email' -> 400.
        r2 = self.client.post(
            f'/api/mapas/{uncertain_chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'email',
                'client_email': 'invalido',
                'include_natal_pdf': '1',
            },
        )
        self.assertEqual(r2.status_code, 400)

        # WhatsApp inválido ('abc') em channel='whatsapp' -> 400.
        r3 = self.client.post(
            f'/api/mapas/{uncertain_chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'whatsapp',
                'client_whatsapp': 'abc',
                'include_natal_pdf': '1',
            },
        )
        self.assertEqual(r3.status_code, 400)

        # Astrocartografia em mapa com horário incerto -> 400.
        r4 = self.client.post(
            f'/api/mapas/{uncertain_chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'whatsapp',
                'client_whatsapp': '(11) 98765-4321',
                'include_astro_map': '1',
            },
        )
        self.assertEqual(r4.status_code, 400)
        self.assertEqual(len(self.email_provider.sent), 0)

    def test_ac12_auto_generates_missing_natal_pdf_and_shares_on_demand(self):
        admin = self.store.get_user_by_email('admin@example.com')
        appt_id, chart_id = self._seed_chart(owner_id=admin['id'], with_exports=False)
        csrf = self._login(admin['id'])

        # Confirma que ainda não existe revisão, PDF ou share.
        self.assertIsNone(self.store.latest_revision(chart_id))
        self.assertEqual(self.store.list_exports(appt_id), [])
        self.assertIsNone(self.store.get_latest_astrocartography_share_for_appointment(appt_id))
        self.assertIsNone(self.store.get_latest_transit_share_for_appointment(appt_id))

        resp = self.client.post(
            f'/api/mapas/{chart_id}/entrega/enviar',
            data={
                'csrf': csrf,
                'channel': 'whatsapp',
                'client_whatsapp': '(11) 98765-4321',
                'include_natal_pdf': '1',
                'include_astro_map': '1',
                'include_transits': '1',
            },
        )
        self.assertEqual(resp.status_code, 200)
        hub_url = resp.get_json()['hub_url']
        token = hub_url.rsplit('/', 1)[-1]

        # Recursos foram gerados automaticamente e funcionam sem login!
        self.assertIsNotNone(self.store.latest_revision(chart_id))
        self.assertTrue(len(self.store.list_exports(appt_id)) >= 1)
        self.assertIsNotNone(self.store.get_latest_astrocartography_share_for_appointment(appt_id))
        self.assertIsNotNone(self.store.get_latest_transit_share_for_appointment(appt_id))

        pdf_resp = self.client.get(f'/cliente/entrega/{token}/pdf/natal')
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp.mimetype, 'application/pdf')
        self.assertTrue(pdf_resp.data.startswith(b'%PDF-'))

    def test_ac11_option1_triggers_and_modal_render_on_natal_astro_and_transits(self):
        admin = self.store.get_user_by_email('admin@example.com')
        _, chart_id = self._seed_chart(owner_id=admin['id'], with_exports=True)
        self._login(admin['id'])

        paths = [
            f'/mapas/{chart_id}',
            f'/mapas/{chart_id}/transitos',
        ]
        if _HAS_EPHE:
            paths.append(f'/mapas/{chart_id}/astrocartografia')

        for path in paths:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, msg=f'Falhou em {path}')
            html = resp.get_data(as_text=True)
            self.assertIn('header-delivery-btn', html, msg=f'Botão desktop ausente em {path}')
            self.assertIn('mobile-drawer-delivery-btn', html, msg=f'Botão mobile drawer ausente em {path}')
            self.assertIn('delivery-modal-backdrop', html, msg=f'Modal ausente em {path}')

        astro_tpl = (
            Path(__file__).resolve().parent.parent
            / 'portal'
            / 'templates'
            / 'astrocartography.html'
        ).read_text(encoding='utf-8')
        self.assertIn("{% extends 'base.html' %}", astro_tpl)

    def test_ac14_optional_contact_fields_on_index_and_birth_edit_drawer(self):
        admin = self.store.get_user_by_email('admin@example.com')
        csrf = self._login(admin['id'])

        # 1) Página inicial exibe campos opcionais de e-mail e WhatsApp.
        home_resp = self.client.get('/')
        self.assertEqual(home_resp.status_code, 200)
        home_html = home_resp.get_data(as_text=True)
        self.assertIn('name="client_email"', home_html)
        self.assertIn('name="client_whatsapp"', home_html)
        self.assertIn('id="bed-client-email"', home_html)
        self.assertIn('id="bed-client-whatsapp"', home_html)

        # 2) Criar atendimento COM e-mail e WhatsApp persiste em appointments.data.
        calc_ctx = (
            nullcontext()
            if _HAS_EPHE
            else patch(
                'portal.app.calculate_exact',
                return_value=_sample_chart(uncertainty=False),
            )
        )
        with calc_ctx:
            calc_with = self.client.post(
                '/calcular',
                data={
                    'csrf': csrf,
                    'name': 'Ana Paula',
                    'gender': 'female',
                    'birth_date': '1991-05-14',
                    'birth_time': '08:40',
                    'time_certainty': 'exact',
                    'manual': 'yes',
                    'manual_confirmed': 'yes',
                    'manual_name': 'São Paulo',
                    'manual_region': 'SP',
                    'manual_country': 'BR',
                    'manual_latitude': '-23.5505',
                    'manual_longitude': '-46.6333',
                    'manual_timezone': 'America/Sao_Paulo',
                    'client_email': 'Ana.Paula@Example.com',
                    'client_whatsapp': '(11) 99999-1234',
                },
            )
            self.assertEqual(calc_with.status_code, 302)
            chart_id = int(calc_with.headers['Location'].rstrip('/').rsplit('/', 1)[-1])
            saved = self.store.get_chart(chart_id)
            appt = self.store.get_appointment(saved['appointment_id'])
            self.assertEqual(appt['client_email'], 'ana.paula@example.com')
            self.assertEqual(appt['client_whatsapp'], '(11) 99999-1234')

            # 3) GET /api/mapas/<chart_id>/dados retorna os contatos no drawer.
            dados_resp = self.client.get(f'/api/mapas/{chart_id}/dados')
            self.assertEqual(dados_resp.status_code, 200)
            dados = dados_resp.get_json()
            self.assertEqual(dados['client_email'], 'ana.paula@example.com')
            self.assertEqual(dados['client_whatsapp'], '(11) 99999-1234')

            # 4) Editar dados via drawer atualiza e-mail e WhatsApp.
            edit_resp = self.client.post(
                f'/mapas/{chart_id}/editar-dados',
                data={
                    'csrf': csrf,
                    'name': 'Ana Paula',
                    'gender': 'female',
                    'birth_date': '1991-05-14',
                    'birth_time': '08:40',
                    'time_certainty': 'exact',
                    'keep_existing_location': 'yes',
                    'client_email': 'novo@example.com',
                    'client_whatsapp': '(21) 98888-0000',
                },
            )
            self.assertEqual(edit_resp.status_code, 302)
            updated_appt = self.store.get_appointment(saved['appointment_id'])
            self.assertEqual(updated_appt['client_email'], 'novo@example.com')
            self.assertEqual(updated_appt['client_whatsapp'], '(21) 98888-0000')

            # 5) Criar atendimento SEM e-mail nem WhatsApp continua funcionando (opcional).
            calc_without = self.client.post(
                '/calcular',
                data={
                    'csrf': csrf,
                    'name': 'Carlos Eduardo',
                    'gender': 'male',
                    'birth_date': '1991-05-14',
                    'birth_time': '08:40',
                    'time_certainty': 'exact',
                    'manual': 'yes',
                    'manual_confirmed': 'yes',
                    'manual_name': 'São Paulo',
                    'manual_region': 'SP',
                    'manual_country': 'BR',
                    'manual_latitude': '-23.5505',
                    'manual_longitude': '-46.6333',
                    'manual_timezone': 'America/Sao_Paulo',
                },
            )
            self.assertEqual(calc_without.status_code, 302)

    def test_review_fix_pass_whatsapp_popup_and_option1_parity(self):
        # 1) delivery_modal.js não passa 'noopener' no window.open síncrono (evita retorno null)
        #    e zera waWindow.opener = null antes do redirecionamento.
        js_path = Path(__file__).resolve().parent.parent / 'portal' / 'static' / 'delivery_modal.js'
        js_text = js_path.read_text(encoding='utf-8')
        self.assertNotIn("window.open('', '_blank', 'noopener')", js_text)
        self.assertIn("waWindow = window.open('', '_blank')", js_text)
        self.assertIn('waWindow.opener = null', js_text)

        # 2) Mobile drawer exibe o item "Ver Central de Entrega" (paridade Opção 1).
        user_id = self.store.create_user('fixpass@example.com', 'Fix Pass', 'astrologer')
        _, chart_id = self._seed_chart(owner_id=user_id)
        self._login(user_id)
        page_html = self.client.get(f'/mapas/{chart_id}').get_data(as_text=True)
        self.assertIn('data-open-delivery-hub-preview', page_html)
        self.assertIn('Ver Central de Entrega', page_html)

        # 3) CSS mobile (<= 560px) mantém 2 colunas em .delivery-action-stack (Só E-mail + Só WhatsApp lado a lado).
        css_path = Path(__file__).resolve().parent.parent / 'portal' / 'static' / 'delivery_modal.css'
        css_text = css_path.read_text(encoding='utf-8')
        mobile_block = css_text.split('@media (max-width: 560px)', 1)[1]
        self.assertNotIn('.delivery-action-stack', mobile_block)

        # 4) Seletor pesquisável de DDI internacional está ativo nas telas de atendimento e cadastro inicial.
        self.assertIn('phone_ddi.js', page_html)
        self.assertIn('phone_ddi.css', page_html)
        self.assertIn('data-phone-ddi', page_html)
        home_html = self.client.get('/').get_data(as_text=True)
        self.assertIn('data-phone-ddi', home_html)


if __name__ == '__main__':
    unittest.main()
