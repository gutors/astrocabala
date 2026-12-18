"""Testes unitários e de integração para ditado por voz e notas de áudio."""

import io
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

from portal.app import create_app
from portal.audio import (
    ASTROLOGY_KABBALAH_GLOSSARY,
    AudioValidationError,
    MAX_AUDIO_BYTES,
    MAX_AUDIO_DURATION_SECONDS,
    TranscriptionConfigError,
    TranscriptionUpstreamError,
    build_transcription_prompt,
    transcribe_audio,
    validate_audio_upload,
)
from portal.auth import AuthConfig
from portal.storage import Storage


BASE_URL = 'https://app.rotainterna.com.br'
ADMIN_EMAIL = 'dono@rotainterna.com.br'
ASTRO_EMAIL = 'astro@rotainterna.com.br'

PRODUCTION_ENV = {
    'PORTAL_ALLOWED_HOSTS': 'app.rotainterna.com.br',
    'PORTAL_TRUST_PROXY': '1',
    'PORTAL_SECRET_KEY': 'test-secret-key',
}


class FakeCloudflareVerifier:
    def verify(self, token):
        if not token:
            raise ValueError('sem token')
        return token.lower()


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload


class AudioModuleUnitTests(unittest.TestCase):
    def test_validate_audio_upload_rejects_empty_bad_mime_over_duration_and_over_size(self):
        with self.assertRaises(AudioValidationError) as empty_ctx:
            validate_audio_upload(b'', 'audio/webm', 5)
        self.assertEqual(empty_ctx.exception.status_code, 400)

        with self.assertRaises(AudioValidationError) as mime_ctx:
            validate_audio_upload(b'hello', 'text/plain', 5)
        self.assertEqual(mime_ctx.exception.status_code, 400)

        with self.assertRaises(AudioValidationError) as dur_ctx:
            validate_audio_upload(b'fake-audio', 'audio/webm', MAX_AUDIO_DURATION_SECONDS + 1)
        self.assertEqual(dur_ctx.exception.status_code, 400)

        with self.assertRaises(AudioValidationError) as size_ctx:
            validate_audio_upload(b'x' * (MAX_AUDIO_BYTES + 1), 'audio/webm', 10)
        self.assertEqual(size_ctx.exception.status_code, 413)

    def test_validate_audio_upload_normalizes_codec_parameters(self):
        mime, duration = validate_audio_upload(b'fake-opus', 'audio/webm;codecs=opus', '42.4')
        self.assertEqual(mime, 'audio/webm')
        self.assertEqual(duration, 42)

    def test_transcribe_audio_calls_gemini_with_glossary_and_api_key(self):
        captured = {}

        def fake_post(url, headers=None, json=None, timeout=None):
            captured['url'] = url
            captured['headers'] = headers
            captured['json'] = json
            captured['timeout'] = timeout
            return FakeResponse(
                200,
                {
                    'candidates': [
                        {
                            'content': {
                                'parts': [
                                    {'text': 'Sol em Áries com Tikun forte.'},
                                ]
                            }
                        }
                    ]
                },
            )

        text = transcribe_audio(
            b'audio-bytes',
            'audio/webm;codecs=opus',
            api_key='secret-gemini-key',
            model='gemini-2.5-flash-lite',
            context_hint='Tikun',
            http_post=fake_post,
        )
        self.assertEqual(text, 'Sol em Áries com Tikun forte.')
        self.assertIn('gemini-2.5-flash-lite:generateContent', captured['url'])
        self.assertEqual(captured['headers']['x-goog-api-key'], 'secret-gemini-key')
        self.assertEqual(captured['timeout'], 45)
        parts = captured['json']['contents'][0]['parts']
        self.assertIn('Tikun', parts[0]['text'])
        self.assertIn('Sefirot', parts[0]['text'])
        self.assertEqual(parts[1]['inline_data']['mime_type'], 'audio/webm')

    def test_transcribe_audio_errors_on_missing_key_timeout_and_upstream_failure(self):
        with self.assertRaises(TranscriptionConfigError):
            transcribe_audio(b'audio', 'audio/webm', api_key='')

        def raise_timeout(*args, **kwargs):
            raise requests.Timeout('timeout')

        with self.assertRaises(TranscriptionUpstreamError):
            transcribe_audio(
                b'audio',
                'audio/webm',
                api_key='key',
                http_post=raise_timeout,
            )

        def return_500(*args, **kwargs):
            return FakeResponse(500, {'error': {'message': 'internal'}})

        with self.assertRaises(TranscriptionUpstreamError):
            transcribe_audio(
                b'audio',
                'audio/webm',
                api_key='key',
                http_post=return_500,
            )

    def test_prompt_contains_astrology_and_kabbalah_glossary(self):
        prompt = build_transcription_prompt(context_hint='Nota geral')
        self.assertIn(ASTROLOGY_KABBALAH_GLOSSARY, prompt)
        self.assertIn('Nota geral', prompt)


class DictationEndpointTests(unittest.TestCase):
    def setUp(self):
        self._env_keys = list(PRODUCTION_ENV.keys()) + [
            'PORTAL_GEMINI_API_KEY',
            'PORTAL_GEMINI_MODEL',
        ]
        self._env_backup = {k: os.environ.get(k) for k in self._env_keys}
        os.environ.update(PRODUCTION_ENV)
        os.environ['PORTAL_GEMINI_API_KEY'] = 'test-gemini-key'
        os.environ['PORTAL_GEMINI_MODEL'] = 'gemini-2.5-flash-lite'
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def make_app(self):
        config = AuthConfig(
            cf_access_team_domain='https://rotainterna.cloudflareaccess.com',
            cf_access_aud='aud-tag',
            admin_emails=(ADMIN_EMAIL,),
        )
        app = create_app(self.root, auth_config=config, cf_verifier=FakeCloudflareVerifier())
        app.testing = True
        return app

    def login_and_get_csrf(self, client, email=ADMIN_EMAIL):
        resp = client.get(
            '/auth/cloudflare',
            base_url=BASE_URL,
            headers={'Cf-Access-Jwt-Assertion': email},
        )
        self.assertEqual(resp.status_code, 302)
        home = client.get('/', base_url=BASE_URL)
        self.assertEqual(home.status_code, 200)
        match = re.search(rb'name="csrf" value="([^"]+)"', home.data)
        self.assertIsNotNone(match)
        return match.group(1).decode()

    @mock.patch('portal.audio.requests.post')
    def test_criterion_1_transcribe_success(self, mock_post):
        mock_post.return_value = FakeResponse(
            200,
            {
                'candidates': [
                    {
                        'content': {
                            'parts': [{'text': 'Sol em Áries no Ascendente.'}]
                        }
                    }
                ]
            },
        )
        app = self.make_app()
        client = app.test_client()
        csrf = self.login_and_get_csrf(client)

        response = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'duration_seconds': '12',
                'context_hint': 'Leitura de Tikun',
                'audio': (io.BytesIO(b'fake-webm-audio'), 'ditado.webm', 'audio/webm;codecs=opus'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {'text': 'Sol em Áries no Ascendente.'})
        self.assertEqual(mock_post.call_count, 1)

    @mock.patch('portal.audio.requests.post')
    def test_criterion_4_unauthenticated_gets_401_json_and_bad_csrf_gets_403(self, mock_post):
        app = self.make_app()
        client = app.test_client()

        unauth = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'audio': (io.BytesIO(b'fake-audio'), 'ditado.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(unauth.status_code, 401)
        self.assertIsNotNone(unauth.get_json())
        self.assertIn('error', unauth.get_json())
        self.assertEqual(mock_post.call_count, 0)

        self.login_and_get_csrf(client)
        bad_csrf = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': 'wrong-token',
                'audio': (io.BytesIO(b'fake-audio'), 'ditado.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(bad_csrf.status_code, 403)
        self.assertEqual(mock_post.call_count, 0)

    @mock.patch('portal.audio.requests.post')
    def test_criterion_5_invalid_uploads_rejected_without_calling_gemini(self, mock_post):
        app = self.make_app()
        client = app.test_client()
        csrf = self.login_and_get_csrf(client)

        empty = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'audio': (io.BytesIO(b''), 'empty.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(empty.status_code, 400)

        wrong_mime = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'audio': (io.BytesIO(b'not audio'), 'nota.txt', 'text/plain'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(wrong_mime.status_code, 400)

        too_long = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'duration_seconds': '301',
                'audio': (io.BytesIO(b'fake-audio'), 'longo.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(too_long.status_code, 400)

        too_big = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'duration_seconds': '60',
                'audio': (io.BytesIO(b'a' * (11 * 1024 * 1024)), 'grande.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(too_big.status_code, 413)
        self.assertEqual(mock_post.call_count, 0)

    @mock.patch('portal.audio.requests.post')
    def test_criterion_6_sqlite_rate_limit_persists_across_app_instances(self, mock_post):
        mock_post.return_value = FakeResponse(
            200,
            {'candidates': [{'content': {'parts': [{'text': 'Ok.'}]}}]},
        )
        app1 = self.make_app()
        client1 = app1.test_client()
        csrf1 = self.login_and_get_csrf(client1)

        for idx in range(15):
            resp = client1.post(
                '/api/audio/transcribe',
                base_url=BASE_URL,
                data={
                    'csrf': csrf1,
                    'duration_seconds': '5',
                    'audio': (io.BytesIO(b'audio'), f'a{idx}.webm', 'audio/webm'),
                },
                content_type='multipart/form-data',
            )
            self.assertEqual(resp.status_code, 200, f'Failed on request {idx + 1}')

        # Simula um segundo worker Gunicorn com uma nova instância da aplicação no mesmo SQLite
        app2 = self.make_app()
        client2 = app2.test_client()
        csrf2 = self.login_and_get_csrf(client2)
        sixteenth = client2.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': csrf2,
                'duration_seconds': '5',
                'audio': (io.BytesIO(b'audio'), 'a16.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(sixteenth.status_code, 429)
        self.assertEqual(mock_post.call_count, 15)

    def test_criterion_6_storage_sliding_window_resets_after_ten_minutes(self):
        store = Storage(self.root / 'atendimentos.sqlite')
        user_id = store.create_user(ASTRO_EMAIL, 'Astro', 'astrologer')
        t0 = 1_700_000_000.0
        for i in range(15):
            self.assertTrue(
                store.check_and_record_transcription_event(user_id, now=t0 + i)
            )
        self.assertFalse(
            store.check_and_record_transcription_event(user_id, now=t0 + 100)
        )
        # Após 601 segundos, os eventos iniciais expiraram
        self.assertTrue(
            store.check_and_record_transcription_event(user_id, now=t0 + 601)
        )

    @mock.patch('portal.audio.requests.post')
    def test_criterion_7_missing_api_key_returns_503_and_timeout_returns_502(self, mock_post):
        app = self.make_app()
        client = app.test_client()
        csrf = self.login_and_get_csrf(client)

        os.environ.pop('PORTAL_GEMINI_API_KEY', None)
        missing = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'audio': (io.BytesIO(b'audio'), 'a.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(missing.status_code, 503)
        self.assertIn('PORTAL_GEMINI_API_KEY', missing.get_json()['error'])
        self.assertEqual(mock_post.call_count, 0)

        os.environ['PORTAL_GEMINI_API_KEY'] = 'test-gemini-key'
        mock_post.side_effect = requests.Timeout('read timed out')
        timed_out = client.post(
            '/api/audio/transcribe',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'audio': (io.BytesIO(b'audio'), 'a.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(timed_out.status_code, 502)
        self.assertIn('error', timed_out.get_json())

    def test_criterion_2_and_3_templates_and_script_wire_dictation(self):
        templates = [
            Path('portal/templates/edit.html'),
            Path('portal/templates/astrocartography.html'),
            Path('portal/templates/astrocartography_transits.html'),
            Path('portal/templates/transits.html'),
        ]
        for tpl in templates:
            content = tpl.read_text(encoding='utf-8')
            self.assertIn('voice_audio.css', content, str(tpl))
            self.assertIn('voice_audio.js', content, str(tpl))
            self.assertIn('data-csrf="{{ csrf }}"', content, str(tpl))

        js = Path('portal/static/voice_audio.js').read_text(encoding='utf-8')
        self.assertIn('appendTranscript', js)
        self.assertIn("new Event('input', { bubbles: true })", js)
        self.assertIn('/api/audio/transcribe', js)


if __name__ == '__main__':
    unittest.main()
