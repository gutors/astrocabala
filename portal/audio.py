"""Validação, transcrição via Gemini e utilitários de áudio do portal."""

import base64
import os
import requests


MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_AUDIO_DURATION_SECONDS = 300  # 5 minutos
TRANSCRIBE_RATE_LIMIT = 15
TRANSCRIBE_RATE_WINDOW_SECONDS = 600  # 10 minutos
GEMINI_TIMEOUT_SECONDS = 45
DEFAULT_GEMINI_MODEL = 'gemini-2.5-flash-lite'
GEMINI_API_BASE_URL = 'https://generativelanguage.googleapis.com/v1beta/models'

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

ASTROLOGY_KABBALAH_GLOSSARY = (
    'Tikun, Sefirot, Keter, Chokhmah, Binah, Chesed, Gevurah, Tiferet, '
    'Netzach, Hod, Yesod, Malchut, Klipot, Árvore da Vida, Cabala, '
    'Nodo Norte, Nodo Sul, Ascendente, Descendente, Meio do Céu, Fundo do Céu, '
    'Quíron, Lilith, Retrógrado, Trígono, Quadratura, Oposição, Sextil, Conjunção, '
    'Astrocartografia, Mapa Relocado, Trânsitos, Orbe, Regente, '
    'Áries, Touro, Gêmeos, Câncer, Leão, Virgem, Libra, Escorpião, '
    'Sagitário, Capricórnio, Aquário, Peixes.'
)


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
    if value < 0:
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
    """Retorna o modelo Gemini configurado (padrão: gemini-2.5-flash-lite)."""
    if model:
        return str(model).strip()
    return os.environ.get('PORTAL_GEMINI_MODEL', '').strip() or DEFAULT_GEMINI_MODEL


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
    url = f'{GEMINI_API_BASE_URL}/{resolved_model}:generateContent'
    payload = {
        'contents': [
            {
                'parts': [
                    {'text': build_transcription_prompt(context_hint=context_hint)},
                    {
                        'inline_data': {
                            'mime_type': gemini_mime,
                            'data': base64.b64encode(raw_bytes).decode('ascii'),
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
    transcript = '\n'.join(t for t in texts if t).strip()
    if not transcript:
        raise TranscriptionUpstreamError(
            'Não foi possível identificar fala clara neste áudio.'
        )
    return transcript
