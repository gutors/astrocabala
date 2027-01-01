"""Regras de negócio da Central de Entrega do Cliente."""


def extract_first_name(full_name):
    """Extrai o primeiro nome do cliente para saudação acolhedora."""
    cleaned = ' '.join((full_name or '').strip().split())
    if not cleaned:
        return 'Cliente'
    return cleaned.split(' ')[0]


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
