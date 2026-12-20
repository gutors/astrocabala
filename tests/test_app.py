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
            self.assertIn('Feminino'.encode(), initial.data)
            self.assertIn('Masculino'.encode(), initial.data)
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
            self.assertNotIn('(página 2)'.encode(), editing.data)
            self.assertNotIn('(página 3)'.encode(), editing.data)
            self.assertIn('id="extra-points-section"'.encode(), editing.data)
            self.assertIn('id="aspects-section"'.encode(), editing.data)
            self.assertIn('id="fill-extra-points-btn"'.encode(), editing.data)
            self.assertIn('id="fill-aspects-btn"'.encode(), editing.data)
            self.assertIn('id="add-question-btn"'.encode(), editing.data)
            self.assertIn('Etapa 1 · Aspectos'.encode(), editing.data)
            self.assertIn('Etapa 2 · Texto dos aspectos selecionados'.encode(), editing.data)
            review = client.post(
                calculated.location + '/revisar',
                data={
                    'csrf': token,
                    'version': '0',
                    'points': ['ascendant', 'sun', 'moon'],
                    'comment_sun': 'Meu Sol',
                    'question': 'Minha pergunta',
                    'answer': 'Minha leitura',
                    'question_2': 'Segunda pergunta',
                    'answer_2': 'Segunda leitura',
                    'question_3': 'Terceira pergunta',
                    'answer_3': 'Terceira leitura',
                    'tikun': 'Minha correção',
                },
            )
            self.assertEqual(review.status_code, 200)
            self.assertIn('id="pdf-zoom-in"'.encode(), review.data)
            revision_id = re.search(rb'/revisoes/(\d+)/previa', review.data).group(1).decode()
            preview = client.get(f'/revisoes/{revision_id}/previa')
            self.assertIn('Minha leitura'.encode(), preview.data)
            self.assertIn('Segunda leitura'.encode(), preview.data)
            self.assertIn('Terceira leitura'.encode(), preview.data)
            reopened = client.get(calculated.location)
            self.assertIn('Segunda pergunta'.encode(), reopened.data)
            self.assertIn('Terceira pergunta'.encode(), reopened.data)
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

    def test_local_mode_lan_access_requires_opt_in_and_stays_disabled_in_prod(self):
        previous = {
            key: os.environ.get(key)
            for key in ('PORTAL_LAN_ACCESS', 'PORTAL_ALLOWED_HOSTS', 'PORTAL_SECRET_KEY')
        }
        try:
            os.environ.pop('PORTAL_LAN_ACCESS', None)
            os.environ.pop('PORTAL_ALLOWED_HOSTS', None)
            os.environ.pop('PORTAL_SECRET_KEY', None)
            with tempfile.TemporaryDirectory() as temp:
                default_client = create_app(temp).test_client()
                self.assertEqual(default_client.get('/').status_code, 200)
                default_lan = default_client.get(
                    '/',
                    headers={'Host': '192.168.1.10:8765'},
                    environ_base={'REMOTE_ADDR': '192.168.1.25'},
                )
                self.assertEqual(default_lan.status_code, 403)

                os.environ['PORTAL_LAN_ACCESS'] = '1'
                lan_client = create_app(temp).test_client()
                lan_response = lan_client.get(
                    '/',
                    headers={'Host': '192.168.1.10:8765'},
                    environ_base={'REMOTE_ADDR': '192.168.1.25'},
                )
                self.assertEqual(lan_response.status_code, 200)

                public_response = lan_client.get(
                    '/',
                    headers={'Host': '192.168.1.10:8765'},
                    environ_base={'REMOTE_ADDR': '8.8.8.8'},
                )
                self.assertEqual(public_response.status_code, 403)

                os.environ['PORTAL_ALLOWED_HOSTS'] = 'app.rotainterna.com.br'
                os.environ['PORTAL_SECRET_KEY'] = 'test-secret'
                prod_client = create_app(temp).test_client()
                prod_lan = prod_client.get(
                    '/',
                    headers={'Host': '192.168.1.10:8765'},
                    environ_base={'REMOTE_ADDR': '192.168.1.25'},
                )
                self.assertEqual(prod_lan.status_code, 403)
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_check_local_time_detects_repeated_dst_hour(self):
        with tempfile.TemporaryDirectory() as temp:
            client = create_app(temp).test_client()

            normal = client.get(
                '/localidades/verificar-horario?timezone=America/Sao_Paulo&birth_date=1992-07-14&birth_time=14:30'
            )
            self.assertEqual(normal.status_code, 200)
            self.assertEqual(normal.get_json()['start_options'], [])
            self.assertEqual(normal.get_json()['end_options'], [])

            repeated = client.get(
                '/localidades/verificar-horario?timezone=America/Sao_Paulo&birth_date=2019-02-16&birth_time=23:30'
            )
            self.assertEqual(repeated.status_code, 200)
            options = repeated.get_json()['start_options']
            self.assertEqual(len(options), 2)
            self.assertEqual([item['offset_label'] for item in options], ['UTC-2', 'UTC-3'])

    def test_api_appointments_returns_only_owned_charts_with_chart_id(self):
        from portal.storage import Storage

        with tempfile.TemporaryDirectory() as temp:
            app = create_app(temp)
            app.testing = True
            client = app.test_client()

            # Trigger local dev auto-login to ensure owner user exists
            home = client.get('/')
            self.assertEqual(home.status_code, 200)

            store = Storage(Path(temp) / 'atendimentos.sqlite')
            owner = store.get_user_by_email('local@localhost')
            other_id = store.create_user(
                email='outro@astrocabala.test',
                name='Outro Astrólogo',
                role='astrologer',
            )

            appt_with_chart = store.create_appointment(
                {
                    'name': 'Ana Clara Vasconcelos',
                    'birth_label': '14/05/1992, 08h40',
                    'location_label': 'Maceió, AL, Brasil',
                },
                owner_user_id=owner['id'],
            )
            chart_id = store.save_chart(appt_with_chart, {'points': []})

            # Appointment without chart must be excluded
            store.create_appointment(
                {
                    'name': 'Sem Mapa',
                    'birth_label': '01/01/1990',
                    'location_label': 'Recife, PE',
                },
                owner_user_id=owner['id'],
            )

            # Another user's appointment must be excluded
            other_appt = store.create_appointment(
                {
                    'name': 'Cliente de Outro',
                    'birth_label': '10/10/1985',
                    'location_label': 'São Paulo, SP',
                },
                owner_user_id=other_id,
            )
            store.save_chart(other_appt, {'points': []})

            resp = client.get('/api/atendimentos')
            self.assertEqual(resp.status_code, 200)
            items = resp.get_json()['items']
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]['chart_id'], chart_id)
            self.assertEqual(items[0]['name'], 'Ana Clara Vasconcelos')
            self.assertEqual(items[0]['birth_label'], '14/05/1992, 08h40')
            self.assertEqual(items[0]['location_label'], 'Maceió, AL, Brasil')

            admin_page = client.get('/admin/atendimentos')
            self.assertEqual(admin_page.status_code, 200)
            self.assertIn(b'id="chart-switcher"', admin_page.data)
            self.assertIn(b'id="switcher-trigger"', admin_page.data)
            self.assertIn(b'Novo atendimento', admin_page.data)
