from io import BytesIO
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from portal.app import create_app
from portal.auth import AuthConfig
from portal.branding import (
    BrandingValidationError,
    DEFAULT_BRAND,
    logo_file_path,
    process_and_save_logo,
    regenerate_pwa_icons,
    remove_logo_files,
    report_banner_html,
    report_branding_css,
    report_colophon_html,
    resolve_branding,
    validate_branding_form,
)
from portal.storage import Storage


BASE_URL = 'https://app.astrocabala.com.br'
ADMIN_EMAIL = 'admin@astrocabala.com.br'
ASTRO_EMAIL = 'maria@marialuz.com.br'

PRODUCTION_ENV = {
    'PORTAL_ALLOWED_HOSTS': 'app.astrocabala.com.br',
    'PORTAL_TRUST_PROXY': '1',
    'PORTAL_SECRET_KEY': 'branding-test-secret',
}


class FakeCloudflareVerifier:
    def verify(self, token):
        if not token:
            raise ValueError('sem token')
        return token.lower()


def _make_png_bytes(width=120, height=80, color=(40, 120, 90, 255)):
    buf = BytesIO()
    Image.new('RGBA', (width, height), color).save(buf, format='PNG')
    return buf.getvalue()


class BrandingCoreTests(unittest.TestCase):
    def test_validate_branding_form_normalizes_contacts(self):
        cleaned = validate_branding_form({
            'brand_name': '  Maria Luz Astrologia  ',
            'astrologer_name': 'Maria Silva',
            'astrologer_role': 'Astróloga Cabalística',
            'contact_email': 'CONTATO@MARIALUZ.COM.BR',
            'whatsapp': '(11) 98765-4321',
            'instagram': 'https://www.instagram.com/marialuz.astro/',
            'website': 'marialuz.com.br',
            'theme_id': 'vinho',
        })
        self.assertEqual(cleaned['brand_name'], 'Maria Luz Astrologia')
        self.assertEqual(cleaned['contact_email'], 'contato@marialuz.com.br')
        self.assertEqual(cleaned['whatsapp'], '5511987654321')
        self.assertEqual(cleaned['instagram'], 'marialuz.astro')
        self.assertEqual(cleaned['website'], 'https://marialuz.com.br')
        self.assertEqual(cleaned['theme_id'], 'vinho')

    def test_validate_branding_form_rejects_unsafe_inputs(self):
        with self.assertRaises(BrandingValidationError):
            validate_branding_form({'website': 'javascript:alert(1)'})
        with self.assertRaises(BrandingValidationError):
            validate_branding_form({'instagram': '@invalido com espaco'})
        with self.assertRaises(BrandingValidationError):
            validate_branding_form({'whatsapp': '12345'})
        with self.assertRaises(BrandingValidationError):
            validate_branding_form({'theme_id': 'neon_invalido'})

    def test_logo_processing_and_svg_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            png_bytes = _make_png_bytes(800, 400)
            token, filename = process_and_save_logo(png_bytes, root, theme_id='noite')
            self.assertEqual(filename, 'logo.png')
            self.assertTrue(logo_file_path(root, token, 'logo.png').is_file())
            self.assertTrue(logo_file_path(root, token, 'icon-192.png').is_file())
            self.assertTrue(logo_file_path(root, token, 'icon-512.png').is_file())

            with Image.open(logo_file_path(root, token, 'logo.png')) as saved_logo:
                self.assertLessEqual(saved_logo.width, 512)
                self.assertLessEqual(saved_logo.height, 512)

            new_token, _ = regenerate_pwa_icons(root, token, 'vinho')
            self.assertNotEqual(new_token, token)
            self.assertTrue(logo_file_path(root, new_token, 'icon-192.png').is_file())

            remove_logo_files(root, token)
            self.assertFalse(logo_file_path(root, token, 'logo.png').exists())

            svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
            with self.assertRaises(BrandingValidationError):
                process_and_save_logo(svg_bytes, root)

            with self.assertRaises(BrandingValidationError):
                process_and_save_logo(b'x' * (2 * 1024 * 1024 + 10), root)

    def test_pdf_helpers_render_custom_brand_and_escape_css(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            token, _ = process_and_save_logo(_make_png_bytes(), root, theme_id='indigo')
            user = {'id': 1, 'name': 'Maria', 'email': 'maria@ex.com', 'white_label_enabled': True}
            row = {
                'brand_name': 'Estúdio "Lua"',
                'astrologer_name': 'Maria Silva',
                'astrologer_role': 'Astróloga',
                'contact_email': 'oi@lua.com',
                'whatsapp': '5511999998888',
                'instagram': 'marialua',
                'website': 'https://lua.com',
                'theme_id': 'indigo',
                'logo_token': token,
            }
            brand = resolve_branding(user, row, data_dir=root, include_logo_data_uri=True)
            self.assertTrue(brand.logo_data_uri.startswith('data:image/png;base64,'))

            banner = report_banner_html(brand=brand)
            self.assertIn('data:image/png;base64,', banner)
            self.assertIn('Estúdio &quot;Lua&quot;', banner)
            self.assertIn('Maria Silva', banner)

            colophon = report_colophon_html(brand=brand)
            self.assertIn('https://wa.me/5511999998888', colophon)
            self.assertIn('https://instagram.com/marialua', colophon)
            self.assertIn('https://lua.com', colophon)

            css = report_branding_css(brand=brand)
            self.assertIn('content: "Estúdio \\"Lua\\"";', css)
            self.assertIn('#241d42', css)

            # Se white_label_enabled for False, volta ao padrão AstroCabala
            disabled_user = dict(user, white_label_enabled=False)
            self.assertEqual(resolve_branding(disabled_user, row, data_dir=root), DEFAULT_BRAND)


class BrandingIntegrationTests(unittest.TestCase):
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

    def make_app_and_client(self):
        config = AuthConfig(
            cf_access_team_domain='https://astrocabala.cloudflareaccess.com',
            cf_access_aud='aud-tag',
            admin_emails=(ADMIN_EMAIL,),
        )
        app = create_app(self.root, auth_config=config, cf_verifier=FakeCloudflareVerifier())
        app.testing = True
        return app, app.test_client()

    def login(self, client, email):
        return client.get(
            '/auth/cloudflare',
            base_url=BASE_URL,
            headers={'Cf-Access-Jwt-Assertion': email},
        )

    @staticmethod
    def extract_csrf(html):
        match = re.search(r'name="csrf" value="([^"]+)"', html)
        if not match:
            raise AssertionError('CSRF token não encontrado')
        return match.group(1)

    def test_white_label_end_to_end_admin_portal_and_client_share(self):
        _, admin_client = self.make_app_and_client()
        self.login(admin_client, ADMIN_EMAIL)

        # Admin cadastra astróloga SEM marca própria inicialmente
        page = admin_client.get('/admin/usuarios', base_url=BASE_URL)
        csrf = self.extract_csrf(page.get_data(as_text=True))
        resp = admin_client.post(
            '/admin/usuarios',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'email': ASTRO_EMAIL,
                'name': 'Maria Silva',
                'role': 'astrologer',
            },
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)

        store = Storage(self.root / 'atendimentos.sqlite')
        astro = store.get_user_by_email(ASTRO_EMAIL)
        self.assertFalse(astro['white_label_enabled'])

        # Astróloga sem permissão recebe 403 em /configuracoes/marca
        _, astro_client = self.make_app_and_client()
        self.login(astro_client, ASTRO_EMAIL)
        denied = astro_client.get('/configuracoes/marca', base_url=BASE_URL)
        self.assertEqual(denied.status_code, 403)
        home_without_wl = astro_client.get('/', base_url=BASE_URL).get_data(as_text=True)
        self.assertNotIn('/configuracoes/marca', home_without_wl)

        # Admin habilita marca própria para a astróloga
        admin_client.post(
            f"/admin/usuarios/{astro['id']}/editar",
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'name': 'Maria Silva',
                'email': ASTRO_EMAIL,
                'role': 'astrologer',
                'active': '1',
                'white_label_enabled': '1',
            },
            follow_redirects=False,
        )
        self.assertTrue(store.get_user(astro['id'])['white_label_enabled'])

        # Astróloga configura sua marca com logo, contatos e paleta 'noite'
        settings_page = astro_client.get('/configuracoes/marca', base_url=BASE_URL)
        self.assertEqual(settings_page.status_code, 200)
        astro_csrf = self.extract_csrf(settings_page.get_data(as_text=True))

        save_resp = astro_client.post(
            '/configuracoes/marca',
            base_url=BASE_URL,
            data={
                'csrf': astro_csrf,
                'brand_name': 'Maria Luz Astrologia',
                'astrologer_name': 'Maria Silva',
                'astrologer_role': 'Astróloga Cabalística',
                'contact_email': 'contato@marialuz.com.br',
                'whatsapp': '(11) 98765-4321',
                'instagram': '@marialuz',
                'website': 'https://marialuz.com.br',
                'theme_id': 'noite',
                'logo': (BytesIO(_make_png_bytes()), 'logo.png'),
            },
            content_type='multipart/form-data',
            follow_redirects=False,
        )
        self.assertEqual(save_resp.status_code, 302)
        self.assertIn('salvo=1', save_resp.headers['Location'])

        saved_row = store.get_user_branding(astro['id'])
        self.assertTrue(saved_row['logo_token'])

        # Portal interno da astróloga reflete a marca e a paleta
        home_html = astro_client.get('/', base_url=BASE_URL).get_data(as_text=True)
        self.assertIn('Maria Luz Astrologia', home_html)
        self.assertIn('#16243d', home_html)
        self.assertIn(f"/marca/{saved_row['logo_token']}/logo.png", home_html)

        # Manifesto PWA do portal interno reflete a marca e ícones
        manifest_resp = astro_client.get('/manifest.webmanifest', base_url=BASE_URL)
        manifest = json.loads(manifest_resp.get_data(as_text=True))
        self.assertEqual(manifest['name'], 'Maria Luz Astrologia')
        self.assertEqual(manifest['theme_color'], '#16243d')
        self.assertEqual(
            manifest['icons'][0]['src'],
            f"/marca/{saved_row['logo_token']}/icon-192.png",
        )

        # Rota pública de asset do logo funciona sem login
        _, anon_client = self.make_app_and_client()
        logo_resp = anon_client.get(
            f"/marca/{saved_row['logo_token']}/logo.png",
            base_url=BASE_URL,
        )
        try:
            self.assertEqual(logo_resp.status_code, 200)
            self.assertEqual(logo_resp.mimetype, 'image/png')
        finally:
            logo_resp.close()

        # Compartilhamento de trânsitos do cliente usa a marca da dona do atendimento
        appointment_id = store.create_appointment(
            {
                'name': 'Ana Cliente',
                'birth_label': '01/01/1990 · 12:00',
                'location_label': 'São Paulo, SP',
            },
            owner_user_id=astro['id'],
        )
        chart_id = store.save_chart(
            appointment_id,
            {
                'points': {},
                'birth': {'location': {'lat': -23.55, 'lon': -46.63}},
                'utc': '1990-01-01T14:00:00+00:00',
            },
        )
        draft_id = store.save_transit_draft(chart_id, {'curated': [], 'general_message': ''})
        share = store.upsert_transit_share(chart_id, draft_id)

        client_manifest_resp = anon_client.get(
            f"/cliente/transitos/{share['token']}/manifest.webmanifest",
            base_url=BASE_URL,
        )
        self.assertEqual(client_manifest_resp.status_code, 200)
        client_manifest = json.loads(client_manifest_resp.get_data(as_text=True))
        self.assertEqual(client_manifest['theme_color'], '#16243d')
        self.assertIn('Maria Luz Astrologia', client_manifest['description'])
        self.assertEqual(
            client_manifest['icons'][0]['src'],
            f"/marca/{saved_row['logo_token']}/icon-192.png",
        )

        # Admin desativa white_label -> volta imediatamente ao padrão AstroCabala
        admin_client.post(
            f"/admin/usuarios/{astro['id']}/editar",
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'name': 'Maria Silva',
                'email': ASTRO_EMAIL,
                'role': 'astrologer',
                'active': '1',
            },
            follow_redirects=False,
        )
        self.assertFalse(store.get_user(astro['id'])['white_label_enabled'])
        reverted_manifest = json.loads(
            anon_client.get(
                f"/cliente/transitos/{share['token']}/manifest.webmanifest",
                base_url=BASE_URL,
            ).get_data(as_text=True)
        )
        self.assertEqual(reverted_manifest['theme_color'], '#183e33')
        self.assertIn('AstroCabala', reverted_manifest['description'])

        # Admin reativa e astróloga restaura padrão -> limpa banco e disco
        admin_client.post(
            f"/admin/usuarios/{astro['id']}/editar",
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'name': 'Maria Silva',
                'email': ASTRO_EMAIL,
                'role': 'astrologer',
                'active': '1',
                'white_label_enabled': '1',
            },
            follow_redirects=False,
        )
        restore_resp = astro_client.post(
            '/configuracoes/marca/restaurar',
            base_url=BASE_URL,
            data={'csrf': astro_csrf},
            follow_redirects=False,
        )
        self.assertEqual(restore_resp.status_code, 302)
        self.assertIsNone(store.get_user_branding(astro['id']))
        self.assertFalse(logo_file_path(self.root, saved_row['logo_token'], 'logo.png').exists())


if __name__ == '__main__':
    unittest.main()
