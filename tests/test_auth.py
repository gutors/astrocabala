import os
import re
import tempfile
import time
import unittest
from pathlib import Path

from authlib.jose import JsonWebKey, jwt

from portal.app import create_app
from portal.auth import AuthConfig, CloudflareAccessVerifier, safe_next_path
from portal.storage import Storage


BASE_URL = 'https://app.rotainterna.com.br'
ADMIN_EMAIL = 'dono@rotainterna.com.br'
ASTRO_EMAIL = 'astro@rotainterna.com.br'
OTHER_EMAIL = 'outra@rotainterna.com.br'
FAKE_PDF = b'%PDF-1.4 teste'

PRODUCTION_ENV = {
    'PORTAL_ALLOWED_HOSTS': 'app.rotainterna.com.br',
    'PORTAL_TRUST_PROXY': '1',
    'PORTAL_SECRET_KEY': 'test-secret-key',
}


class FakeCloudflareVerifier:
    """Usa o próprio token como e-mail; a validação real é testada à parte."""

    def verify(self, token):
        if not token:
            raise ValueError('sem token')
        return token.lower()


class ProductionAuthTests(unittest.TestCase):
    def setUp(self):
        self._env_backup = {key: os.environ.get(key) for key in PRODUCTION_ENV}
        os.environ.update(PRODUCTION_ENV)
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def make_client(self, google=False):
        config = AuthConfig(
            google_client_id='client-id' if google else '',
            google_client_secret='client-secret' if google else '',
            cf_access_team_domain='https://rotainterna.cloudflareaccess.com',
            cf_access_aud='aud-tag',
            admin_emails=(ADMIN_EMAIL,),
        )
        app = create_app(self.root, auth_config=config, cf_verifier=FakeCloudflareVerifier())
        app.testing = True
        return app.test_client()

    @staticmethod
    def get(client, path, **kwargs):
        return client.get(path, base_url=BASE_URL, **kwargs)

    def login(self, client, email):
        response = self.get(client, '/auth/cloudflare', headers={'Cf-Access-Jwt-Assertion': email})
        return response

    def seed_appointment(self, owner_email):
        """Cria atendimento -> mapa -> revisão -> PDF de um usuário, direto no banco."""
        store = Storage(self.root / 'atendimentos.sqlite')
        owner = store.get_user_by_email(owner_email)
        appointment_id = store.create_appointment({'name': 'Pessoa de ' + owner_email}, owner_user_id=owner['id'])
        chart_id = store.save_chart(appointment_id, {'points': {}})
        revision_id, _ = store.save_revision(chart_id, {'comments': []}, 0)
        export_id = store.save_export(revision_id, '1', FAKE_PDF)
        return {'appointment_id': appointment_id, 'chart_id': chart_id, 'export_id': export_id}

    def test_health_and_host_checks(self):
        client = self.make_client()
        health = client.get('/health', headers={'Host': 'localhost'})
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json(), {'status': 'ok'})
        wrong_host = client.get('/', base_url='https://evil.example.com')
        self.assertEqual(wrong_host.status_code, 403)

    def test_requires_secret_key_in_production(self):
        os.environ.pop('PORTAL_SECRET_KEY')
        with self.assertRaises(RuntimeError):
            create_app(self.root, auth_config=AuthConfig())

    def test_anonymous_is_sent_to_login_page(self):
        client = self.make_client(google=True)
        response = self.get(client, '/mapas/1?x=1')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login?next=', response.location)

        api = self.get(client, '/api/paises')
        self.assertEqual(api.status_code, 401)

        login_page = self.get(client, '/login')
        self.assertEqual(login_page.status_code, 200)
        self.assertIn('Entrar com Google'.encode(), login_page.data)
        self.assertIn('Receber código por e-mail'.encode(), login_page.data)

    def test_spoofed_cloudflare_email_header_is_ignored(self):
        client = self.make_client()
        response = self.get(client, '/', headers={'Cf-Access-Authenticated-User-Email': ADMIN_EMAIL})
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.location)

    def test_cloudflare_login_opens_session_and_logout_closes_it(self):
        client = self.make_client()
        login = self.login(client, ADMIN_EMAIL)
        self.assertEqual(login.status_code, 302)
        self.assertTrue(login.location.endswith('/'))

        home = self.get(client, '/')
        self.assertEqual(home.status_code, 200)
        self.assertIn(b'Sair', home.data)

        token = re.search(rb'name="csrf" value="([^"]+)"', home.data).group(1).decode()
        logout = client.post('/logout', data={'csrf': token}, base_url=BASE_URL)
        self.assertEqual(logout.status_code, 302)
        self.assertEqual(self.get(client, '/').status_code, 302)

    def test_login_redirects_back_to_safe_next(self):
        client = self.make_client()
        self.get(client, '/login?next=/admin/usuarios')
        login = self.login(client, ADMIN_EMAIL)
        self.assertTrue(login.location.endswith('/admin/usuarios'))

    def test_browser_favicon_request_does_not_hijack_login_redirect(self):
        client = self.make_client()
        self.get(client, '/login?next=/')
        favicon = self.get(client, '/favicon.ico')
        self.assertEqual(favicon.status_code, 404)
        login = self.login(client, ADMIN_EMAIL)
        self.assertTrue(login.location.endswith('/'))

    def test_unregistered_and_inactive_emails_are_refused(self):
        client = self.make_client()
        refused = self.login(client, 'desconhecido@gmail.com')
        self.assertEqual(refused.status_code, 403)
        self.assertIn('não tem acesso'.encode(), refused.data)

        store = Storage(self.root / 'atendimentos.sqlite')
        user_id = store.create_user(ASTRO_EMAIL, 'Astro', 'astrologer')
        store.set_user_active(user_id, False)
        self.assertEqual(self.login(client, ASTRO_EMAIL).status_code, 403)

    def test_deactivated_user_loses_existing_session(self):
        client = self.make_client()
        store = Storage(self.root / 'atendimentos.sqlite')
        user_id = store.create_user(ASTRO_EMAIL, 'Astro', 'astrologer')
        self.login(client, ASTRO_EMAIL)
        self.assertEqual(self.get(client, '/').status_code, 200)
        store.set_user_active(user_id, False)
        self.assertEqual(self.get(client, '/').status_code, 302)

    def test_astrologers_only_see_their_own_data(self):
        client = self.make_client()
        store = Storage(self.root / 'atendimentos.sqlite')
        store.create_user(ASTRO_EMAIL, 'Astro', 'astrologer')
        store.create_user(OTHER_EMAIL, 'Outra', 'astrologer')
        mine = self.seed_appointment(ASTRO_EMAIL)
        theirs = self.seed_appointment(OTHER_EMAIL)

        self.login(client, ASTRO_EMAIL)
        home = self.get(client, '/')
        self.assertIn(('Pessoa de ' + ASTRO_EMAIL).encode(), home.data)
        self.assertNotIn(('Pessoa de ' + OTHER_EMAIL).encode(), home.data)

        self.assertEqual(self.get(client, f"/pdfs/{mine['export_id']}").data, FAKE_PDF)
        self.assertEqual(self.get(client, f"/pdfs/{theirs['export_id']}").status_code, 404)
        self.assertEqual(self.get(client, f"/mapas/{theirs['chart_id']}/astrocartografia").status_code, 404)
        self.assertEqual(
            self.get(client, f"/api/mapas/{theirs['chart_id']}/astrocartografia/dados").status_code,
            404,
        )

    def test_admin_area_is_separate_and_restricted(self):
        client = self.make_client()
        store = Storage(self.root / 'atendimentos.sqlite')
        store.create_user(ASTRO_EMAIL, 'Astro', 'astrologer')
        theirs = self.seed_appointment(ASTRO_EMAIL)

        self.login(client, ADMIN_EMAIL)
        home = self.get(client, '/')
        self.assertNotIn(('Pessoa de ' + ASTRO_EMAIL).encode(), home.data)

        overview = self.get(client, '/admin/atendimentos')
        self.assertEqual(overview.status_code, 200)
        self.assertIn(('Pessoa de ' + ASTRO_EMAIL).encode(), overview.data)
        self.assertEqual(self.get(client, f"/pdfs/{theirs['export_id']}").data, FAKE_PDF)

        astro_client = self.make_client()
        self.login(astro_client, ASTRO_EMAIL)
        self.assertEqual(self.get(astro_client, '/admin/usuarios').status_code, 403)
        self.assertEqual(self.get(astro_client, '/admin/atendimentos').status_code, 403)

    def test_admin_appointments_renders_astrologer_filter_search_and_sort(self):
        client = self.make_client()
        store = Storage(self.root / 'atendimentos.sqlite')
        store.create_user(ASTRO_EMAIL, 'Astro', 'astrologer')
        self.seed_appointment(ADMIN_EMAIL)
        self.seed_appointment(ASTRO_EMAIL)
        admin = store.get_user_by_email(ADMIN_EMAIL)
        astro = store.get_user_by_email(ASTRO_EMAIL)
        detailed_id = store.create_appointment(
            {
                'name': 'Maria Silva',
                'birth_label': '12/05/1990, 14h30',
                'location_label': 'São Paulo, SP, Brasil',
            },
            owner_user_id=admin['id'],
        )
        store.save_chart(detailed_id, {'points': {}})

        self.login(client, ADMIN_EMAIL)
        overview = self.get(client, '/admin/atendimentos')
        self.assertEqual(overview.status_code, 200)
        html = overview.data.decode('utf-8')
        self.assertIn('id="astrologer-filter"', html)
        self.assertIn('id="appointment-search"', html)
        self.assertIn('id="appointment-sort"', html)
        self.assertIn(f'data-astrologer-chip="owner:{admin["id"]}"', html)
        self.assertIn(f'value="owner:{astro["id"]}"', html)
        self.assertIn('Meus (2)', html)
        self.assertIn('Astro (1)', html)
        self.assertIn(f'data-name="Pessoa de {ADMIN_EMAIL}"', html)
        self.assertIn(f'data-name="Pessoa de {ASTRO_EMAIL}"', html)
        self.assertIn('12/05/1990, 14h30 · São Paulo, SP, Brasil', html)
        self.assertIn('class="appointment-details"', html)
        self.assertIn('Abrir mapa', html)

    def test_admin_registers_and_deactivates_users(self):
        client = self.make_client()
        self.login(client, ADMIN_EMAIL)
        page = self.get(client, '/admin/usuarios')
        token = re.search(rb'name="csrf" value="([^"]+)"', page.data).group(1).decode()

        created = client.post(
            '/admin/usuarios',
            data={'csrf': token, 'email': 'Nova@RotaInterna.com.br', 'name': 'Nova', 'role': 'astrologer'},
            base_url=BASE_URL,
        )
        self.assertEqual(created.status_code, 302)
        store = Storage(self.root / 'atendimentos.sqlite')
        new_user = store.get_user_by_email('nova@rotainterna.com.br')
        self.assertEqual(new_user['role'], 'astrologer')

        updated_page = self.get(client, '/admin/usuarios')
        updated_html = updated_page.data.decode('utf-8')
        self.assertIn('id="user-search"', updated_html)
        self.assertIn('<th scope="col">Nome</th>', updated_html)
        self.assertIn('data-name="Nova"', updated_html)
        self.assertIn('data-email="nova@rotainterna.com.br"', updated_html)
        self.assertIn('data-edit-user', updated_html)
        self.assertIn('data-delete-user', updated_html)
        self.assertNotIn('Definido no servidor', updated_html)

        edited = client.post(
            f"/admin/usuarios/{new_user['id']}/editar",
            data={
                'csrf': token,
                'name': 'Nova Editada',
                'email': 'nova.editada@rotainterna.com.br',
                'role': 'admin',
                'active': '0',
            },
            base_url=BASE_URL,
        )
        self.assertEqual(edited.status_code, 302)
        edited_user = store.get_user(new_user['id'])
        self.assertEqual(edited_user['name'], 'Nova Editada')
        self.assertEqual(edited_user['email'], 'nova.editada@rotainterna.com.br')
        self.assertEqual(edited_user['role'], 'admin')
        self.assertFalse(edited_user['active'])

        admin = store.get_user_by_email(ADMIN_EMAIL)
        client.post(
            f"/admin/usuarios/{admin['id']}/editar",
            data={
                'csrf': token,
                'name': 'Admin Principal',
                'email': 'outro@rotainterna.com.br',
                'role': 'astrologer',
                'active': '0',
            },
            base_url=BASE_URL,
        )
        refreshed_admin = store.get_user(admin['id'])
        self.assertEqual(refreshed_admin['name'], 'Admin Principal')
        self.assertEqual(refreshed_admin['email'], ADMIN_EMAIL)
        self.assertEqual(refreshed_admin['role'], 'admin')
        self.assertTrue(refreshed_admin['active'])

        owned_appt_id = store.create_appointment({'name': 'Cliente da Nova'}, owner_user_id=new_user['id'])
        removed = client.post(
            f"/admin/usuarios/{new_user['id']}/remover",
            data={'csrf': token},
            base_url=BASE_URL,
        )
        self.assertEqual(removed.status_code, 302)
        self.assertIsNone(store.get_user(new_user['id']))
        self.assertIsNone(store.owner_of('appointment', owned_appt_id))

        blocked_remove = client.post(
            f"/admin/usuarios/{admin['id']}/remover",
            data={'csrf': token},
            base_url=BASE_URL,
        )
        self.assertIn('error=', blocked_remove.location)
        self.assertIsNotNone(store.get_user(admin['id']))

        recreated = client.post(
            '/admin/usuarios',
            data={'csrf': token, 'email': 'nova@rotainterna.com.br', 'name': 'Nova', 'role': 'astrologer'},
            base_url=BASE_URL,
        )
        self.assertEqual(recreated.status_code, 302)
        new_user = store.get_user_by_email('nova@rotainterna.com.br')

        duplicate = client.post(
            '/admin/usuarios',
            data={'csrf': token, 'email': 'nova@rotainterna.com.br', 'role': 'astrologer'},
            base_url=BASE_URL,
        )
        self.assertIn('error=', duplicate.location)

        client.post(
            f"/admin/usuarios/{new_user['id']}/status",
            data={'csrf': token, 'active': '0'},
            base_url=BASE_URL,
        )
        self.assertFalse(store.get_user(new_user['id'])['active'])

        admin = store.get_user_by_email(ADMIN_EMAIL)
        client.post(
            f"/admin/usuarios/{admin['id']}/status",
            data={'csrf': token, 'active': '0'},
            base_url=BASE_URL,
        )
        self.assertTrue(store.get_user(admin['id'])['active'])

    def test_existing_appointments_are_claimed_by_first_admin(self):
        store = Storage(self.root / 'atendimentos.sqlite')
        orphan_id = store.create_appointment({'name': 'Antigo'})
        self.make_client()
        admin = store.get_user_by_email(ADMIN_EMAIL)
        self.assertEqual(store.owner_of('appointment', orphan_id), admin['id'])

    def test_public_client_routes_stay_open(self):
        client = self.make_client()
        response = self.get(client, '/cliente/astrocartografia/token-inexistente')
        self.assertEqual(response.status_code, 404)

    def test_google_disabled_returns_not_found(self):
        client = self.make_client(google=False)
        self.assertEqual(self.get(client, '/auth/google').status_code, 404)


class CloudflareVerifierTests(unittest.TestCase):
    TEAM = 'https://rotainterna.cloudflareaccess.com'

    def setUp(self):
        self.key = JsonWebKey.generate_key('RSA', 2048, is_private=True, options={'kid': 'k1'})
        public_jwks = {'keys': [self.key.as_dict(is_private=False)]}
        self.verifier = CloudflareAccessVerifier(self.TEAM, 'aud-tag', fetch_keys=lambda: public_jwks)

    def token(self, **overrides):
        now = int(time.time())
        claims = {
            'iss': self.TEAM,
            'aud': ['aud-tag'],
            'email': 'Dono@RotaInterna.com.br',
            'iat': now,
            'exp': now + 600,
        }
        claims.update(overrides)
        return jwt.encode({'alg': 'RS256', 'kid': 'k1'}, claims, self.key).decode()

    def test_valid_token_returns_lowercase_email(self):
        self.assertEqual(self.verifier.verify(self.token()), 'dono@rotainterna.com.br')

    def test_rejects_wrong_audience_issuer_and_expired(self):
        for overrides in (
            {'aud': ['outra-aplicacao']},
            {'iss': 'https://atacante.cloudflareaccess.com'},
            {'exp': int(time.time()) - 3600},
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    self.verifier.verify(self.token(**overrides))

    def test_rejects_token_signed_by_other_key(self):
        other = JsonWebKey.generate_key('RSA', 2048, is_private=True, options={'kid': 'k1'})
        forged = jwt.encode({'alg': 'RS256', 'kid': 'k1'}, {
            'iss': self.TEAM,
            'aud': ['aud-tag'],
            'email': 'dono@rotainterna.com.br',
            'exp': int(time.time()) + 600,
        }, other).decode()
        with self.assertRaises(ValueError):
            self.verifier.verify(forged)


class SafeNextTests(unittest.TestCase):
    def test_only_local_paths_are_accepted(self):
        self.assertEqual(safe_next_path('/mapas/1?x=2'), '/mapas/1?x=2')
        for value in (
            'https://evil.com',
            '//evil.com',
            '/\\evil.com',
            '/login',
            '/auth/google',
            '/favicon.ico',
            '/apple-touch-icon.png',
            '/api/paises',
            None,
            '',
        ):
            with self.subTest(value=value):
                self.assertIsNone(safe_next_path(value))


class LocalDevAuthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_local_dev_supports_logout_and_relogin(self):
        app = create_app(data_dir=self.root)
        client = app.test_client()

        home = client.get('/')
        self.assertEqual(home.status_code, 200)
        self.assertIn(b'Sair', home.data)
        self.assertIn(b'mobile-menu-trigger', home.data)

        token = re.search(rb'name="csrf" value="([^"]+)"', home.data).group(1).decode()
        logout = client.post('/logout', data={'csrf': token})
        self.assertEqual(logout.status_code, 302)
        self.assertTrue(logout.location.endswith('/login'))

        blocked = client.get('/')
        self.assertEqual(blocked.status_code, 302)
        self.assertIn('/login', blocked.location)

        login_page = client.get('/login')
        self.assertEqual(login_page.status_code, 200)
        self.assertIn('Entrar como Astrólogo local'.encode(), login_page.data)

        login_token = re.search(rb'name="csrf" value="([^"]+)"', login_page.data).group(1).decode()
        relogin = client.post('/auth/local', data={'csrf': login_token})
        self.assertEqual(relogin.status_code, 302)
        self.assertTrue(relogin.location.endswith('/'))
        self.assertEqual(client.get('/').status_code, 200)


if __name__ == '__main__':
    unittest.main()
