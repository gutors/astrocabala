"""Testes da Central de Entrega do Cliente (S1–S3)."""

import os
from pathlib import Path
import tempfile
import unittest

from portal.app import create_app
from portal.auth import AuthConfig
from portal.delivery_hub import (
    build_hub_public_items,
    extract_first_name,
    is_share_allowed_by_hub,
)
from portal.storage import Storage


def _sample_chart(*, uncertainty=False):
    chart = {
        'utc': '1991-05-14T11:40:00+00:00',
        'birth': {
            'local': '1991-05-14T08:40:00',
            'location': {
                'name': 'São Paulo',
                'region': 'SP',
                'country': 'BR',
                'latitude': -23.5505,
                'longitude': -46.6333,
                'timezone': 'America/Sao_Paulo',
            },
        },
        'points': {
            'sun': {'longitude': 53.2, 'sign': 'Taurus', 'degree': 23.2, 'house': 11},
            'moon': {'longitude': 72.1, 'sign': 'Gemini', 'degree': 12.1, 'house': 12},
            'ascendant': {'longitude': 95.0, 'sign': 'Cancer', 'degree': 5.0, 'house': 1},
            'midheaven': {'longitude': 5.0, 'sign': 'Aries', 'degree': 5.0, 'house': 10},
        },
        'aspects': [],
        'houses': [95.0 + i * 30.0 for i in range(12)],
        'house_ranges': [],
    }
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
        self.ephe_path = Path(__file__).resolve().parent.parent / 'data' / 'ephe'
        if self.ephe_path.exists():
            os.symlink(self.ephe_path, self.data_dir / 'ephe')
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


if __name__ == '__main__':
    unittest.main()
