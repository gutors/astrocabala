"""Testes unitários e de integração para ditado por voz e notas de áudio."""

import io
import os
import re
import stat
import subprocess
import tarfile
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
    transcode_to_mp3,
    transcribe_audio,
    validate_audio_scope_and_key,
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

        for non_finite in ('nan', 'inf', '-inf'):
            with self.assertRaises(AudioValidationError) as nf_ctx:
                validate_audio_upload(b'fake-audio', 'audio/webm', non_finite)
            self.assertEqual(nf_ctx.exception.status_code, 400)

    def test_validate_audio_upload_normalizes_codec_parameters(self):
        mime, duration = validate_audio_upload(b'fake-opus', 'audio/webm;codecs=opus', '42.4')
        self.assertEqual(mime, 'audio/webm')
        self.assertEqual(duration, 42)

    def test_transcribe_audio_defaults_to_gemini_transcribe_1_interactions_api(self):
        captured = {}

        def fake_post(url, headers=None, json=None, timeout=None):
            captured['url'] = url
            captured['headers'] = headers
            captured['json'] = json
            captured['timeout'] = timeout
            return FakeResponse(
                200,
                {
                    'interaction_id': 'int_123',
                    'model': 'gemini-transcribe-1',
                    'outputs': [
                        {
                            'content': [
                                {
                                    'type': 'text',
                                    'text': 'Sol em Áries com Tikun forte.',
                                }
                            ]
                        }
                    ],
                },
            )

        text = transcribe_audio(
            b'audio-bytes',
            'audio/webm;codecs=opus',
            api_key='secret-gemini-key',
            http_post=fake_post,
        )
        self.assertEqual(text, 'Sol em Áries com Tikun forte.')
        self.assertEqual(
            captured['url'],
            'https://generativelanguage.googleapis.com/v1beta/interactions',
        )
        self.assertEqual(captured['headers']['x-goog-api-key'], 'secret-gemini-key')
        self.assertEqual(captured['timeout'], 45)
        self.assertEqual(captured['json']['model'], 'gemini-transcribe-1')
        self.assertEqual(captured['json']['input'][0]['type'], 'audio')
        self.assertEqual(captured['json']['input'][0]['mime_type'], 'audio/webm')
        t_cfg = captured['json']['generation_config']['transcription_config']
        self.assertEqual(t_cfg['language_codes'], ['pt-BR'])
        self.assertEqual(t_cfg['mode'], 'smart')
        self.assertIn('Tikun', t_cfg['custom_vocabulary'])
        self.assertIn('Sefirot', t_cfg['custom_vocabulary'])
        self.assertIn('Shem HaMephorash', t_cfg['custom_vocabulary'])

        # Também extrai corretamente o formato REST com `steps[].content[].text`
        def fake_post_steps(url, headers=None, json=None, timeout=None):
            return FakeResponse(
                200,
                {
                    'id': 'interaction_xyz',
                    'status': 'completed',
                    'model': 'gemini-transcribe-1',
                    'steps': [
                        {
                            'step_type': 'model_output',
                            'content': [
                                {
                                    'type': 'text',
                                    'text': 'Observação sobre o Mapa Relocado.',
                                }
                            ],
                        }
                    ],
                },
            )

        steps_text = transcribe_audio(
            b'audio-bytes',
            'audio/mp4',
            api_key='secret-gemini-key',
            http_post=fake_post_steps,
        )
        self.assertEqual(steps_text, 'Observação sobre o Mapa Relocado.')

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
        os.environ['PORTAL_GEMINI_MODEL'] = 'gemini-transcribe-1'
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
                'output_text': 'Sol em Áries no Ascendente.',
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

        for bad_duration in ('nan', 'inf', '-inf'):
            non_finite_resp = client.post(
                '/api/audio/transcribe',
                base_url=BASE_URL,
                data={
                    'csrf': csrf,
                    'duration_seconds': bad_duration,
                    'audio': (io.BytesIO(b'fake-audio'), 'invalido.webm', 'audio/webm'),
                },
                content_type='multipart/form-data',
            )
            self.assertEqual(non_finite_resp.status_code, 400)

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
            {'output_text': 'Ok.'},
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


class AudioNotesManagementTests(unittest.TestCase):
    def setUp(self):
        self._env_keys = list(PRODUCTION_ENV.keys()) + [
            'PORTAL_GEMINI_API_KEY',
            'PORTAL_GEMINI_MODEL',
        ]
        self._env_backup = {k: os.environ.get(k) for k in self._env_keys}
        os.environ.update(PRODUCTION_ENV)
        os.environ['PORTAL_GEMINI_API_KEY'] = 'test-gemini-key'
        os.environ['PORTAL_GEMINI_MODEL'] = 'gemini-transcribe-1'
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

    def login_and_get_csrf(self, client, email):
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

    def seed_chart(self, owner_email):
        store = Storage(self.root / 'atendimentos.sqlite')
        owner = store.get_user_by_email(owner_email)
        if owner is None:
            owner_id = store.create_user(owner_email, owner_email, 'astrologer')
        else:
            owner_id = owner['id']
        appt_id = store.create_appointment(
            {'name': 'Cliente Teste', 'birth_label': '01/01/1990', 'location_label': 'SP'},
            owner_user_id=owner_id,
        )
        return store.save_chart(appt_id, {'points': {}})

    def test_criterion_8_validate_scope_and_ffmpeg_transcoding_to_mp3(self):
        for bad_scope in ('natal', '../etc', ''):
            with self.assertRaises(AudioValidationError) as ctx:
                validate_audio_scope_and_key(bad_scope, 'general_notes')
            self.assertEqual(ctx.exception.status_code, 400)

        for bad_key in ('', '../secret', 'city/../../x'):
            with self.assertRaises(AudioValidationError) as ctx:
                validate_audio_scope_and_key('astrocartography', bad_key)
            self.assertEqual(ctx.exception.status_code, 400)

        # Fake ffmpeg script que gera um payload MP3 sintético
        fake_ffmpeg = self.root / 'fake-ffmpeg'
        fake_ffmpeg.write_text(
            '#!/bin/sh\n'
            'for last; do :; done\n'
            'printf "ID3fake-mp3-data" > "$last"\n'
            'exit 0\n',
            encoding='utf-8',
        )
        os.chmod(fake_ffmpeg, 0o755)

        out_bytes, out_mime, out_ext = transcode_to_mp3(
            b'fake-webm-bytes',
            'audio/webm;codecs=opus',
            ffmpeg_bin=str(fake_ffmpeg),
        )
        self.assertEqual(out_mime, 'audio/mpeg')
        self.assertEqual(out_ext, 'mp3')
        self.assertTrue(out_bytes.startswith(b'ID3'))

    @mock.patch('portal.audio.shutil.which', return_value=None)
    def test_criterion_8_9_10_upload_replace_stream_range_isolation_and_delete(self, _mock_which):
        app = self.make_app()
        chart_a = self.seed_chart(ASTRO_EMAIL)
        chart_b = self.seed_chart('outra@rotainterna.com.br')

        client_a = app.test_client()
        csrf_a = self.login_and_get_csrf(client_a, ASTRO_EMAIL)

        # Upload inicial
        payload_1 = b'AUDIO-ONE-0123456789'
        resp1 = client_a.post(
            f'/api/mapas/{chart_a}/audios',
            base_url=BASE_URL,
            data={
                'csrf': csrf_a,
                'scope': 'astrocartography',
                'field_key': 'general_notes',
                'duration_seconds': '45',
                'audio': (io.BytesIO(payload_1), 'nota.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(resp1.status_code, 200)
        data1 = resp1.get_json()
        self.assertEqual(data1['scope'], 'astrocartography')
        self.assertEqual(data1['field_key'], 'general_notes')
        self.assertEqual(data1['duration_seconds'], 45)
        self.assertEqual(data1['stream_url'], f"/api/mapas/{chart_a}/audios/{data1['id']}")

        audios_dir = self.root / 'audios'
        self.assertEqual(stat.S_IMODE(audios_dir.stat().st_mode), 0o755)
        files_after_1 = list(audios_dir.iterdir())
        self.assertEqual(len(files_after_1), 1)
        self.assertEqual(stat.S_IMODE(files_after_1[0].stat().st_mode), 0o644)
        first_file = files_after_1[0]

        # Regravar substitui o mesmo slot e apaga o arquivo antigo do disco
        payload_2 = b'AUDIO-TWO-ABCDEFGHIJ'
        resp2 = client_a.post(
            f'/api/mapas/{chart_a}/audios',
            base_url=BASE_URL,
            data={
                'csrf': csrf_a,
                'scope': 'astrocartography',
                'field_key': 'general_notes',
                'duration_seconds': '62',
                'audio': (io.BytesIO(payload_2), 'nota2.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.get_json()
        self.assertEqual(data2['id'], data1['id'])
        self.assertFalse(first_file.exists())
        self.assertEqual(len(list(audios_dir.iterdir())), 1)

        # Criterion 9: GET, HEAD e Range 206 para o dono
        head_resp = client_a.head(data2['stream_url'], base_url=BASE_URL)
        self.assertEqual(head_resp.status_code, 200)
        self.assertEqual(head_resp.headers.get('Accept-Ranges'), 'bytes')

        range_resp = client_a.get(
            data2['stream_url'],
            base_url=BASE_URL,
            headers={'Range': 'bytes=0-4'},
        )
        self.assertEqual(range_resp.status_code, 206)
        self.assertEqual(range_resp.data, b'AUDIO')

        # Outro astrólogo não acessa (404); chart_id errado também retorna 404
        client_b = app.test_client()
        self.login_and_get_csrf(client_b, 'outra@rotainterna.com.br')
        self.assertEqual(
            client_b.get(data2['stream_url'], base_url=BASE_URL).status_code,
            404,
        )
        self.assertEqual(
            client_b.get(f"/api/mapas/{chart_b}/audios/{data2['id']}", base_url=BASE_URL).status_code,
            404,
        )

        # Não autenticado recebe 401 JSON
        anon = app.test_client()
        anon_resp = anon.get(data2['stream_url'], base_url=BASE_URL)
        self.assertEqual(anon_resp.status_code, 401)

        # Criterion 10: Excluir remove do banco e do disco
        del_resp = client_a.post(
            data2['delete_url'],
            base_url=BASE_URL,
            data={'csrf': csrf_a},
        )
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(del_resp.get_json(), {'ok': True})
        self.assertEqual(list(audios_dir.iterdir()), [])
        self.assertEqual(
            client_a.get(data2['stream_url'], base_url=BASE_URL).status_code,
            404,
        )

    @mock.patch('portal.audio.shutil.which', return_value=None)
    @mock.patch('portal.audio.requests.post')
    def test_criterion_11_transcribe_saved_audio(self, mock_post, _mock_which):
        mock_post.return_value = FakeResponse(
            200,
            {'output_text': 'Trânsito de Saturno marcante.'},
        )
        app = self.make_app()
        chart_id = self.seed_chart(ASTRO_EMAIL)
        client = app.test_client()
        csrf = self.login_and_get_csrf(client, ASTRO_EMAIL)

        up = client.post(
            f'/api/mapas/{chart_id}/audios',
            base_url=BASE_URL,
            data={
                'csrf': csrf,
                'scope': 'transits',
                'field_key': 'general_message',
                'duration_seconds': '20',
                'audio': (io.BytesIO(b'saved-audio'), 'msg.webm', 'audio/webm'),
            },
            content_type='multipart/form-data',
        )
        self.assertEqual(up.status_code, 200)
        transcribe_url = up.get_json()['transcribe_url']

        tr = client.post(
            transcribe_url,
            base_url=BASE_URL,
            data={'csrf': csrf, 'context_hint': 'Trânsitos'},
        )
        self.assertEqual(tr.status_code, 200)
        self.assertEqual(tr.get_json(), {'text': 'Trânsito de Saturno marcante.'})
        self.assertEqual(mock_post.call_count, 1)

    def test_criterion_12_only_web_shared_editors_have_audio_recorder(self):
        edit_html = Path('portal/templates/edit.html').read_text(encoding='utf-8')
        self.assertNotIn('data-va-audio-scope', edit_html)

        astro_html = Path('portal/templates/astrocartography.html').read_text(encoding='utf-8')
        self.assertIn('data-va-audio-scope="astrocartography"', astro_html)

        rt_js = Path('portal/static/relocated_transits.js').read_text(encoding='utf-8')
        self.assertIn('data-va-audio-scope="astrocartography_transits"', rt_js)

        transits_html = Path('portal/templates/transits.html').read_text(encoding='utf-8')
        self.assertIn('data-va-audio-scope="transits"', transits_html)

    def test_criterion_13_backup_script_archives_audios_under_atendimentos_prefix(self):
        db_path = self.root / 'atendimentos.sqlite'
        Storage(db_path)
        audios_dir = self.root / 'audios'
        audios_dir.mkdir(mode=0o755)
        sample = audios_dir / 'sample.mp3'
        sample.write_bytes(b'ID3-sample-audio')
        os.chmod(sample, 0o644)

        fake_bin = self.root / 'bin'
        fake_bin.mkdir()
        aws_log = self.root / 'aws_calls.log'
        copied_dir = self.root / 's3_copies'
        copied_dir.mkdir()

        fake_aws = fake_bin / 'aws'
        fake_aws.write_text(
            '#!/usr/bin/env bash\n'
            f'echo "$*" >> "{aws_log}"\n'
            f'cp "$3" "{copied_dir}/$(basename "$3")"\n',
            encoding='utf-8',
        )
        os.chmod(fake_aws, 0o755)

        env = os.environ.copy()
        env['PATH'] = f"{fake_bin}:{env.get('PATH', '')}"
        env['BACKUP_S3_BUCKET'] = 'rotainterna-portal-backups'

        proc = subprocess.run(
            ['bash', 'scripts/backup_sqlite_s3.sh', str(db_path)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        calls = aws_log.read_text(encoding='utf-8').splitlines()
        self.assertEqual(len(calls), 2)
        self.assertIn('s3://rotainterna-portal-backups/atendimentos/atendimentos_', calls[0])
        self.assertIn('s3://rotainterna-portal-backups/atendimentos/audios_', calls[1])

        tarballs = list(copied_dir.glob('audios_*.tar.gz'))
        self.assertEqual(len(tarballs), 1)
        with tarfile.open(tarballs[0], 'r:gz') as tf:
            names = tf.getnames()
            self.assertIn('audios/sample.mp3', names)


class ClientAudioPlaybackTests(unittest.TestCase):
    def setUp(self):
        repo_data = Path(__file__).resolve().parent.parent / 'data'
        if not (repo_data / 'catalog.sqlite').exists() or not (repo_data / 'ephe' / 'sepl_18.se1').exists():
            self.skipTest('Dados locais (catalog.sqlite/ephe) indisponíveis')
        self._env_backup = {k: os.environ.get(k) for k in PRODUCTION_ENV}
        os.environ.update(PRODUCTION_ENV)
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        for asset in ('ephe', 'catalog.sqlite', 'maps'):
            src = repo_data / asset
            if src.exists():
                os.symlink(src, self.root / asset)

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

    def seed_real_chart(self, owner_email, name='Ana Cliente'):
        from datetime import datetime
        from portal.locations import search
        from portal.service import calculate_exact

        store = Storage(self.root / 'atendimentos.sqlite')
        owner = store.get_user_by_email(owner_email)
        if owner is None:
            owner_id = store.create_user(owner_email, owner_email, 'astrologer')
        else:
            owner_id = owner['id']
        birth_location = search(self.root / 'catalog.sqlite', 'São Paulo')[0]
        chart_data = calculate_exact(
            datetime(1990, 5, 15, 14, 30),
            birth_location,
            ephemeris_path=self.root / 'ephe',
        )
        appt_id = store.create_appointment(
            {
                'name': name,
                'birth_label': '15/05/1990 14:30',
                'location_label': 'São Paulo, SP',
            },
            owner_user_id=owner_id,
        )
        chart_id = store.save_chart(appt_id, chart_data)
        return store, chart_id

    def save_disk_audio(self, store, chart_id, scope, field_key, payload=b'ID3-CLIENT-AUDIO', duration=65):
        from portal.audio import save_audio_file

        file_name = save_audio_file(self.root, payload, 'mp3')
        row, _ = store.upsert_audio_note(
            chart_id,
            scope,
            field_key,
            file_name=file_name,
            mime_type='audio/mpeg',
            duration_seconds=duration,
            size_bytes=len(payload),
        )
        return row

    def test_criterion_14_15_16_astrocartography_and_relocated_transits_client_audio(self):
        app = self.make_app()
        store, chart_a = self.seed_real_chart(ASTRO_EMAIL, name='Ana A')
        _, chart_b = self.seed_real_chart('outra@rotainterna.com.br', name='Bia B')

        from portal.locations import search

        lisbon_id = search(self.root / 'catalog.sqlite', 'Lisbon')[0]['id']
        tokyo_id = search(self.root / 'catalog.sqlite', 'Tokyo')[0]['id']

        # Draft com 2 cidades: lisboa visível em trânsitos, tokyo oculta em trânsitos
        draft_id = store.save_astrocartography_draft(
            chart_a,
            {
                'method': 'in_mundo',
                'bodies': ['sun', 'moon', 'venus', 'jupiter'],
                'relocated_location_ids': [lisbon_id, tokyo_id],
                'notes': 'Síntese geral de astrocartografia.',
                'relocated_transits': {
                    'global_date': '2026-06-15',
                    'include_fast': False,
                    'cities': {
                        lisbon_id: {
                            'include_in_client': True,
                            'timing_note': 'Excelente janela em Lisboa.',
                        },
                        tokyo_id: {
                            'include_in_client': False,
                            'timing_note': 'Nota oculta para Tóquio.',
                        },
                    },
                },
            },
        )
        share_a = store.upsert_astrocartography_share(chart_a, draft_id)
        token_a = share_a['token']

        # Áudios em chart A e chart B
        audio_general = self.save_disk_audio(store, chart_a, 'astrocartography', 'general_notes', b'GENERAL-AUDIO-BYTES', 75)
        audio_city_lisboa = self.save_disk_audio(store, chart_a, 'astrocartography', f'city:{lisbon_id}', b'LISBOA-AUDIO-BYTES', 40)
        audio_rt_visible = self.save_disk_audio(store, chart_a, 'astrocartography_transits', f'city:{lisbon_id}', b'RT-LISBOA-BYTES', 55)
        audio_rt_hidden = self.save_disk_audio(store, chart_a, 'astrocartography_transits', f'city:{tokyo_id}', b'RT-HIDDEN-BYTES', 30)
        audio_wrong_scope = self.save_disk_audio(store, chart_a, 'transits', 'general_message', b'TRANSITS-ONLY', 25)
        audio_other_chart = self.save_disk_audio(store, chart_b, 'astrocartography', 'general_notes', b'OTHER-CHART', 20)

        client = app.test_client()

        # Criterion 14: página pública de astrocartografia renderiza players onde há áudio e não cria placeholder em Tóquio
        page = client.get(f'/cliente/astrocartografia/{token_a}', base_url=BASE_URL)
        self.assertEqual(page.status_code, 200)
        html = page.data.decode('utf-8')
        self.assertIn(f'/cliente/astrocartografia/{token_a}/audios/{audio_general["id"]}', html)
        self.assertIn('01:15', html)
        self.assertIn(f'/cliente/astrocartografia/{token_a}/audios/{audio_city_lisboa["id"]}', html)
        self.assertNotIn(f'data-client-audio-key="city:{tokyo_id}"', html)

        # Criterion 14: página pública de trânsitos relocados renderiza player da cidade visível
        rt_page = client.get(f'/cliente/astrocartografia/{token_a}/transitos', base_url=BASE_URL)
        self.assertEqual(rt_page.status_code, 200)
        rt_html = rt_page.data.decode('utf-8')
        self.assertIn(f'/cliente/astrocartografia/{token_a}/audios/{audio_rt_visible["id"]}', rt_html)
        self.assertIn('00:55', rt_html)
        self.assertNotIn(f'/audios/{audio_rt_hidden["id"]}', rt_html)

        # Criterion 15: GET, HEAD e Range 206 públicos com Accept-Ranges: bytes
        stream_url = f'/cliente/astrocartografia/{token_a}/audios/{audio_general["id"]}'
        head_resp = client.head(stream_url, base_url=BASE_URL)
        self.assertEqual(head_resp.status_code, 200)
        self.assertEqual(head_resp.headers.get('Accept-Ranges'), 'bytes')

        range_resp = client.get(stream_url, base_url=BASE_URL, headers={'Range': 'bytes=0-6'})
        self.assertEqual(range_resp.status_code, 206)
        self.assertEqual(range_resp.data, b'GENERAL')

        # Criterion 16: isolamento estrito (outro mapa, outro escopo, item oculto, token inválido -> 404)
        self.assertEqual(
            client.get(f'/cliente/astrocartografia/{token_a}/audios/{audio_other_chart["id"]}', base_url=BASE_URL).status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/cliente/astrocartografia/{token_a}/audios/{audio_wrong_scope["id"]}', base_url=BASE_URL).status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/cliente/astrocartografia/{token_a}/audios/{audio_rt_hidden["id"]}', base_url=BASE_URL).status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/cliente/astrocartografia/token-invalido/audios/{audio_general["id"]}', base_url=BASE_URL).status_code,
            404,
        )

    def test_criterion_14_15_16_transits_client_audio_and_pdf_only_blocking(self):
        app = self.make_app()
        store, chart_a = self.seed_real_chart(ASTRO_EMAIL, name='Carlos Trânsitos')
        _, chart_b = self.seed_real_chart('outra@rotainterna.com.br', name='Outro')

        draft_id = store.save_transit_draft(
            chart_a,
            {
                'reference_date': '2026-06-15',
                'pinned_ids': ['saturn_conjunction_sun'],
                'pdf_ids': ['saturn_conjunction_sun', 'jupiter_trine_moon'],
                'notes': {'saturn_conjunction_sun': 'Nota visível ao cliente.'},
                'general_message': 'Síntese geral do ciclo.',
            },
        )
        share_a = store.upsert_transit_share(chart_a, draft_id)
        token_a = share_a['token']

        audio_general = self.save_disk_audio(store, chart_a, 'transits', 'general_message', b'TRANSIT-GENERAL', 90)
        audio_pinned = self.save_disk_audio(store, chart_a, 'transits', 'transit:saturn_conjunction_sun', b'PINNED-AUDIO', 35)
        audio_pdf_only = self.save_disk_audio(store, chart_a, 'transits', 'transit:jupiter_trine_moon', b'PDF-ONLY-AUDIO', 50)
        audio_wrong_scope = self.save_disk_audio(store, chart_a, 'astrocartography', 'general_notes', b'ASTRO-SCOPE', 20)
        audio_other_chart = self.save_disk_audio(store, chart_b, 'transits', 'general_message', b'OTHER-CHART', 20)

        client = app.test_client()

        # Página de trânsitos do cliente renderiza player da síntese geral
        page = client.get(f'/cliente/transitos/{token_a}', base_url=BASE_URL)
        self.assertEqual(page.status_code, 200)
        html = page.data.decode('utf-8')
        self.assertIn(f'/cliente/transitos/{token_a}/audios/{audio_general["id"]}', html)
        self.assertIn('01:30', html)
        self.assertNotIn(f'/audios/{audio_pdf_only["id"]}', html)

        # GET/HEAD e Range 206 para áudios visíveis (general_message e transit fixado)
        for visible_audio, expected_prefix in (
            (audio_general, b'TRANSIT'),
            (audio_pinned, b'PINNED-'),
        ):
            url = f'/cliente/transitos/{token_a}/audios/{visible_audio["id"]}'
            head = client.head(url, base_url=BASE_URL)
            self.assertEqual(head.status_code, 200)
            self.assertEqual(head.headers.get('Accept-Ranges'), 'bytes')

            part = client.get(url, base_url=BASE_URL, headers={'Range': 'bytes=0-6'})
            self.assertEqual(part.status_code, 206)
            self.assertEqual(part.data, expected_prefix)

        # Bloqueio 404 para PDF-only (não fixado para cliente), outro escopo, outro mapa, token inválido
        self.assertEqual(
            client.get(f'/cliente/transitos/{token_a}/audios/{audio_pdf_only["id"]}', base_url=BASE_URL).status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/cliente/transitos/{token_a}/audios/{audio_wrong_scope["id"]}', base_url=BASE_URL).status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/cliente/transitos/{token_a}/audios/{audio_other_chart["id"]}', base_url=BASE_URL).status_code,
            404,
        )
        self.assertEqual(
            client.get(f'/cliente/transitos/token-invalido/audios/{audio_general["id"]}', base_url=BASE_URL).status_code,
            404,
        )


if __name__ == '__main__':
    unittest.main()
