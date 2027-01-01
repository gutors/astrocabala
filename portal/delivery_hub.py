"""Regras de negócio da Central de Entrega do Cliente."""

import re
from urllib.parse import quote

from portal.email_service import EMAIL_RE


VALID_DELIVERY_CHANNELS = ('email', 'whatsapp', 'both')

DELIVERY_CHANNEL_LABELS = {
    'email': 'E-mail',
    'whatsapp': 'WhatsApp',
    'both': 'E-mail + WhatsApp',
}

DELIVERY_STATUS_LABELS = {
    'sent': 'Enviado',
    'partial': 'Parcial',
    'failed': 'Falhou',
}


def extract_first_name(full_name):
    """Extrai o primeiro nome do cliente para saudação acolhedora."""
    cleaned = ' '.join((full_name or '').strip().split())
    if not cleaned:
        return 'Cliente'
    return cleaned.split(' ')[0]


def normalize_whatsapp_digits(raw_phone):
    """Normaliza telefone para dígitos internacionais aceitos por wa.me."""
    stripped = (raw_phone or '').strip()
    has_intl_prefix = stripped.startswith('+') or stripped.startswith('00')
    digits = re.sub(r'\D+', '', stripped)
    if stripped.startswith('00'):
        digits = digits[2:]
    min_len = 8 if has_intl_prefix else 10
    if len(digits) < min_len or len(digits) > 15:
        raise ValueError(
            'Informe um número de WhatsApp válido (com DDI/DDD).'
        )
    if not has_intl_prefix and len(digits) in (10, 11):
        digits = '55' + digits
    return digits


def selected_item_labels(
    *,
    include_natal_pdf=False,
    include_astro_map=False,
    include_astro_pdf=False,
    include_transits=False,
):
    """Retorna os nomes legíveis dos materiais selecionados para entrega."""
    labels = []
    if include_natal_pdf:
        labels.append('PDF · Mapa Natal Cabalístico')
    if include_astro_map:
        labels.append('Astrocartografia Interativa')
    if include_astro_pdf:
        labels.append('PDF · Astrocartografia Autoral')
    if include_transits:
        labels.append('Painel de Trânsitos')
    return labels


def build_whatsapp_message(
    *,
    client_name,
    hub_url,
    brand_name,
    astrologer_name,
    items,
    personal_note='',
):
    """Monta a mensagem pré-preenchida do WhatsApp respeitando o white-label."""
    first_name = extract_first_name(client_name)
    lines = [
        f'Olá, {first_name}!',
        f'Seu estudo preparado por {astrologer_name} ({brand_name}) está pronto na sua Central de Entrega:',
        hub_url,
    ]
    if items:
        lines.append('')
        lines.append('Materiais disponíveis:')
        for item in items:
            lines.append(f'• {item}')
    clean_note = (personal_note or '').strip()
    if clean_note:
        lines.append('')
        lines.append(clean_note)
    return '\n'.join(lines)


def build_whatsapp_url(digits, message):
    """Gera a URL oficial Click to Chat do WhatsApp."""
    encoded = quote(message or '', safe='')
    return f'https://wa.me/{digits}?text={encoded}'


def validate_delivery_request(
    *,
    channel,
    client_email='',
    client_whatsapp='',
    include_natal_pdf=False,
    include_astro_map=False,
    include_astro_pdf=False,
    include_transits=False,
    chart_uncertainty=False,
):
    """Valida canal, contato, elegibilidade por incerteza e seleção de itens."""
    clean_channel = (channel or '').strip().lower()
    if clean_channel not in VALID_DELIVERY_CHANNELS:
        raise ValueError('Canal de envio inválido. Escolha E-mail, WhatsApp ou Ambos.')

    if not any((include_natal_pdf, include_astro_map, include_astro_pdf, include_transits)):
        raise ValueError(
            'Selecione pelo menos um material para liberar na Central de Entrega.'
        )

    if chart_uncertainty and (include_astro_map or include_astro_pdf):
        raise ValueError(
            'A Astrocartografia não está disponível para mapas com horário de nascimento incerto.'
        )

    clean_email = (client_email or '').strip().lower()
    clean_whatsapp = (client_whatsapp or '').strip()

    if clean_channel in ('email', 'both'):
        if not clean_email or not EMAIL_RE.match(clean_email):
            raise ValueError(
                'Informe um e-mail válido do cliente para enviar por e-mail.'
            )

    whatsapp_digits = ''
    if clean_channel in ('whatsapp', 'both'):
        whatsapp_digits = normalize_whatsapp_digits(clean_whatsapp)

    return {
        'channel': clean_channel,
        'client_email': clean_email,
        'client_whatsapp': clean_whatsapp,
        'whatsapp_digits': whatsapp_digits,
        'include_natal_pdf': bool(include_natal_pdf),
        'include_astro_map': bool(include_astro_map),
        'include_astro_pdf': bool(include_astro_pdf),
        'include_transits': bool(include_transits),
    }


def is_share_allowed_by_hub(hub, share_kind):
    """Verifica se um link direto interativo continua autorizado pela Central."""
    if hub is None:
        return True
    if share_kind == 'astro_map':
        return bool(hub.get('include_astro_map'))
    if share_kind == 'transits':
        return bool(hub.get('include_transits'))
    return False


def build_hub_public_items(
    hub,
    *,
    token,
    chart=None,
    natal_export=None,
    astro_share=None,
    astro_export=None,
    transit_share=None,
):
    """Monta os cards públicos da Central respeitando flags e incerteza do horário."""
    is_uncertain = bool((chart or {}).get('uncertainty'))

    show_natal_pdf = bool(hub.get('include_natal_pdf')) and natal_export is not None
    show_astro_map = (
        bool(hub.get('include_astro_map'))
        and not is_uncertain
        and astro_share is not None
    )
    show_astro_pdf = (
        bool(hub.get('include_astro_pdf'))
        and not is_uncertain
        and astro_export is not None
    )
    show_transits = bool(hub.get('include_transits')) and transit_share is not None

    cards = []

    if show_natal_pdf:
        cards.append({
            'key': 'natal',
            'title': 'Mapa Natal Cabalístico',
            'description': (
                'Relatório completo em PDF com mandala, elementos, '
                'Sefirot e comentários autorais.'
            ),
            'actions': [
                {
                    'label': 'Baixar PDF',
                    'url': f'/cliente/entrega/{token}/pdf/natal',
                    'variant': 'primary',
                    'download': True,
                },
            ],
        })

    if show_astro_map or show_astro_pdf:
        astro_actions = []
        if show_astro_map:
            astro_actions.append({
                'label': 'Abrir mapa interativo',
                'url': f"/cliente/astrocartografia/{astro_share['token']}",
                'variant': 'primary',
                'download': False,
            })
        if show_astro_pdf:
            astro_actions.append({
                'label': 'Baixar PDF',
                'url': f'/cliente/entrega/{token}/pdf/astrocartografia',
                'variant': 'secondary' if show_astro_map else 'primary',
                'download': True,
            })
        if show_astro_map and show_astro_pdf:
            astro_desc = (
                'Mapa interativo para explorar linhas e cidades curadas '
                'mais a versão completa em PDF.'
            )
        elif show_astro_map:
            astro_desc = (
                'Mapa interativo para explorar suas linhas planetárias '
                'e cidades selecionadas.'
            )
        else:
            astro_desc = (
                'Relatório em PDF com suas linhas planetárias e leitura '
                'das cidades selecionadas.'
            )
        cards.append({
            'key': 'astrocartography',
            'title': 'Astrocartografia Autoral',
            'description': astro_desc,
            'actions': astro_actions,
        })

    if show_transits:
        cards.append({
            'key': 'transits',
            'title': 'Trânsitos de Longo Alcance',
            'description': (
                'Linha do tempo interativa dos ciclos e momentos-chave '
                'do seu período.'
            ),
            'actions': [
                {
                    'label': 'Abrir trânsitos',
                    'url': f"/cliente/transitos/{transit_share['token']}",
                    'variant': 'primary',
                    'download': False,
                },
            ],
        })

    return cards
