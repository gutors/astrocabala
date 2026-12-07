from datetime import timedelta
import json
import os
from pathlib import Path
import tempfile
import unittest

from portal.app import create_app
from portal.auth import AuthConfig
from portal.storage import Storage


BASE_URL = 'https://app.rotainterna.com.br'
PRODUCTION_ENV = {
    'PORTAL_ALLOWED_HOSTS': 'app.rotainterna.com.br',
    'PORTAL_TRUST_PROXY': '1',
    'PORTAL_SECRET_KEY': 'test-secret-key',
}


class PwaTests(unittest.TestCase):
    def setUp(self):
        self._env_backup = {key: os.environ.get(key) for key in PRODUCTION_ENV}
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _create_authenticated_app(self):
        os.environ.update(PRODUCTION_ENV)
        auth_config = AuthConfig(
            google_client_id='client-id',
            google_client_secret='client-secret',
            admin_emails=('admin@example.com',),
        )
        app = create_app(self.root, auth_config=auth_config)
        app.testing = True
        return app

    def test_session_lifetime_is_30_days(self):
        app = create_app(self.root)
        self.assertEqual(
            app.config['PERMANENT_SESSION_LIFETIME'],
            timedelta(days=30),
        )

    def test_pwa_public_assets_accessible_without_login(self):
        app = self._create_authenticated_app()
        client = app.test_client()

        manifest_resp = client.get('/manifest.webmanifest', base_url=BASE_URL)
        self.assertEqual(manifest_resp.status_code, 200)
        self.assertEqual(manifest_resp.mimetype, 'application/manifest+json')
        manifest = json.loads(manifest_resp.data.decode('utf-8'))
        self.assertEqual(manifest['start_url'], '/')
        self.assertEqual(manifest['display'], 'standalone')
        self.assertEqual(manifest['short_name'], 'AstroCabala')
        self.assertGreaterEqual(len(manifest['icons']), 3)

        for icon in manifest['icons']:
            icon_resp = client.get(icon['src'], base_url=BASE_URL)
            self.assertEqual(icon_resp.status_code, 200)
            self.assertEqual(icon_resp.mimetype, 'image/png')
            self.assertTrue(icon_resp.data.startswith(b'\x89PNG\r\n\x1a\n'))
            icon_resp.close()

        sw_resp = client.get('/sw.js', base_url=BASE_URL)
        self.assertEqual(sw_resp.status_code, 200)
        self.assertIn('javascript', sw_resp.mimetype)
        self.assertEqual(sw_resp.headers.get('Service-Worker-Allowed'), '/')
        self.assertEqual(sw_resp.headers.get('Cache-Control'), 'no-cache')
        sw_resp.close()

        apple_resp = client.get('/apple-touch-icon.png', base_url=BASE_URL)
        self.assertEqual(apple_resp.status_code, 200)
        self.assertEqual(apple_resp.mimetype, 'image/png')
        self.assertTrue(apple_resp.data.startswith(b'\x89PNG\r\n\x1a\n'))
        apple_resp.close()

    def test_login_and_portal_pages_render_pwa_hooks(self):
        app = self._create_authenticated_app()
        client = app.test_client()

        login_resp = client.get('/login', base_url=BASE_URL)
        self.assertEqual(login_resp.status_code, 200)
        self.assertIn(b'rel="manifest" href="/manifest.webmanifest"', login_resp.data)
        self.assertIn(b'pwa_install.js', login_resp.data)
        self.assertIn(b'pwa_install.css', login_resp.data)
        self.assertIn(b'data-pwa-install-trigger', login_resp.data)

        for key in PRODUCTION_ENV:
            os.environ.pop(key, None)

        local_app = create_app(self.root)
        local_app.testing = True
        local_client = local_app.test_client()

        index_resp = local_client.get('/')
        self.assertEqual(index_resp.status_code, 200)
        self.assertIn(b'rel="manifest" href="/manifest.webmanifest"', index_resp.data)
        self.assertIn(b'pwa_install.js', index_resp.data)
        self.assertIn(b'class="user-menu-install"', index_resp.data)
        self.assertIn(b'class="mobile-drawer-install"', index_resp.data)

    def test_client_astrocartography_manifest_uses_client_start_url(self):
        app = self._create_authenticated_app()
        store = Storage(self.root / 'atendimentos.sqlite')
        owner_id = store.create_user(
            email='astro@example.com',
            name='Astrólogo',
            role='admin',
        )
        appointment_id = store.create_appointment(
            {
                'name': 'Maria Silva',
                'birth_label': '1990-07-15 10:30',
                'location_label': 'São Paulo, SP',
            },
            owner_user_id=owner_id,
        )
        chart_id = store.save_chart(
            appointment_id,
            {'birth': {'location': {'name': 'São Paulo'}}},
        )
        draft_id = store.save_astrocartography_draft(
            chart_id,
            {'method': 'in_mundo'},
        )
        share = store.upsert_astrocartography_share(
            chart_id,
            draft_id,
        )
        token = share['token']

        client = app.test_client()
        resp = client.get(
            f'/cliente/astrocartografia/{token}/manifest.webmanifest',
            base_url=BASE_URL,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, 'application/manifest+json')
        manifest = json.loads(resp.data.decode('utf-8'))
        self.assertEqual(manifest['start_url'], f'/cliente/astrocartografia/{token}')
        self.assertEqual(manifest['id'], f'/cliente/astrocartografia/{token}')
        self.assertIn('Maria Silva', manifest['name'])
        self.assertEqual(manifest['display'], 'standalone')

        missing = client.get(
            '/cliente/astrocartografia/token-inexistente/manifest.webmanifest',
            base_url=BASE_URL,
        )
        self.assertEqual(missing.status_code, 404)


if __name__ == '__main__':
    unittest.main()
