import os
import re
import tempfile
import unittest
from pathlib import Path

from portal.app import _pdf_filename, create_app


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
            self.assertIn('♀ Feminino'.encode(), initial.data)
            self.assertIn('♂ Masculino'.encode(), initial.data)
            token = re.search(rb'name="csrf" value="([^"]+)"', initial.data).group(1).decode()
            results = client.get('/localidades?q=maceio').get_json()
            place = next(item for item in results if item['region'] == 'AL' and item['source'] == 'IBGE')
            calculated = client.post('/calcular', data={'csrf': token, 'name': 'Pessoa Teste', 'gender': 'male', 'birth_date': '1990-07-15',
                                     'birth_time': '10:30', 'location_id': place['id'], 'question': 'Minha pergunta'})
            self.assertEqual(calculated.status_code, 302)
            editing = client.get(calculated.location)
            self.assertIn('Pessoa Teste'.encode(), editing.data)
            self.assertNotIn('Nodo Norte · oposição · Nodo Sul'.encode(), editing.data)
            self.assertEqual(editing.status_code, 200)
            self.assertIn('Etapa 1 · Aspectos'.encode(), editing.data)
            self.assertIn('Etapa 2 · Texto dos aspectos selecionados'.encode(), editing.data)
            review = client.post(calculated.location + '/revisar', data={'csrf': token, 'version': '0', 'points': ['ascendant', 'sun', 'moon'],
                                  'comment_sun': 'Meu Sol', 'question': 'Minha pergunta', 'answer': 'Minha leitura', 'tikun': 'Minha correção'})
            self.assertEqual(review.status_code, 200)
            self.assertIn('id="pdf-zoom-in"'.encode(), review.data)
            revision_id = re.search(rb'/revisoes/(\d+)/previa', review.data).group(1).decode()
            preview = client.get(f'/revisoes/{revision_id}/previa')
            self.assertIn('Minha leitura'.encode(), preview.data)
            preview_pdf = client.get(f'/revisoes/{revision_id}/previa-pdf')
            self.assertEqual(preview_pdf.status_code, 200)
            self.assertEqual(preview_pdf.mimetype, 'application/pdf')
            self.assertTrue(preview_pdf.data.startswith(b'%PDF-'))
            exported = client.post(f'/revisoes/{revision_id}/exportar', data={'csrf': token})
            self.assertEqual(exported.status_code, 302)
            downloaded = client.get(exported.location)
            self.assertTrue(downloaded.data.startswith(b'%PDF-'))
            self.assertIn('pessoa-teste-mapaastral.pdf', downloaded.headers.get('Content-Disposition', ''))
            self.assertEqual(_pdf_filename('Gustavo Schmid de Jesus', 'mapaastral', 1), 'gustavo-schmid-jesus-mapaastral.pdf')
            self.assertEqual(_pdf_filename('Gustavo Schmid de Jesus', 'astrocartografia', 1), 'gustavo-schmid-jesus-astrocartografia.pdf')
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

    def test_local_mode_allows_lan_and_blocks_public_ip(self):
        with tempfile.TemporaryDirectory() as temp:
            client = create_app(temp).test_client()
            lan_response = client.get(
                '/',
                headers={'Host': '192.168.1.10:8765'},
                environ_base={'REMOTE_ADDR': '192.168.1.25'},
            )
            self.assertEqual(lan_response.status_code, 200)

            public_response = client.get(
                '/',
                headers={'Host': '192.168.1.10:8765'},
                environ_base={'REMOTE_ADDR': '8.8.8.8'},
            )
            self.assertEqual(public_response.status_code, 403)
