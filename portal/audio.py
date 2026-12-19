"""Validação, transcrição via Gemini e utilitários de áudio do portal."""

import base64
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
import requests


MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_AUDIO_DURATION_SECONDS = 300  # 5 minutos
TRANSCRIBE_RATE_LIMIT = 15
TRANSCRIBE_RATE_WINDOW_SECONDS = 600  # 10 minutos
GEMINI_TIMEOUT_SECONDS = 45
FFMPEG_TIMEOUT_SECONDS = 60
DEFAULT_GEMINI_MODEL = 'gemini-transcribe-1'
GEMINI_API_BASE_URL = 'https://generativelanguage.googleapis.com/v1beta/models'
GEMINI_INTERACTIONS_URL = 'https://generativelanguage.googleapis.com/v1beta/interactions'

AUDIO_DIR_MODE = 0o755
AUDIO_FILE_MODE = 0o644

VALID_AUDIO_SCOPES = (
    'astrocartography',
    'astrocartography_transits',
    'transits',
)
FIELD_KEY_RE = re.compile(r'^[A-Za-z0-9_.:-]{1,160}$')

MIME_EXTENSIONS = {
    'audio/webm': 'webm',
    'audio/ogg': 'ogg',
    'audio/mp4': 'm4a',
    'audio/m4a': 'm4a',
    'audio/x-m4a': 'm4a',
    'audio/mpeg': 'mp3',
    'audio/mp3': 'mp3',
    'audio/wav': 'wav',
    'audio/x-wav': 'wav',
    'audio/aac': 'aac',
}

SUPPORTED_AUDIO_MIMES = {
    'audio/webm': 'audio/webm',
    'audio/ogg': 'audio/ogg',
    'audio/mp4': 'audio/mp4',
    'audio/m4a': 'audio/mp4',
    'audio/x-m4a': 'audio/mp4',
    'audio/mpeg': 'audio/mp3',
    'audio/mp3': 'audio/mp3',
    'audio/wav': 'audio/wav',
    'audio/x-wav': 'audio/wav',
    'audio/aac': 'audio/aac',
}

ASTROLOGY_KABBALAH_VOCABULARY = (
    'Tikun',
    'Sefirot',
    'Keter',
    'Chokhmah',
    'Binah',
    'Chesed',
    'Gevurah',
    'Tiferet',
    'Netzach',
    'Hod',
    'Yesod',
    'Malchut',
    'Malkhut',
    'Klipot',
    'Shem HaMephorash',
    'Árvore da Vida',
    'Cabala',
    'Nodo Norte',
    'Nodo Sul',
    'Ascendente',
    'Descendente',
    'Meio do Céu',
    'Fundo do Céu',
    'Quíron',
    'Lilith',
    'Retrógrado',
    'Trígono',
    'Quadratura',
    'Oposição',
    'Sextil',
    'Conjunção',
    'Astrocartografia',
    'Mapa Relocado',
    'Trânsitos',
    'Orbe',
    'Regente',
    'Áries',
    'Touro',
    'Gêmeos',
    'Câncer',
    'Leão',
    'Virgem',
    'Libra',
    'Escorpião',
    'Sagitário',
    'Capricórnio',
    'Aquário',
    'Peixes',
)

ASTROLOGY_KABBALAH_GLOSSARY = ', '.join(ASTROLOGY_KABBALAH_VOCABULARY) + '.'


class AudioValidationError(Exception):
    """Erro de validação de upload de áudio (400, 413 ou 415)."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class TranscriptionConfigError(Exception):
    """Erro quando a chave de API do Gemini não está configurada (503)."""


class TranscriptionUpstreamError(Exception):
    """Erro de comunicação, timeout ou resposta inválida da API Gemini (502)."""


def normalize_audio_mime(mime_type):
    """Remove parâmetros como ';codecs=opus' e normaliza o MIME para minúsculas."""
    if not mime_type:
        return ''
    return str(mime_type).split(';', 1)[0].strip().lower()


def parse_duration_seconds(raw_duration):
    """Converte duration_seconds opcional em inteiro validado (0..300)."""
    if raw_duration is None or str(raw_duration).strip() == '':
        return 0
    try:
        value = float(str(raw_duration).strip())
    except ValueError as exc:
        raise AudioValidationError(
            'Duração de áudio inválida.',
            status_code=400,
        ) from exc
    if not math.isfinite(value) or value < 0:
        raise AudioValidationError(
            'Duração de áudio inválida.',
            status_code=400,
        )
    rounded = int(round(value))
    if rounded > MAX_AUDIO_DURATION_SECONDS:
        raise AudioValidationError(
            'A gravação ultrapassa o limite máximo de 5 minutos (300 segundos).',
            status_code=400,
        )
    return rounded


def validate_audio_upload(raw_bytes, mime_type, duration_seconds=None):
    """Valida tamanho, conteúdo, duração e tipo MIME de um áudio enviado."""
    if not raw_bytes:
        raise AudioValidationError(
            'Nenhum áudio foi enviado ou o arquivo está vazio.',
            status_code=400,
        )
    if len(raw_bytes) > MAX_AUDIO_BYTES:
        raise AudioValidationError(
            'O áudio ultrapassa o limite máximo de 10 MB.',
            status_code=413,
        )
    parsed_duration = parse_duration_seconds(duration_seconds)
    normalized_mime = normalize_audio_mime(mime_type)
    if normalized_mime not in SUPPORTED_AUDIO_MIMES:
        raise AudioValidationError(
            'Formato de áudio não suportado. Use uma gravação de áudio válida.',
            status_code=400,
        )
    return normalized_mime, parsed_duration


def build_transcription_prompt(context_hint=None):
    """Monta o prompt de transcrição fiel e limpa em português para o Gemini."""
    lines = [
        'Transcreva o áudio a seguir para português do Brasil de forma fiel e limpa.',
        'Regras obrigatórias:',
        '1. Mantenha o conteúdo, o tom e o jeito de falar do astrólogo sem inventar nem resumir ideias.',
        '2. Corrija pontuação, acentuação, maiúsculas e paragrafação natural.',
        '3. Remova vícios de fala e hesitações (como "ééé", "hã", "né", "tipo assim") sem alterar o sentido.',
        f'4. Grafe corretamente termos de astrologia e cabala quando aparecerem: {ASTROLOGY_KABBALAH_GLOSSARY}',
        '5. Retorne APENAS o texto transcrito, sem comentários introdutórios, sem aspas externas e sem markdown.',
    ]
    cleaned_hint = (context_hint or '').strip()[:120]
    if cleaned_hint:
        lines.append(f'Contexto do campo: {cleaned_hint}.')
    return '\n'.join(lines)


def get_gemini_api_key(api_key=None):
    """Retorna a chave configurada do Gemini (ou string vazia se ausente)."""
    if api_key is not None:
        return str(api_key).strip()
    return os.environ.get('PORTAL_GEMINI_API_KEY', '').strip()


def get_gemini_model(model=None):
    """Retorna o modelo Gemini configurado (padrão: gemini-transcribe-1)."""
    if model:
        return str(model).strip()
    return os.environ.get('PORTAL_GEMINI_MODEL', '').strip() or DEFAULT_GEMINI_MODEL


def is_transcribe_interactions_model(model_name):
    """Indica se o modelo usa a API Interactions dedicada (ex.: gemini-transcribe-1)."""
    return str(model_name or '').strip().lower().startswith('gemini-transcribe')


LOGGER = logging.getLogger(__name__)


def _collect_text_items(items):
    """Extrai blocos de texto de listas 'outputs' ou 'steps' da Interactions API."""
    texts = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        if item.get('text'):
            texts.append(str(item['text']).strip())
            continue
        content = item.get('content')
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get('text'):
                    texts.append(str(part['text']).strip())
        elif isinstance(content, dict) and content.get('text'):
            texts.append(str(content['text']).strip())
    return texts


def _extract_interactions_transcript(data):
    """Extrai o texto transcrito da resposta JSON da API Interactions."""
    direct_text = str(data.get('output_text') or '').strip()
    if direct_text:
        return direct_text

    texts = _collect_text_items(data.get('outputs'))
    if not texts:
        texts = _collect_text_items(data.get('steps'))
    return '\n'.join(t for t in texts if t).strip()


def _extract_generate_content_transcript(data):
    """Extrai o texto transcrito da resposta JSON da API generateContent."""
    candidates = data.get('candidates') or []
    parts = []
    if candidates and isinstance(candidates[0], dict):
        content = candidates[0].get('content') or {}
        parts = content.get('parts') or []

    texts = [
        str(part.get('text', '')).strip()
        for part in parts
        if isinstance(part, dict) and part.get('text')
    ]
    return '\n'.join(t for t in texts if t).strip()


def transcribe_audio(
    raw_bytes,
    mime_type,
    *,
    api_key=None,
    model=None,
    context_hint=None,
    http_post=None,
):
    """Envia o áudio inline para a API REST do Gemini e devolve o texto transcrito."""
    resolved_key = get_gemini_api_key(api_key)
    if not resolved_key:
        raise TranscriptionConfigError(
            'A transcrição por voz não está configurada no servidor (PORTAL_GEMINI_API_KEY ausente).'
        )

    normalized_mime = normalize_audio_mime(mime_type)
    gemini_mime = SUPPORTED_AUDIO_MIMES.get(normalized_mime)
    if not gemini_mime:
        raise AudioValidationError(
            'Formato de áudio não suportado para transcrição.',
            status_code=400,
        )

    resolved_model = get_gemini_model(model)
    encoded_audio = base64.b64encode(raw_bytes).decode('ascii')
    use_interactions = is_transcribe_interactions_model(resolved_model)

    if use_interactions:
        url = GEMINI_INTERACTIONS_URL
        payload = {
            'model': resolved_model,
            'input': [
                {
                    'type': 'audio',
                    'data': encoded_audio,
                    'mime_type': gemini_mime,
                }
            ],
            'generation_config': {
                'transcription_config': {
                    'language_codes': ['pt-BR'],
                    'custom_vocabulary': list(ASTROLOGY_KABBALAH_VOCABULARY),
                    'mode': 'smart',
                }
            },
        }
    else:
        url = f'{GEMINI_API_BASE_URL}/{resolved_model}:generateContent'
        payload = {
            'contents': [
                {
                    'parts': [
                        {'text': build_transcription_prompt(context_hint=context_hint)},
                        {
                            'inline_data': {
                                'mime_type': gemini_mime,
                                'data': encoded_audio,
                            }
                        },
                    ]
                }
            ],
            'generationConfig': {
                'temperature': 0.1,
            },
        }

    headers = {
        'x-goog-api-key': resolved_key,
        'Content-Type': 'application/json',
    }
    post_fn = http_post or requests.post

    try:
        response = post_fn(
            url,
            headers=headers,
            json=payload,
            timeout=GEMINI_TIMEOUT_SECONDS,
        )
    except requests.Timeout as exc:
        raise TranscriptionUpstreamError(
            'A transcrição excedeu o tempo limite (45s). Tente novamente.'
        ) from exc
    except requests.RequestException as exc:
        raise TranscriptionUpstreamError(
            'Falha de conexão com o serviço de transcrição. Tente novamente.'
        ) from exc

    if response.status_code != 200:
        raise TranscriptionUpstreamError(
            'O serviço de transcrição retornou um erro temporário. Tente novamente.'
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise TranscriptionUpstreamError(
            'Resposta inválida recebida do serviço de transcrição.'
        ) from exc

    if use_interactions:
        transcript = _extract_interactions_transcript(data)
    else:
        transcript = _extract_generate_content_transcript(data)

    if not transcript:
        LOGGER.warning(
            'Transcrição Gemini vazia (model=%s, status=%s, keys=%s)',
            resolved_model,
            data.get('status') if isinstance(data, dict) else None,
            sorted(data.keys()) if isinstance(data, dict) else type(data).__name__,
        )
        raise TranscriptionUpstreamError(
            'Não foi possível identificar fala clara neste áudio.'
        )
    return transcript


def validate_audio_scope_and_key(scope, field_key):
    """Valida escopo e chave do campo onde a nota de áudio será vinculada."""
    clean_scope = (scope or '').strip()
    if clean_scope not in VALID_AUDIO_SCOPES:
        raise AudioValidationError(
            'Escopo de áudio inválido.',
            status_code=400,
        )
    clean_key = (field_key or '').strip()
    if not clean_key or '..' in clean_key or not FIELD_KEY_RE.match(clean_key):
        raise AudioValidationError(
            'Chave de campo de áudio inválida.',
            status_code=400,
        )
    return clean_scope, clean_key


def ensure_audio_dir(data_dir):
    """Garante <data_dir>/audios com permissão 0755 (legível pelo cron de backup no host)."""
    audio_dir = Path(data_dir) / 'audios'
    audio_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(audio_dir, AUDIO_DIR_MODE)
    return audio_dir


def resolve_audio_path(data_dir, file_name):
    """Resolve o caminho seguro do arquivo de áudio dentro de <data_dir>/audios."""
    if not file_name or Path(file_name).name != file_name or '..' in file_name:
        raise AudioValidationError('Nome de arquivo de áudio inválido.', status_code=400)
    return Path(data_dir) / 'audios' / file_name


def transcode_to_mp3(raw_bytes, mime_type, *, ffmpeg_bin=None):
    """Normaliza gravações de navegador para MP3 mono (64 kbps) via ffmpeg quando disponível."""
    normalized_mime = normalize_audio_mime(mime_type)
    fallback_ext = MIME_EXTENSIONS.get(normalized_mime, 'webm')

    resolved_ffmpeg = (
        ffmpeg_bin
        if ffmpeg_bin is not None
        else shutil.which('ffmpeg')
    )
    if not resolved_ffmpeg:
        return raw_bytes, normalized_mime, fallback_ext

    with tempfile.TemporaryDirectory() as tmp_dir:
        in_path = Path(tmp_dir) / f'input.{fallback_ext}'
        out_path = Path(tmp_dir) / 'output.mp3'
        in_path.write_bytes(raw_bytes)
        try:
            proc = subprocess.run(
                [
                    resolved_ffmpeg,
                    '-y',
                    '-i',
                    str(in_path),
                    '-vn',
                    '-ac',
                    '1',
                    '-ar',
                    '44100',
                    '-b:a',
                    '64k',
                    '-f',
                    'mp3',
                    str(out_path),
                ],
                capture_output=True,
                timeout=FFMPEG_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise AudioValidationError(
                'Não foi possível converter o áudio enviado.',
                status_code=415,
            ) from exc

        if proc.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
            raise AudioValidationError(
                'O arquivo enviado não pôde ser decodificado como áudio válido.',
                status_code=415,
            )

        return out_path.read_bytes(), 'audio/mpeg', 'mp3'


def save_audio_file(data_dir, audio_bytes, ext):
    """Grava o binário de áudio em <data_dir>/audios/<uuid>.<ext> com modo 0644."""
    clean_ext = re.sub(r'[^a-z0-9]', '', (ext or 'mp3').lower()) or 'mp3'
    audio_dir = ensure_audio_dir(data_dir)
    file_name = f'{uuid.uuid4().hex}.{clean_ext}'
    dest_path = audio_dir / file_name
    tmp_path = audio_dir / f'.{file_name}.tmp'
    tmp_path.write_bytes(audio_bytes)
    os.chmod(tmp_path, AUDIO_FILE_MODE)
    os.replace(tmp_path, dest_path)
    os.chmod(dest_path, AUDIO_FILE_MODE)
    return file_name


def remove_audio_file(data_dir, file_name):
    """Remove o arquivo de áudio no disco de forma segura, ignorando ausência."""
    if not file_name:
        return
    try:
        path = resolve_audio_path(data_dir, file_name)
    except AudioValidationError:
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def format_duration_label(duration_seconds):
    """Formata duração em segundos como MM:SS para exibição nos players."""
    safe = max(0, int(duration_seconds or 0))
    mins, secs = divmod(safe, 60)
    return f'{mins:02d}:{secs:02d}'

