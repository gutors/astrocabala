"""Testes do serviço de e-mail (Listmonk), pedidos de serviço e entregas no portal."""

from pathlib import Path
import tempfile
import unittest

from portal.app import create_app
from portal.email_service import (
    EmailConfig,
    EmailSendResult,
    ListmonkProvider,
    NullEmailProvider,
    format_brl_cents,
)
from portal.storage import Storage


class _FakeResponse:
    def __init__(self, status_code=200, json_data=None, text='OK'):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text

    def json(self):
        return self._json


class _FakeSession:
    def __init__(self, post_responses=None, get_responses=None, put_responses=None):
        self.post_responses = list(post_responses or [_FakeResponse(200, {'data': {'id': 10}})])
        self.get_responses = list(get_responses or [])
        self.put_responses = list(put_responses or [])
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append(('POST', url, kwargs))
        return self.post_responses.pop(0)

    def get(self, url, **kwargs):
        self.calls.append(('GET', url, kwargs))
        return self.get_responses.pop(0)

    def put(self, url, **kwargs):
        self.calls.append(('PUT', url, kwargs))
        return self.put_responses.pop(0)


class _SpyEmailProvider:
    name = 'listmonk'
    is_configured = True

    def __init__(self):
        self.sent = []
        self.synced = []

    def send_transactional(self, **kwargs):
        self.sent.append(kwargs)
        return EmailSendResult(ok=True, provider=self.name, message_id='msg-1')

    def sync_admin_client(self, **kwargs):
        self.synced.append(kwargs)
        return EmailSendResult(ok=True, provider=self.name, message_id='sub-1')


class TestEmailServiceAndStorage(unittest.TestCase):
    def test_format_brl_cents(self):
        self.assertEqual(format_brl_cents(44900), 'R$ 449,00')
        self.assertEqual(format_brl_cents(125050), 'R$ 1.250,50')

    def test_null_provider_reports_not_configured(self):
        provider = NullEmailProvider()
        self.assertFalse(provider.is_configured)
        result = provider.send_transactional(
            to_email='cliente@example.com',
            subject='Teste',
            html_body='<p>Oi</p>',
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.provider, 'none')

    def test_listmonk_transactional_uses_external_mode_and_reply_to(self):
        config = EmailConfig(
            provider='listmonk',
            listmonk_base_url='https://newsletter.astrocabala.com.br',
            listmonk_api_user='portal-api',
            listmonk_api_token='secret-token',
            listmonk_tx_template_id=2,
            listmonk_clients_list_id=3,
            sender_address='entrega@mail.astrocabala.com.br',
        )
        fake_session = _FakeSession([_FakeResponse(200, {'data': True})])
        provider = ListmonkProvider(config, session=fake_session)

        result = provider.send_transactional(
            to_email='Cliente@Example.com',
            to_name='Maria',
            subject='Seu estudo está pronto',
            html_body='<p>Olá Maria</p>',
            alt_body='Olá Maria',
            sender_name='Estúdio Estelar',
            reply_to='astrologa@estudioestelar.com',
        )

        self.assertTrue(result.ok)
        self.assertEqual(len(fake_session.calls), 1)
        method, url, kwargs = fake_session.calls[0]
        self.assertEqual(method, 'POST')
        self.assertEqual(url, 'https://newsletter.astrocabala.com.br/api/tx')
        payload = kwargs['json']
        self.assertEqual(payload['subscriber_email'], 'cliente@example.com')
        self.assertEqual(payload['subscriber_mode'], 'external')
        self.assertEqual(payload['template_id'], 2)
        self.assertEqual(payload['from_email'], 'Estúdio Estelar <entrega@mail.astrocabala.com.br>')
        self.assertEqual(payload['headers'], [{'Reply-To': 'astrologa@estudioestelar.com'}])
        self.assertEqual(payload['data']['html_body'], '<p>Olá Maria</p>')

    def test_listmonk_sync_blocks_non_admin_for_whitelabel_isolation(self):
        config = EmailConfig(
            provider='listmonk',
            listmonk_base_url='https://newsletter.astrocabala.com.br',
            listmonk_api_user='portal-api',
            listmonk_api_token='secret-token',
            listmonk_tx_template_id=2,
            listmonk_clients_list_id=3,
        )
        fake_session = _FakeSession()
        provider = ListmonkProvider(config, session=fake_session)

        result = provider.sync_admin_client(
            email='cliente@example.com',
            name='Maria',
            owner_role='astrologer',
            produtos_comprados=['mapa_natal'],
        )
        self.assertFalse(result.ok)
        self.assertEqual(len(fake_session.calls), 0)

    def test_listmonk_sync_merges_products_on_conflict(self):
        config = EmailConfig(
            provider='listmonk',
            listmonk_base_url='https://newsletter.astrocabala.com.br',
            listmonk_api_user='portal-api',
            listmonk_api_token='secret-token',
            listmonk_tx_template_id=2,
            listmonk_clients_list_id=3,
        )
        fake_session = _FakeSession(
            post_responses=[_FakeResponse(409, {'message': 'E-mail already exists'})],
            get_responses=[
                _FakeResponse(
                    200,
                    {
                        'data': {
                            'results': [
                                {
                                    'id': 77,
                                    'name': 'Maria',
                                    'status': 'enabled',
                                    'lists': [{'id': 1}],
                                    'attribs': {'produtos_comprados': ['mapa_natal']},
                                }
                            ]
                        }
                    },
                )
            ],
            put_responses=[_FakeResponse(200, {'data': {'id': 77}})],
        )
        provider = ListmonkProvider(config, session=fake_session)

        result = provider.sync_admin_client(
            email='maria@example.com',
            name='Maria',
            owner_role='admin',
            produtos_comprados=['astrocartografia'],
            ultima_compra='2026-12-28',
        )

        self.assertTrue(result.ok)
        self.assertEqual(result.message_id, '77')
        put_method, put_url, put_kwargs = fake_session.calls[-1]
        self.assertEqual(put_method, 'PUT')
        self.assertTrue(put_url.endswith('/api/subscribers/77'))
        self.assertEqual(
            put_kwargs['json']['attribs']['produtos_comprados'],
            ['astrocartografia', 'mapa_natal'],
        )
        self.assertEqual(sorted(put_kwargs['json']['lists']), [1, 3])

    def test_storage_orders_and_email_deliveries(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Storage(Path(tmp) / 'test.sqlite')
            app_id = store.create_appointment({'name': 'Ana', 'birth_label': '01/01/1990'})
            updated = store.update_appointment_contact(
                app_id,
                client_email='Ana@Example.com',
                client_whatsapp='11999990000',
                marketing_opt_in=True,
            )
            self.assertEqual(updated['client_email'], 'ana@example.com')
            self.assertTrue(updated['marketing_opt_in'])

            order = store.create_service_order(
                app_id,
                service_type='astrocartografia',
                amount_cents=44900,
                status='pending',
                notes='Pix aguardando',
            )
            self.assertIsNone(order['paid_at'])
            paid = store.update_service_order_status(order['id'], app_id, 'paid')
            self.assertIsNotNone(paid['paid_at'])
            delivered = store.update_service_order_status(order['id'], app_id, 'delivered')
            self.assertIsNotNone(delivered['delivered_at'])

            delivery = store.record_email_delivery(
                appointment_id=app_id,
                recipient_email='ana@example.com',
                template_key='delivery_links',
                subject='Seu estudo está pronto',
                provider='listmonk',
                status='sent',
            )
            self.assertEqual(delivery['status'], 'sent')
            self.assertEqual(len(store.list_email_deliveries(app_id)), 1)

    def test_flask_contact_order_and_send_links_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            spy = _SpyEmailProvider()
            app = create_app(data_dir=tmp, email_provider=spy)
            store = Storage(Path(tmp) / 'atendimentos.sqlite')
            owner = store.get_user_by_email('local@localhost')
            app_id = store.create_appointment(
                {
                    'name': 'Clara',
                    'gender': 'female',
                    'birth_label': '15/05/1992, 10h30',
                    'location_label': 'São Paulo, SP, Brasil',
                    'question': '',
                },
                owner_user_id=owner['id'],
            )
            chart_id = store.save_chart(
                app_id,
                {
                    'points': {
                        'sun': {'longitude': 54.0, 'sign': 'taurus', 'retrograde': False},
                        'moon': {'longitude': 220.0, 'sign': 'scorpio', 'retrograde': False},
                        'ascendant': {'longitude': 120.0, 'sign': 'leo', 'retrograde': False},
                    },
                    'birth': {'local': '1992-05-15T10:30:00', 'timezone': 'America/Sao_Paulo'},
                    'warnings': [],
                },
            )
            draft_id = store.save_astrocartography_draft(chart_id, {'cities': []})
            share = store.upsert_astrocartography_share(chart_id, draft_id)

            client = app.test_client()
            with client.session_transaction() as sess:
                sess['csrf'] = 'tok-123'

            resp = client.post(
                f'/mapas/{chart_id}/contato',
                data={
                    'csrf': 'tok-123',
                    'client_email': 'clara@example.com',
                    'client_whatsapp': '11988887777',
                    'marketing_opt_in': 'yes',
                },
            )
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(len(spy.synced), 1)
            self.assertEqual(spy.synced[0]['email'], 'clara@example.com')

            resp_order = client.post(
                f'/mapas/{chart_id}/servicos',
                data={
                    'csrf': 'tok-123',
                    'service_type': 'astrocartografia',
                    'amount_brl': '449,00',
                    'status': 'paid',
                    'payment_method': 'pix',
                    'notes': 'Pix confirmado',
                    'send_confirmation_email': 'yes',
                },
            )
            self.assertEqual(resp_order.status_code, 302)
            self.assertEqual(len(spy.sent), 1)
            self.assertIn('Astrocartografia Autoral', spy.sent[0]['html_body'])

            resp_send = client.post(
                f'/mapas/{chart_id}/enviar-links',
                data={
                    'csrf': 'tok-123',
                    'personal_note': 'Aproveite sua leitura!',
                },
            )
            self.assertEqual(resp_send.status_code, 302)
            self.assertEqual(len(spy.sent), 2)
            self.assertIn(share['token'], spy.sent[1]['html_body'])
            self.assertIn('Aproveite sua leitura!', spy.sent[1]['html_body'])
            self.assertEqual(len(store.list_email_deliveries(app_id)), 2)


if __name__ == '__main__':
    unittest.main()
