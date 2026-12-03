import os
import re
import tempfile
import unittest
from pathlib import Path

from portal.app import create_app


class AppTests(unittest.TestCase):
    def test_local_exact_birth_review_and_pdf(self):
        project = Path(__file__).resolve().parent.parent
        if not (project / 'data/catalog.sqlite').exists() or not os.environ.get('SWISS_EPHEMERIS_PATH'):
            self.skipTest('catálogo e efemérides locais não configurados')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'catalog.sqlite').symlink_to(project / 'data/catalog.sqlite')
            (root / 'ephe').symlink_to(project / os.environ['SWISS_EPHEMERIS_PATH'])
            app = create_app(root)
            app.testing = True
            client = app.test_client()
            initial = client.get('/')
            token = re.search(rb'name="csrf" value="([^"]+)"', initial.data).group(1).decode()
            results = client.get('/localidades?q=maceio').get_json()
            place = next(item for item in results if item['region'] == 'AL' and item['source'] == 'IBGE')
            calculated = client.post('/calcular', data={'csrf': token, 'name': 'Pessoa Teste', 'birth_date': '1990-07-15',
                                     'birth_time': '10:30', 'location_id': place['id'], 'question': 'Minha pergunta'})
            self.assertEqual(calculated.status_code, 302)
            editing = client.get(calculated.location)
            self.assertIn('Pessoa Teste'.encode(), editing.data)
            review = client.post(calculated.location + '/revisar', data={'csrf': token, 'version': '0', 'points': ['sun', 'moon'],
                                  'comment_sun': 'Meu Sol', 'question': 'Minha pergunta', 'answer': 'Minha leitura', 'tikun': 'Minha correção'})
            self.assertEqual(review.status_code, 200)
            revision_id = re.search(rb'/revisoes/(\d+)/previa', review.data).group(1).decode()
            preview = client.get(f'/revisoes/{revision_id}/previa')
            self.assertIn('Minha leitura'.encode(), preview.data)
            exported = client.post(f'/revisoes/{revision_id}/exportar', data={'csrf': token})
            self.assertEqual(exported.status_code, 302)
            self.assertTrue(client.get(exported.location).data.startswith(b'%PDF-'))
            self.assertEqual(client.post('/calcular', data={}).status_code, 403)

            unknown = client.post('/calcular', data={'csrf': token, 'name': 'Pessoa Teste', 'birth_date': '1990-07-15',
                                  'time_certainty': 'unknown', 'location_id': place['id'], 'question': 'Minha pergunta'})
            self.assertEqual(unknown.status_code, 302)
            unknown_edit = client.get(unknown.location)
            self.assertEqual(unknown_edit.status_code, 200)
            self.assertIn('Pontuação parcial'.encode(), unknown_edit.data)
            unknown_review = client.post(unknown.location + '/revisar', data={'csrf': token, 'version': '0', 'points': ['sun'],
                                        'question': 'Pergunta', 'answer': 'Resposta', 'tikun': 'Texto'})
            self.assertEqual(unknown_review.status_code, 200)

    def test_manual_location_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            client = create_app(temp).test_client()
            initial = client.get('/')
            token = re.search(rb'name="csrf" value="([^"]+)"', initial.data).group(1).decode()
            response = client.post('/calcular', data={'csrf': token, 'name': 'Pessoa', 'birth_date': '2000-01-01',
                                   'birth_time': '12:00', 'manual': 'yes', 'manual_name': 'Maceió'})
            self.assertEqual(response.status_code, 400)
            self.assertIn('Confirme as coordenadas'.encode(), response.data)

    def test_production_host_and_cloudflare_access_guard(self):
        env_backup = {
            key: os.environ.get(key)
            for key in (
                'PORTAL_ALLOWED_HOSTS',
                'PORTAL_TRUST_PROXY',
                'PORTAL_REQUIRE_CF_ACCESS_HEADER',
                'PORTAL_SECRET_KEY',
            )
        }
        try:
            os.environ['PORTAL_ALLOWED_HOSTS'] = 'app.rotainterna.com.br'
            os.environ['PORTAL_TRUST_PROXY'] = '1'
            os.environ['PORTAL_REQUIRE_CF_ACCESS_HEADER'] = '1'
            os.environ['PORTAL_SECRET_KEY'] = 'test-secret-key'

            with tempfile.TemporaryDirectory() as temp:
                client = create_app(temp).test_client()

                health = client.get('/health', headers={'Host': 'localhost'})
                self.assertEqual(health.status_code, 200)
                self.assertEqual(health.get_json(), {'status': 'ok'})

                wrong_host = client.get('/', headers={'Host': 'evil.example.com'})
                self.assertEqual(wrong_host.status_code, 403)

                missing_cf = client.get('/', headers={'Host': 'app.rotainterna.com.br'})
                self.assertEqual(missing_cf.status_code, 403)

                allowed_admin = client.get(
                    '/',
                    headers={
                        'Host': 'app.rotainterna.com.br',
                        'Cf-Access-Authenticated-User-Email': 'dono@rotainterna.com.br',
                    },
                )
                self.assertEqual(allowed_admin.status_code, 200)
        finally:
            for key, value in env_backup.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
