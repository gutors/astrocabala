import os
import re
import tempfile
import unittest
from pathlib import Path

from portal.app import create_app


class BirthEditTests(unittest.TestCase):
    def _setup_client(self, temp_dir):
        project = Path(__file__).resolve().parent.parent
        ephe_env = os.environ.get('SWISS_EPHEMERIS_PATH')
        ephe_path = (project / ephe_env) if ephe_env else (project / 'data/ephe')
        if not (project / 'data/catalog.sqlite').exists() or not ephe_path.exists():
            self.skipTest('catálogo e efemérides locais não configurados')
        root = Path(temp_dir)
        (root / 'catalog.sqlite').symlink_to(project / 'data/catalog.sqlite')
        (root / 'ephe').symlink_to(ephe_path)
        app = create_app(root)
        app.testing = True
        client = app.test_client()
        initial = client.get('/')
        token = re.search(rb'name="csrf" value="([^"]+)"', initial.data).group(1).decode()
        results = client.get('/localidades?q=maceio').get_json()
        place = next(item for item in results if item['region'] == 'AL' and item['source'] == 'IBGE')
        return app, client, token, place

    def test_edit_birth_time_in_place_recalculates_and_preserves_custom_text(self):
        with tempfile.TemporaryDirectory() as temp:
            _app, client, token, place = self._setup_client(temp)

            created = client.post(
                '/calcular',
                data={
                    'csrf': token,
                    'name': 'Maria Clara',
                    'gender': 'female',
                    'birth_date': '1992-05-12',
                    'birth_time': '10:30',
                    'location_id': place['id'],
                    'question': 'Carreira',
                },
            )
            self.assertEqual(created.status_code, 302)
            chart_id = int(created.location.rstrip('/').split('/')[-1])

            # Verifica endpoint de pré-preenchimento
            payload_res = client.get(f'/api/mapas/{chart_id}/dados')
            self.assertEqual(payload_res.status_code, 200)
            payload = payload_res.get_json()
            self.assertEqual(payload['name'], 'Maria Clara')
            self.assertEqual(payload['birth_date'], '1992-05-12')
            self.assertEqual(payload['birth_time'], '10:30')
            self.assertEqual(payload['time_certainty'], 'exact')

            # Salva revisão com comentário autoral no Ascendente e texto vazio na Lua
            rev = client.post(
                f'/mapas/{chart_id}/revisar',
                data={
                    'csrf': token,
                    'version': '0',
                    'points': ['ascendant', 'sun', 'moon'],
                    'comment_ascendant': 'Texto autoral escrito à mão durante a sessão.',
                    'comment_sun': '',
                    'comment_moon': '',
                    'question': 'Carreira',
                    'answer': 'Resposta autoral',
                    'tikun': '',
                },
            )
            self.assertEqual(rev.status_code, 200)

            # Edita de 10:30 para 22:30 mantendo a mesma cidade e mesmo chart_id
            edit_res = client.post(
                f'/mapas/{chart_id}/editar-dados',
                data={
                    'csrf': token,
                    'return_to': f'/mapas/{chart_id}',
                    'name': 'Maria Clara',
                    'gender': 'female',
                    'time_certainty': 'exact',
                    'birth_date': '1992-05-12',
                    'birth_time': '22:30',
                    'keep_existing_location': 'yes',
                },
                headers={
                    'X-Requested-With': 'XMLHttpRequest',
                    'Accept': 'application/json',
                },
            )
            self.assertEqual(edit_res.status_code, 200)
            edit_json = edit_res.get_json()
            self.assertTrue(edit_json['ok'])
            self.assertEqual(edit_json['redirect'], f'/mapas/{chart_id}')

            # Não duplicou atendimento
            appts = client.get('/api/atendimentos').get_json()['items']
            self.assertEqual(len(appts), 1)
            self.assertEqual(appts[0]['chart_id'], chart_id)
            self.assertIn('22h30', appts[0]['birth_label'])

            # Página recarregada mostra resumo do que mudou e preserva comentário autoral
            page = client.get(f'/mapas/{chart_id}')
            self.assertEqual(page.status_code, 200)
            html = page.data.decode('utf-8')
            self.assertIn('22h30', html)
            self.assertIn('Mapa recalculado', html)
            self.assertIn('Ascendente:', html)
            self.assertIn('Texto autoral escrito à mão durante a sessão.', html)
            self.assertIn('revise seu comentário autoral', html)

    def test_edit_only_name_does_not_recalculate_chart(self):
        with tempfile.TemporaryDirectory() as temp:
            _app, client, token, place = self._setup_client(temp)

            created = client.post(
                '/calcular',
                data={
                    'csrf': token,
                    'name': 'Ana',
                    'gender': 'female',
                    'birth_date': '1990-07-15',
                    'birth_time': '10:30',
                    'location_id': place['id'],
                    'question': '',
                },
            )
            chart_id = int(created.location.rstrip('/').split('/')[-1])

            edit_res = client.post(
                f'/mapas/{chart_id}/editar-dados',
                data={
                    'csrf': token,
                    'return_to': '//evil.example.com/phish',
                    'name': 'Ana Paula',
                    'gender': 'female',
                    'time_certainty': 'exact',
                    'birth_date': '1990-07-15',
                    'birth_time': '10:30',
                    'keep_existing_location': 'yes',
                },
            )
            self.assertEqual(edit_res.status_code, 302)
            # Redirecionamento seguro ignora host externo
            self.assertTrue(edit_res.location.endswith(f'/mapas/{chart_id}'))

            page = client.get(f'/mapas/{chart_id}')
            html = page.data.decode('utf-8')
            self.assertIn('Leitura de Ana Paula', html)
            self.assertIn('Dados cadastrais atualizados (sem alteração no mapa astral).', html)

            # Sem CSRF retorna 403
            no_csrf = client.post(f'/mapas/{chart_id}/editar-dados', data={'name': 'X'})
            self.assertEqual(no_csrf.status_code, 403)


if __name__ == '__main__':
    unittest.main()
