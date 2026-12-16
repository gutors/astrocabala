"""Motor de trânsitos sobre mapas relocados (Astrocartografia) via Swiss Ephemeris."""

from datetime import date, datetime, timezone
from html import escape
import math

from portal.astrocartography import (
    calculate_relocated_chart,
    format_degree_pt,
)
from portal.astrocartography_methodology import (
    ENERGY_PROFILES,
    GOALS_BY_ID,
    HORIZONS,
    human_line_label,
    profile_for_line,
)
from portal.domain import sign_for_longitude
from portal.transits import (
    calculate_sky_positions,
    house_for_longitude,
)

MIN_TRANSIT_DATE = date(1900, 1, 1)
MAX_TRANSIT_DATE = date(2100, 12, 31)
POLAR_LATITUDE_LIMIT = 66.5

OUTER_PLANETS = ('jupiter', 'saturn', 'uranus', 'neptune', 'pluto')
FAST_PLANETS = ('mars', 'venus')

MONTHS_SHORT_PT = (
    'Jan',
    'Fev',
    'Mar',
    'Abr',
    'Mai',
    'Jun',
    'Jul',
    'Ago',
    'Set',
    'Out',
    'Nov',
    'Dez',
)

SIGNS_META = (
    {'id': 'aries', 'name': 'Áries', 'short': 'Ari', 'glyph': '♈\ufe0e', 'element': 'fire'},
    {'id': 'taurus', 'name': 'Touro', 'short': 'Tou', 'glyph': '♉\ufe0e', 'element': 'earth'},
    {'id': 'gemini', 'name': 'Gêmeos', 'short': 'Gêm', 'glyph': '♊\ufe0e', 'element': 'air'},
    {'id': 'cancer', 'name': 'Câncer', 'short': 'Cân', 'glyph': '♋\ufe0e', 'element': 'water'},
    {'id': 'leo', 'name': 'Leão', 'short': 'Leã', 'glyph': '♌\ufe0e', 'element': 'fire'},
    {'id': 'virgo', 'name': 'Virgem', 'short': 'Vir', 'glyph': '♍\ufe0e', 'element': 'earth'},
    {'id': 'libra', 'name': 'Libra', 'short': 'Lib', 'glyph': '♎\ufe0e', 'element': 'air'},
    {'id': 'scorpio', 'name': 'Escorpião', 'short': 'Esc', 'glyph': '♏\ufe0e', 'element': 'water'},
    {'id': 'sagittarius', 'name': 'Sagitário', 'short': 'Sag', 'glyph': '♐\ufe0e', 'element': 'fire'},
    {'id': 'capricorn', 'name': 'Capricórnio', 'short': 'Cap', 'glyph': '♑\ufe0e', 'element': 'earth'},
    {'id': 'aquarius', 'name': 'Aquário', 'short': 'Aqu', 'glyph': '♒\ufe0e', 'element': 'air'},
    {'id': 'pisces', 'name': 'Peixes', 'short': 'Pei', 'glyph': '♓\ufe0e', 'element': 'water'},
)

SIGNS_BY_ID = {item['id']: item for item in SIGNS_META}

ELEMENT_COLORS = {
    'fire': {'stroke': '#ae352d', 'fill': '#f2b0a8'},
    'earth': {'stroke': '#1b6644', 'fill': '#c2e3cc'},
    'air': {'stroke': '#725204', 'fill': '#f9de80'},
    'water': {'stroke': '#205c96', 'fill': '#c2ddf4'},
}

NATAL_WHEEL_BODIES = (
    ('sun', 'Sol', '☉'),
    ('moon', 'Lua', '☽'),
    ('mercury', 'Mercúrio', '☿'),
    ('venus', 'Vênus', '♀'),
    ('mars', 'Marte', '♂'),
    ('jupiter', 'Júpiter', '♃'),
    ('saturn', 'Saturno', '♄'),
    ('uranus', 'Urano', '♅'),
    ('neptune', 'Netuno', '♆'),
    ('pluto', 'Plutão', '♇'),
)

PLANET_META = {
    'jupiter': {
        'name': 'Júpiter',
        'glyph': '♃',
        'is_outer': True,
        'tone': 'harmonic',
        'action_short': 'expansão e abertura',
        'window_hint': 'Janela de ~2 a 3 meses',
        'client_tone': 'Abertura, fluidez e oportunidades em destaque.',
    },
    'saturn': {
        'name': 'Saturno',
        'glyph': '♄',
        'is_outer': True,
        'tone': 'tense',
        'action_short': 'estrutura, limites e realismo',
        'window_hint': 'Janela de ~3 a 5 meses',
        'client_tone': 'Pede planejamento firme, paciência e revisão de compromissos.',
    },
    'uranus': {
        'name': 'Urano',
        'glyph': '♅',
        'is_outer': True,
        'tone': 'tense',
        'action_short': 'imprevistos e renovação',
        'window_hint': 'Janela de ~6 a 10 meses',
        'client_tone': 'Traz movimento inesperado e pedido de flexibilidade na rotina.',
    },
    'neptune': {
        'name': 'Netuno',
        'glyph': '♆',
        'is_outer': True,
        'tone': 'portal',
        'action_short': 'sensibilidade e névoa',
        'window_hint': 'Janela de ~8 a 12 meses',
        'client_tone': 'Aumenta intuição e inspiração, mas pede clareza nos combinados práticos.',
    },
    'pluto': {
        'name': 'Plutão',
        'glyph': '♇',
        'is_outer': True,
        'tone': 'portal',
        'action_short': 'transformação profunda',
        'window_hint': 'Janela de ~1 a 2 anos',
        'client_tone': 'Ativa mudanças estruturais e encerramento de ciclos antigos.',
    },
    'mars': {
        'name': 'Marte',
        'glyph': '♂',
        'is_outer': False,
        'tone': 'tense',
        'action_short': 'gatilho de ação e pressa',
        'window_hint': 'Gatilho curto (~7 a 12 dias)',
        'client_tone': 'Acelera o ritmo dos dias; ótimo para agir, pede calma para evitar desgaste.',
    },
    'venus': {
        'name': 'Vênus',
        'glyph': '♀',
        'is_outer': False,
        'tone': 'harmonic',
        'action_short': 'gatilho de leveza e encontro',
        'window_hint': 'Gatilho curto (~5 a 9 dias)',
        'client_tone': 'Favorece prazer, receptividade, acordos agradáveis e bem-estar imediato.',
    },
}

HOUSE_TOPICS = {
    1: {'short': 'Identidade e postura', 'area': 'identidade, corpo e presença pessoal'},
    2: {'short': 'Recursos próprios', 'area': 'finanças próprias e estabilidade material'},
    3: {'short': 'Comunicação e rotina local', 'area': 'comunicação, estudos e trocas cotidianas'},
    4: {'short': 'Lar e raízes', 'area': 'moradia, família, pertencimento e base emocional'},
    5: {'short': 'Criação e prazer', 'area': 'criatividade, projetos autorais e lazer'},
    6: {'short': 'Trabalho diário e saúde', 'area': 'rotina produtiva, organização e bem-estar físico'},
    7: {'short': 'Relações e parcerias', 'area': 'vínculos afetivos, parcerias e acordos a dois'},
    8: {'short': 'Recursos compartilhados', 'area': 'contratos, intimidade e transformações profundas'},
    9: {'short': 'Expansão e viagens', 'area': 'estudos, horizontes internacionais e visão de futuro'},
    10: {'short': 'Carreira e imagem pública', 'area': 'vocação, visibilidade profissional e metas públicas'},
    11: {'short': 'Redes e projetos coletivos', 'area': 'amizades, grupos e planos de longo prazo'},
    12: {'short': 'Bastidores e descanso', 'area': 'recolhimento, encerramentos e mundo interno'},
}

ANGLE_CONJUNCTION_ORB = 2.0
NATAL_CROSS_ORB = 3.0

ASPECTS = (
    {
        'id': 'conjunction',
        'angle': 0.0,
        'label': 'Conjunção',
        'glyph': '☌',
        'nature': 'portal',
        'orb_outer': ANGLE_CONJUNCTION_ORB,
        'orb_fast': ANGLE_CONJUNCTION_ORB,
        'priority': 50,
    },
)

NATAL_CROSS_ASPECTS = (
    {
        'id': 'conjunction',
        'angle': 0.0,
        'label': 'Conjunção',
        'glyph': '☌',
        'nature': 'portal',
        'orb': NATAL_CROSS_ORB,
    },
    {
        'id': 'square',
        'angle': 90.0,
        'label': 'Quadratura',
        'glyph': '□',
        'nature': 'tense',
        'orb': NATAL_CROSS_ORB,
    },
    {
        'id': 'opposition',
        'angle': 180.0,
        'label': 'Oposição',
        'glyph': '☍',
        'nature': 'tense',
        'orb': NATAL_CROSS_ORB,
    },
)

GOAL_TO_HOUSE_ANGLE = {
    'carreira': (10, 'MC'),
    'prosperidade': (10, 'MC'),
    'amor': (7, 'DSC'),
    'lar': (4, 'IC'),
    'vitalidade': (1, 'ASC'),
    'estudos': (3, 'ASC'),
    'proposito': (1, 'ASC'),
}


def today_iso():
    """Retorna a data atual em UTC no formato YYYY-MM-DD."""
    return datetime.now(timezone.utc).date().isoformat()


def parse_transit_date(raw_date, *, default_today=False):
    """Valida e converte uma data ISO (YYYY-MM-DD) na faixa 1900-01-01..2100-12-31."""
    if raw_date is None or str(raw_date).strip() == '':
        if default_today:
            return datetime.now(timezone.utc).date()
        raise ValueError('Informe uma data válida no formato AAAA-MM-DD.')
    if isinstance(raw_date, datetime):
        parsed = raw_date.date()
    elif isinstance(raw_date, date):
        parsed = raw_date
    else:
        text = str(raw_date).strip()
        try:
            parsed = datetime.strptime(text, '%Y-%m-%d').date()
        except ValueError as exc:
            raise ValueError(f'Data inválida: {text}. Use o formato AAAA-MM-DD.') from exc
    if parsed < MIN_TRANSIT_DATE or parsed > MAX_TRANSIT_DATE:
        raise ValueError(
            f'Data fora do intervalo suportado ({MIN_TRANSIT_DATE.isoformat()} a {MAX_TRANSIT_DATE.isoformat()}).'
        )
    return parsed


def format_date_br(iso_date):
    """Formata YYYY-MM-DD como DD/MM/AAAA."""
    if not iso_date:
        return ''
    parts = str(iso_date).split('-')
    if len(parts) != 3:
        return str(iso_date)
    return f'{parts[2]}/{parts[1]}/{parts[0]}'


def format_month_year(iso_date):
    """Formata YYYY-MM-DD como Mês/AAAA (ex.: Jun/2026)."""
    if not iso_date:
        return ''
    parts = str(iso_date).split('-')
    if len(parts) != 3:
        return str(iso_date)
    try:
        month_idx = max(0, min(11, int(parts[1]) - 1))
    except ValueError:
        return str(iso_date)
    return f'{MONTHS_SHORT_PT[month_idx]}/{parts[0]}'


def format_degree_compact(longitude):
    """Formata longitude zodiacal de forma compacta (ex.: 'Ari 14°')."""
    lon = float(longitude) % 360.0
    sign_id = sign_for_longitude(lon)
    sign_short = SIGNS_BY_ID.get(sign_id, {'short': sign_id[:3].title()})['short']
    deg = int(lon % 30.0)
    return f'{sign_short} {deg:02d}°'


def _shortest_angle_diff(lon_a, lon_b):
    diff = abs((float(lon_a) % 360.0) - (float(lon_b) % 360.0))
    return 360.0 - diff if diff > 180.0 else diff


def _find_natal_cross_aspects(transit_lon, transit_meta, natal_points):
    """Retorna conjunções, quadraturas e oposições (≤ 3°) do planeta em trânsito aos planetas natais."""
    if not natal_points:
        return []
    matches = []
    for natal_key, natal_name, natal_glyph in NATAL_WHEEL_BODIES:
        point = natal_points.get(natal_key)
        if not point or point.get('longitude') is None:
            continue
        natal_lon = float(point['longitude']) % 360.0
        sep = _shortest_angle_diff(transit_lon, natal_lon)
        for asp in NATAL_CROSS_ASPECTS:
            orb = abs(sep - asp['angle'])
            if orb > asp['orb']:
                continue
            orb_rounded = round(orb, 1)
            orb_br = f'{orb:.1f}'.replace('.', ',')
            effective_nature = transit_meta['tone'] if asp['id'] == 'conjunction' else asp['nature']
            matches.append({
                'natal_key': natal_key,
                'natal_name': natal_name,
                'natal_glyph': natal_glyph,
                'aspect_id': asp['id'],
                'aspect_label': asp['label'],
                'aspect_glyph': asp['glyph'],
                'nature': effective_nature,
                'orb': orb_rounded,
                'orb_br': orb_br,
                'label': f"{asp['glyph']} {natal_glyph} {natal_name} ({orb_br}°)",
                'summary': (
                    f"{transit_meta['name']} também forma {asp['label'].lower()} com "
                    f"{natal_name} natal ({orb_br}°)."
                ),
            })
            break
    matches.sort(key=lambda item: (item['orb'], item['natal_key']))
    return matches


def _goal_house_and_angle(goal_id):
    return GOAL_TO_HOUSE_ANGLE.get(goal_id or 'carreira', (10, 'MC'))


def normalize_relocated_transits(raw_data, *, relocated_ids=None, default_date=None):
    """Normaliza o bloco JSON `relocated_transits` com defaults seguros e interseção de cidades."""
    fallback_date = (
        parse_transit_date(default_date, default_today=True).isoformat()
        if default_date is not None
        else today_iso()
    )
    source = raw_data if isinstance(raw_data, dict) else {}

    raw_global = source.get('global_date')
    try:
        global_date = parse_transit_date(raw_global, default_today=False).isoformat()
    except ValueError:
        global_date = fallback_date

    include_fast = bool(source.get('include_fast', True))
    raw_cities = source.get('cities') if isinstance(source.get('cities'), dict) else {}

    if relocated_ids is not None:
        ordered_ids = list(dict.fromkeys(str(item).strip() for item in relocated_ids if str(item).strip()))
    else:
        ordered_ids = [str(key).strip() for key in raw_cities.keys() if str(key).strip()]

    cities = {}
    for loc_id in ordered_ids:
        entry = raw_cities.get(loc_id) if isinstance(raw_cities.get(loc_id), dict) else {}
        use_custom_date = bool(entry.get('use_custom_date', False))
        raw_custom = entry.get('custom_date')
        try:
            custom_date = parse_transit_date(raw_custom, default_today=False).isoformat()
        except ValueError:
            custom_date = global_date
        include_in_client = bool(entry.get('include_in_client', False))
        raw_excluded = entry.get('excluded_transit_ids')
        if isinstance(raw_excluded, list):
            excluded_ids = list(
                dict.fromkeys(str(item).strip() for item in raw_excluded if str(item).strip())
            )
        elif isinstance(raw_excluded, dict):
            excluded_ids = list(
                dict.fromkeys(str(key).strip() for key, val in raw_excluded.items() if val and str(key).strip())
            )
        else:
            excluded_ids = []
        timing_note = str(entry.get('timing_note') or '').strip()[:2000]
        cities[loc_id] = {
            'use_custom_date': use_custom_date,
            'custom_date': custom_date,
            'include_in_client': include_in_client,
            'excluded_transit_ids': excluded_ids,
            'timing_note': timing_note,
        }

    return {
        'global_date': global_date,
        'include_fast': include_fast,
        'cities': cities,
    }


def validate_relocated_transits_payload(payload, *, relocated_ids):
    """Valida estritamente o payload de salvamento da curadoria de trânsitos relocados."""
    if not isinstance(payload, dict):
        raise ValueError('Payload de trânsitos relocados deve ser um objeto JSON.')

    global_date = parse_transit_date(payload.get('global_date'), default_today=False).isoformat()
    raw_include_fast = payload.get('include_fast', True)
    if not isinstance(raw_include_fast, bool):
        raise ValueError('Campo include_fast deve ser booleano.')

    raw_cities = payload.get('cities')
    if raw_cities is None:
        raw_cities = {}
    if not isinstance(raw_cities, dict):
        raise ValueError('Campo cities deve ser um objeto indexado por location_id.')

    allowed_ids = list(dict.fromkeys(str(item).strip() for item in (relocated_ids or []) if str(item).strip()))
    allowed_set = set(allowed_ids)

    validated_cities = {}
    for loc_id in allowed_ids:
        entry = raw_cities.get(loc_id)
        if entry is None:
            validated_cities[loc_id] = {
                'use_custom_date': False,
                'custom_date': global_date,
                'include_in_client': False,
                'excluded_transit_ids': [],
                'timing_note': '',
            }
            continue
        if not isinstance(entry, dict):
            raise ValueError(f'Configuração inválida para a cidade {loc_id}.')
        use_custom_date = bool(entry.get('use_custom_date', False))
        raw_custom = entry.get('custom_date')
        if use_custom_date or (raw_custom is not None and str(raw_custom).strip() != ''):
            custom_date = parse_transit_date(raw_custom, default_today=False).isoformat()
        else:
            custom_date = global_date
        include_in_client = bool(entry.get('include_in_client', False))
        raw_excluded = entry.get('excluded_transit_ids', [])
        if isinstance(raw_excluded, dict):
            excluded_ids = list(
                dict.fromkeys(str(k).strip() for k, v in raw_excluded.items() if v and str(k).strip())
            )
        elif isinstance(raw_excluded, list):
            excluded_ids = list(
                dict.fromkeys(str(item).strip() for item in raw_excluded if str(item).strip())
            )
        else:
            raise ValueError(f'Lista de trânsitos excluídos inválida para {loc_id}.')
        timing_note = str(entry.get('timing_note') or '').strip()[:2000]
        validated_cities[loc_id] = {
            'use_custom_date': use_custom_date,
            'custom_date': custom_date,
            'include_in_client': include_in_client,
            'excluded_transit_ids': excluded_ids,
            'timing_note': timing_note,
        }

    # Cidades extras enviadas pelo cliente (ex.: removidas em outra aba) são descartadas pela interseção
    for loc_id in list(raw_cities.keys()):
        if str(loc_id).strip() not in allowed_set:
            continue

    return {
        'global_date': global_date,
        'include_fast': raw_include_fast,
        'cities': validated_cities,
    }


def preserve_relocated_transits(previous_draft_data, relocated_ids):
    """Preserva `relocated_transits` do rascunho anterior para as cidades mantidas."""
    if not isinstance(previous_draft_data, dict):
        return None
    raw = previous_draft_data.get('relocated_transits')
    if not isinstance(raw, dict):
        return None
    return normalize_relocated_transits(raw, relocated_ids=relocated_ids)


def has_client_visible_transits(draft_data, relocated_ids=None):
    """Retorna True se ao menos uma cidade mantida tiver `include_in_client = True`."""
    if not isinstance(draft_data, dict):
        return False
    raw = draft_data.get('relocated_transits')
    if not isinstance(raw, dict):
        return False
    ids = relocated_ids if relocated_ids is not None else draft_data.get('relocated_location_ids') or []
    normalized = normalize_relocated_transits(raw, relocated_ids=ids)
    return any(bool(cfg.get('include_in_client')) for cfg in normalized['cities'].values())


def _build_studio_aspect_text(meta, aspect, angle_key, goal_short, nature):
    area_by_angle = {
        'IC': 'lar e base emocional',
        'MC': 'carreira e metas públicas',
        'DSC': 'relações e acordos',
        'ASC': 'corpo e postura',
    }
    area = area_by_angle.get(angle_key, 'experiência local')
    if nature == 'tense':
        return (
            f"{meta['name']} em {aspect['label'].lower()} ao {angle_key} relocado cobra "
            f"{meta['action_short']} na esfera ligada a {area}."
        )
    if nature == 'harmonic':
        return (
            f"{meta['name']} em {aspect['label'].lower()} ao {angle_key} relocado facilita "
            f"{meta['action_short']}, reforçando a intenção de {goal_short.lower()}."
        )
    return (
        f"{meta['name']} em {aspect['label'].lower()} ao {angle_key} relocado abre "
        f"um ciclo marcante de {meta['action_short']} neste destino."
    )


def _build_client_aspect_text(meta, angle_key, nature):
    area_by_angle = {
        'ASC': 'sua vitalidade e postura pessoal',
        'DSC': 'seus encontros e parcerias',
        'MC': 'sua carreira e projetos visíveis',
        'IC': 'sua sensação de lar, moradia e base emocional',
    }
    area = area_by_angle.get(angle_key, 'sua experiência local')
    if nature == 'tense':
        return f"Período mais exigente para {area}: {meta['client_tone']}"
    if nature == 'harmonic':
        return f"Impulso positivo para {area}: {meta['client_tone']}"
    return f"Ponto de virada relevante em {area}: {meta['client_tone']}"


def _build_verdict(angle_hits, slow_houses, iso_date, goal_short):
    month_label = format_month_year(iso_date)
    tense_goal_hits = [
        h for h in angle_hits
        if h['nature'] == 'tense' and (h['hits_goal_axis'] or h['is_outer'])
    ]
    harmonic_goal_hits = [
        h for h in angle_hits
        if (h['nature'] == 'harmonic' or (h['planet_key'] == 'jupiter' and h['nature'] == 'portal'))
        and (h['hits_goal_axis'] or h['is_outer'])
    ]
    slow_in_goal = [s for s in slow_houses if s['is_goal_house']]
    tense_in_goal = any(s['planet_key'] in ('saturn', 'uranus', 'pluto') for s in slow_in_goal)
    jupiter_in_goal = any(s['planet_key'] == 'jupiter' for s in slow_in_goal)

    if tense_goal_hits and any(h['is_outer'] and h['hits_goal_axis'] for h in tense_goal_hits):
        return {
            'status': 'caution',
            'pill_label': 'Atenção',
            'headline': f'Bom potencial natal, mas o céu local pede atenção em {month_label}',
            'summary': (
                f'Há ativação tensa direta no eixo do objetivo ({goal_short}). Vale testar uma janela '
                'posterior ou direcionar a ida para revisão e planejamento, não para decisões definitivas sob pressa.'
            ),
            'client_headline': 'Momento de atenção e planejamento',
            'client_summary': (
                f'O local continua alinhado ao seu perfil natal para {goal_short.lower()}, mas há aspectos '
                'tensos neste período que pedem passos mais graduais antes de assumir compromissos definitivos.'
            ),
        }
    if harmonic_goal_hits or jupiter_in_goal:
        return {
            'status': 'harmonic',
            'pill_label': 'Favorável',
            'headline': f'Céu local apoia o objetivo de {goal_short} em {month_label}',
            'summary': (
                'Os trânsitos na carta relocada somam fluidez e expansão ao potencial natal do local, '
                'sem bloqueios pesados nos ângulos principais.'
            ),
            'client_headline': 'Momento favorável para este objetivo',
            'client_summary': (
                f'Há aspectos positivos no céu local que fortalecem o potencial natural deste local para '
                f'{goal_short.lower()}, trazendo mais abertura prática e leveza para avançar.'
            ),
        }
    if tense_in_goal or any(h['nature'] in ('tense', 'portal') for h in angle_hits):
        return {
            'status': 'caution',
            'pill_label': 'Atenção',
            'headline': f'Aspectos exigentes pedem atenção em {month_label}',
            'summary': (
                'Há trânsitos mais intensos ou exigentes atuando sobre os ângulos ou a casa do objetivo — '
                'vale planejar com calma, alinhar expectativas e dar espaço para ajustes.'
            ),
            'client_headline': 'Momento de atenção e ajustes',
            'client_summary': (
                'Há aspectos mais exigentes ativos neste período. O local segue alinhado ao seu mapa, '
                'mas pede planejamento consciente e paciência para ajustes.'
            ),
        }
    return {
        'status': 'neutral',
        'pill_label': 'Neutro',
        'headline': f'Céu neutro e sem aspectos marcantes em {month_label}',
        'summary': (
            'Nenhum trânsito positivo ou tenso pressiona os pontos principais nesta data; a experiência '
            'tende a refletir de forma limpa a energia natural do mapa relocado.'
        ),
        'client_headline': 'Momento neutro',
        'client_summary': (
            'Sem aspectos marcantes (nem positivos nem tensos) nos pontos principais deste local neste '
            'período — você vive a energia natural do lugar sem pressões extras.'
        ),
    }


def _midpoint_longitude(start_lon, end_lon):
    span = (float(end_lon) - float(start_lon)) % 360.0
    return (float(start_lon) + span / 2.0) % 360.0


def build_relocated_biwheel_svg(
    city_name,
    cusps,
    angles,
    natal_points,
    sky,
    angle_hits,
    *,
    goal_house=10,
    goal_angle='MC',
    verdict_status='harmonic',
    iso_date='',
    include_fast=True,
    excluded_transit_ids=None,
    compact=False,
):
    """Gera Bi-Wheel SVG da carta relocada (Placidus real) com anel zodiacal colorido e casas destacadas."""
    if not cusps or len(cusps) != 12 or not angles:
        return ''

    excluded_set = set(excluded_transit_ids or [])
    size = 220 if compact else 380
    scale = size / 380.0
    cx = size / 2.0
    cy = size / 2.0

    r_zodiac_out = 174.0 * scale
    r_zodiac_in = 146.0 * scale
    r_zodiac_mid = 160.0 * scale
    r_transit_ring = 127.0 * scale
    r_mid_sep = 110.0 * scale
    r_natal_ring = 94.0 * scale
    r_house_num = 66.0 * scale
    r_core = 54.0 * scale

    asc_lon = float(angles['ASC']) % 360.0

    def pt(radius, lon):
        rel = (float(lon) - asc_lon) % 360.0
        screen_deg = 180.0 + rel
        rad = math.radians(screen_deg)
        return cx + radius * math.cos(rad), cy - radius * math.sin(rad)

    def wedge_path(start_lon, end_lon, r_in, r_out):
        span = (float(end_lon) - float(start_lon)) % 360.0
        large_arc = 1 if span > 180.0 else 0
        x1, y1 = pt(r_in, start_lon)
        x2, y2 = pt(r_out, start_lon)
        x3, y3 = pt(r_out, end_lon)
        x4, y4 = pt(r_in, end_lon)
        return (
            f'M {x1:.1f} {y1:.1f} '
            f'L {x2:.1f} {y2:.1f} '
            f'A {r_out:.1f} {r_out:.1f} 0 {large_arc} 0 {x3:.1f} {y3:.1f} '
            f'L {x4:.1f} {y4:.1f} '
            f'A {r_in:.1f} {r_in:.1f} 0 {large_arc} 1 {x1:.1f} {y1:.1f} Z'
        )

    active_hits = [h for h in angle_hits if h['id'] not in excluded_set]
    selected_hit = active_hits[0] if active_hits else (angle_hits[0] if angle_hits else None)

    transit_house_num = None
    natal_house_num = None
    selected_natal_key = None
    if selected_hit:
        transit_house_num = house_for_longitude(selected_hit['planet_lon'], cusps)
        natal_cross = selected_hit.get('natal_aspects') or []
        if natal_cross:
            selected_natal_key = natal_cross[0]['natal_key']
            natal_pt = (natal_points or {}).get(selected_natal_key)
            if natal_pt and natal_pt.get('longitude') is not None:
                natal_house_num = house_for_longitude(float(natal_pt['longitude']) % 360.0, cusps)
    if natal_house_num is None and transit_house_num is None:
        transit_house_num = int(goal_house)

    parts = [
        f'<svg class="biwheel-svg" viewBox="0 0 {size} {size}" role="img" '
        f'aria-label="Mapa relocado de {escape(city_name)} com trânsitos de {escape(format_date_br(iso_date))}">',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_zodiac_in:.1f}" fill="#f7faf8" stroke="#c7d5cf" stroke-width="1.2"/>',
    ]

    # Casas pintadas: Verde = casa do trânsito, Dourado = casa do planeta natal
    for idx in range(12):
        h_num = idx + 1
        start_lon = float(cusps[idx]) % 360.0
        end_lon = float(cusps[(idx + 1) % 12]) % 360.0
        if transit_house_num == h_num:
            parts.append(
                f'<path d="{wedge_path(start_lon, end_lon, r_core, r_zodiac_in)}" '
                f'fill="#cce5d9" fill-opacity="0.78"/>'
            )
        elif natal_house_num == h_num:
            parts.append(
                f'<path d="{wedge_path(start_lon, end_lon, r_core, r_zodiac_in)}" '
                f'fill="#f6e6c2" fill-opacity="0.72"/>'
            )

    # Anel externo colorido por elemento com símbolos dos signos (padrão transits.js)
    sign_font = '9.5' if compact else '14'
    for idx, sign in enumerate(SIGNS_META):
        start_lon = idx * 30.0
        end_lon = start_lon + 30.0
        col = ELEMENT_COLORS[sign['element']]
        lx, ly = pt(r_zodiac_mid, start_lon + 15.0)
        parts.append('<g>')
        parts.append(f'<title>{escape(sign["name"])}</title>')
        parts.append(
            f'<path d="{wedge_path(start_lon, end_lon, r_zodiac_in, r_zodiac_out)}" '
            f'fill="{col["fill"]}" stroke="#ffffff" stroke-width="{1.0 if compact else 1.3}"/>'
        )
        parts.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" dominant-baseline="central" '
            f'font-size="{sign_font}" font-weight="600" fill="{col["stroke"]}">{sign["glyph"]}</text>'
        )
        parts.append('</g>')

    # Anéis estruturais
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_zodiac_out:.1f}" fill="none" stroke="#183e33" stroke-width="1.4"/>'
    )
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_zodiac_in:.1f}" fill="none" stroke="#ffffff" stroke-width="1.2"/>'
    )
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_mid_sep:.1f}" fill="none" stroke="#c69a45" '
        f'stroke-width="1.1" stroke-dasharray="3 3"/>'
    )
    parts.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_core:.1f}" fill="#ffffff" stroke="#c7d5cf" stroke-width="1.2"/>'
    )

    # Cúspides das 12 casas relocadas + números
    for idx in range(12):
        h_num = idx + 1
        cusp_lon = float(cusps[idx]) % 360.0
        next_cusp = float(cusps[(idx + 1) % 12]) % 360.0
        is_angular = idx in (0, 3, 6, 9)
        x_in, y_in = pt(r_core, cusp_lon)
        x_out, y_out = pt(r_zodiac_in, cusp_lon)
        parts.append(
            f'<line x1="{x_in:.1f}" y1="{y_in:.1f}" x2="{x_out:.1f}" y2="{y_out:.1f}" '
            f'stroke="{"#183e33" if is_angular else "#cad8d1"}" '
            f'stroke-width="{"1.5" if is_angular else "1"}"/>'
        )
        if not compact:
            mid_lon = _midpoint_longitude(cusp_lon, next_cusp)
            nx, ny = pt(r_house_num, mid_lon)
            is_t = transit_house_num == h_num
            is_n = natal_house_num == h_num
            num_fill = '#183e33' if is_t else ('#82550b' if is_n else '#5e7870')
            num_weight = '700' if (is_t or is_n) else '500'
            parts.append(
                f'<text x="{nx:.1f}" y="{ny:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="12" font-weight="{num_weight}" fill="{num_fill}">{h_num}</text>'
            )

    # Cordas de aspecto
    for hit in angle_hits:
        is_excluded = hit['id'] in excluded_set
        if compact and is_excluded:
            continue
        is_sel = bool(selected_hit and selected_hit['id'] == hit['id'])
        x1, y1 = pt(r_transit_ring, hit['planet_lon'])
        x2, y2 = pt(r_zodiac_in, hit['angle_lon'])
        color = '#a8322a' if hit['nature'] == 'tense' else ('#205c96' if hit['nature'] == 'portal' else '#1b6644')
        stroke_w = '2.4' if is_sel else '1.1'
        opacity = '0.2' if is_excluded else ('0.92' if is_sel else '0.32')
        dash = ' stroke-dasharray="4 3"' if hit['nature'] == 'tense' else ''
        parts.append(
            f'<line class="wheel-aspect-chord" data-chord-id="{escape(hit["id"])}" '
            f'data-chord-planet="{escape(hit["planet_key"])}" '
            f'x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{color}" stroke-width="{stroke_w}" stroke-opacity="{opacity}"{dash}/>'
        )

    # Planetas natais no anel interno
    if not compact and natal_points:
        for key, label, glyph in NATAL_WHEEL_BODIES:
            point = natal_points.get(key)
            if not point or point.get('longitude') is None:
                continue
            lon = float(point['longitude']) % 360.0
            is_target = selected_natal_key == key
            px, py = pt(r_natal_ring, lon)
            retro_suffix = ' ℞' if point.get('retrograde') else ''
            parts.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{12 if is_target else 9}" '
                f'fill="{"#183e33" if is_target else "#edf3ef"}" stroke="#183e33" '
                f'stroke-width="{2 if is_target else 1.1}"/>'
            )
            parts.append(
                f'<text x="{px:.1f}" y="{py:.1f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="11" font-weight="700" fill="{"#ffffff" if is_target else "#172e2b"}">'
                f'<title>{escape(label)} natal · {escape(format_degree_pt(lon))}{retro_suffix}</title>'
                f'{glyph}</text>'
            )

    # Planetas em trânsito no anel externo
    transit_keys = list(OUTER_PLANETS)
    if include_fast:
        transit_keys.extend(FAST_PLANETS)
    for key in transit_keys:
        if key not in sky:
            continue
        lon = float(sky[key]['longitude']) % 360.0
        retro = bool(sky[key].get('retrograde'))
        meta = PLANET_META[key]
        is_sel = bool(selected_hit and selected_hit['planet_key'] == key)
        px, py = pt(r_transit_ring, lon)
        node_r = (7.5 if compact else (12.5 if is_sel else 10.0))
        font_sz = '9' if compact else '12'
        retro_title = ' ℞' if retro else ''
        data_attr = '' if compact else f' data-wheel-planet="{key}"'
        parts.append(f'<g class="wheel-transit-node"{data_attr}>')
        parts.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{node_r:.1f}" '
            f'fill="{"#b77b18" if is_sel else "#fbf4e4"}" stroke="#b77b18" '
            f'stroke-width="{2 if is_sel else 1.2}"/>'
        )
        parts.append(
            f'<text x="{px:.1f}" y="{py:.1f}" text-anchor="middle" dominant-baseline="central" '
            f'font-size="{font_sz}" font-weight="700" fill="{"#ffffff" if is_sel else "#7e5109"}">'
            f'<title>{escape(meta["name"])} em trânsito · {escape(format_degree_pt(lon))}{retro_title}</title>'
            f'{meta["glyph"]}</text>'
        )
        parts.append('</g>')

    # Miolo central
    center_line1 = f'Casa {transit_house_num}' if transit_house_num else f'Casa {goal_house}'
    if transit_house_num and natal_house_num and transit_house_num != natal_house_num:
        center_line1 = f'Casa {transit_house_num} → {natal_house_num}'
    center_line2 = format_month_year(iso_date)
    parts.append(
        f'<text x="{cx:.1f}" y="{cy - (4.0 if compact else 6.0):.1f}" text-anchor="middle" '
        f'font-size="{"8.5" if compact else "12"}" font-weight="700" font-family="Georgia, serif" fill="#183e33">'
        f'{escape(center_line1)}</text>'
    )
    parts.append(
        f'<text x="{cx:.1f}" y="{cy + (9.0 if compact else 11.0):.1f}" text-anchor="middle" '
        f'font-size="{"8" if compact else "11.5"}" fill="#506a64">{escape(center_line2)}</text>'
    )

    parts.append('</svg>')
    return ''.join(parts)


def evaluate_city_relocated_transits(
    chart,
    location,
    target_date,
    ephemeris_path,
    *,
    include_fast=True,
    curated_city=None,
    transit_curation=None,
    astro_data=None,
    swiss=None,
    sky=None,
    relocated_chart=None,
    compact_svg=False,
    include_svg=True,
):
    """Calcula trânsitos reais sobre o mapa relocado de uma cidade para uma data."""
    if chart.get('uncertainty') or not chart.get('utc'):
        raise ValueError('Trânsitos sobre mapas relocados exigem horário exato de nascimento.')

    resolved_date = parse_transit_date(target_date, default_today=False)
    iso_date = resolved_date.isoformat()

    cur = curated_city if isinstance(curated_city, dict) else {}
    goal_id = cur.get('goal') or 'carreira'
    goal_info = GOALS_BY_ID.get(goal_id) or GOALS_BY_ID['carreira']
    horizon_id = cur.get('horizon') or 'moradia'
    horizon_info = HORIZONS.get(horizon_id) or HORIZONS['moradia']
    goal_house, goal_angle = _goal_house_and_angle(goal_id)

    t_cur = transit_curation if isinstance(transit_curation, dict) else {}
    excluded_ids = list(dict.fromkeys(str(item).strip() for item in (t_cur.get('excluded_transit_ids') or []) if str(item).strip()))
    excluded_set = set(excluded_ids)

    city_label = location['name']
    if location.get('region'):
        city_label = f"{location['name']}, {location['region']}"

    rel_chart = relocated_chart or calculate_relocated_chart(
        chart,
        location,
        ephemeris_path,
        astro_data=astro_data,
        swiss=swiss,
        include_svg=False,
    )

    body_glyphs = {key: glyph for key, _, glyph in NATAL_WHEEL_BODIES}
    body_glyphs['chiron'] = '⚷'
    body_glyphs['north_node'] = '☊'
    body_glyphs['mean_node'] = '☊'
    body_glyphs['true_node'] = '☊'

    nearest_lines = rel_chart.get('nearest_lines') or []
    natal_lines = [
        (
            f"{body_glyphs[item['body']]} {human_line_label(item['body'], item['angle'])} ({item['distance_km']:.0f} km)"
            if item.get('body') in body_glyphs
            else f"{human_line_label(item['body'], item['angle'])} ({item['distance_km']:.0f} km)"
        )
        for item in nearest_lines[:2]
    ]
    if nearest_lines:
        primary_profile = profile_for_line(nearest_lines[0]['body'], nearest_lines[0]['angle'])
    else:
        primary_profile = ENERGY_PROFILES['fluxo']

    profile_tone = {
        'fluxo': 'harmonic',
        'construcao': 'portal',
        'transformacao': 'portal',
    }.get(primary_profile['id'], 'harmonic')

    if sky is None:
        sky = calculate_sky_positions(
            resolved_date,
            ephemeris_path,
            include_fast=include_fast,
            swiss=swiss,
        )

    lat = float(location['latitude'])
    cusps = rel_chart['chart'].get('houses')
    houses_available = bool(
        abs(lat) < POLAR_LATITUDE_LIMIT
        and cusps
        and len(cusps) == 12
    )

    if not houses_available:
        verdict = {
            'status': 'unavailable',
            'pill_label': 'Casas indisponíveis',
            'headline': f'Casas Placidus indisponíveis na latitude de {location["name"]}',
            'summary': (
                'Cidades dentro do círculo polar (|lat| ≥ 66,5°) não possuem cúspides Placidus '
                'definidas no Swiss Ephemeris. Avalie apenas as linhas astrocartográficas para este destino.'
            ),
            'client_headline': 'Leitura de casas indisponível nesta latitude',
            'client_summary': (
                'Por estar em latitude polar extrema, este destino não possui divisão de casas '
                'Placidus para leitura de trânsitos angulares.'
            ),
        }
        return {
            'location_id': location['id'],
            'location': location,
            'city_label': city_label,
            'country': location.get('country') or '',
            'goal_id': goal_id,
            'goal_label': goal_info['label'],
            'goal_short': goal_info['short_label'],
            'goal_house': goal_house,
            'goal_angle': goal_angle,
            'horizon_id': horizon_id,
            'horizon_label': horizon_info['label'],
            'horizon_short': horizon_info['short_label'],
            'natal_note': str(cur.get('note') or ''),
            'natal_lines': natal_lines,
            'natal_profile': primary_profile['label'],
            'natal_profile_id': primary_profile['id'],
            'natal_profile_tone': profile_tone,
            'iso_date': iso_date,
            'date_br': format_date_br(iso_date),
            'month_year': format_month_year(iso_date),
            'use_custom_date': bool(t_cur.get('use_custom_date', False)),
            'custom_date': str(t_cur.get('custom_date') or iso_date),
            'include_in_client': bool(t_cur.get('include_in_client', False)),
            'excluded_transit_ids': excluded_ids,
            'timing_note': str(t_cur.get('timing_note') or ''),
            'houses_available': False,
            'cusps': [],
            'natal_points': [],
            'sky_points': [],
            'angles': {},
            'angles_formatted': {},
            'angles_compact': {},
            'angle_hits': [],
            'included_angle_hits': [],
            'slow_houses': [],
            'verdict': verdict,
            'biwheel_svg': '',
        }

    asc_lon = float(cusps[0]) % 360.0
    dsc_lon = (asc_lon + 180.0) % 360.0
    mc_lon = float(cusps[9]) % 360.0
    ic_lon = (mc_lon + 180.0) % 360.0
    angles = {
        'ASC': asc_lon,
        'DSC': dsc_lon,
        'MC': mc_lon,
        'IC': ic_lon,
    }
    angles_formatted = {k: format_degree_pt(v) for k, v in angles.items()}
    angles_compact = {k: format_degree_compact(v) for k, v in angles.items()}

    angle_entries = (
        {'key': 'ASC', 'label': 'Ascendente relocado (Casa 1)', 'short': 'ASC', 'lon': asc_lon, 'house_label': 'Casa 1 (Identidade)'},
        {'key': 'DSC', 'label': 'Descendente relocado (Casa 7)', 'short': 'DSC', 'lon': dsc_lon, 'house_label': 'Casa 7 (Relações)'},
        {'key': 'MC', 'label': 'Meio do Céu relocado (Casa 10)', 'short': 'MC', 'lon': mc_lon, 'house_label': 'Casa 10 (Carreira)'},
        {'key': 'IC', 'label': 'Fundo do Céu relocado (Casa 4)', 'short': 'IC', 'lon': ic_lon, 'house_label': 'Casa 4 (Lar)'},
    )

    planet_keys = list(OUTER_PLANETS)
    if include_fast:
        planet_keys.extend(FAST_PLANETS)

    natal_points = chart.get('points') or {}
    best_by_axis = {}
    for p_key in planet_keys:
        if p_key not in sky:
            continue
        p_info = sky[p_key]
        p_lon = float(p_info['longitude']) % 360.0
        p_retro = bool(p_info.get('retrograde'))
        meta = PLANET_META[p_key]
        natal_aspects = None

        for ang in angle_entries:
            for asp in ASPECTS:
                max_orb = asp['orb_outer'] if meta['is_outer'] else asp['orb_fast']
                sep = _shortest_angle_diff(p_lon, ang['lon'])
                orb = abs(sep - asp['angle'])
                if orb > max_orb:
                    continue

                if natal_aspects is None:
                    natal_aspects = _find_natal_cross_aspects(p_lon, meta, natal_points)

                axis_group = 'HORIZON' if ang['key'] in ('ASC', 'DSC') else 'MERIDIAN'
                axis_map_key = (p_key, axis_group)

                hits_goal_axis = ang['key'] == goal_angle

                if asp['id'] == 'conjunction':
                    effective_nature = meta['tone']
                else:
                    effective_nature = asp['nature']

                priority_score = (
                    asp['priority']
                    + (25 if ang['key'] == goal_angle else 0)
                    - orb
                )

                hit_id = f'{p_key}_{asp["id"]}_{ang["key"]}'
                candidate = {
                    'id': hit_id,
                    'planet_key': p_key,
                    'planet_name': meta['name'],
                    'planet_glyph': meta['glyph'],
                    'retrograde': p_retro,
                    'is_outer': meta['is_outer'],
                    'planet_lon': p_lon,
                    'planet_formatted': format_degree_pt(p_lon) + (' ℞' if p_retro else ''),
                    'aspect_id': asp['id'],
                    'aspect_label': asp['label'],
                    'aspect_glyph': asp['glyph'],
                    'nature': effective_nature,
                    'angle_key': ang['key'],
                    'angle_label': ang['label'],
                    'angle_short': ang['short'],
                    'angle_lon': ang['lon'],
                    'orb': round(orb, 1),
                    'orb_br': f'{orb:.1f}'.replace('.', ','),
                    'hits_goal_axis': hits_goal_axis,
                    'natal_aspects': natal_aspects,
                    'window_hint': meta['window_hint'],
                    'studio_summary': _build_studio_aspect_text(
                        meta,
                        asp,
                        ang['key'],
                        goal_info['short_label'],
                        effective_nature,
                    ),
                    'client_title': f"{meta['name']} ativa {ang['house_label']}",
                    'client_summary': _build_client_aspect_text(meta, ang['key'], effective_nature),
                    'excluded': hit_id in excluded_set,
                    '_priority': priority_score,
                }

                prev = best_by_axis.get(axis_map_key)
                if prev is None or candidate['_priority'] > prev['_priority']:
                    best_by_axis[axis_map_key] = candidate

    angle_hits = list(best_by_axis.values())
    angle_hits.sort(
        key=lambda item: (
            not item['hits_goal_axis'],
            not item['is_outer'],
            item['orb'],
            item['planet_key'],
        )
    )
    for item in angle_hits:
        item.pop('_priority', None)

    included_angle_hits = [item for item in angle_hits if not item['excluded']]

    slow_houses = []
    for p_key in OUTER_PLANETS:
        if p_key not in sky:
            continue
        p_info = sky[p_key]
        p_lon = float(p_info['longitude']) % 360.0
        p_retro = bool(p_info.get('retrograde'))
        meta = PLANET_META[p_key]
        house_num = house_for_longitude(p_lon, cusps) or 1
        topic = HOUSE_TOPICS[house_num]
        is_goal_house = house_num == goal_house
        is_opposite_goal = ((house_num - 1 + 6) % 12) + 1 == goal_house
        slow_houses.append({
            'planet_key': p_key,
            'planet_name': meta['name'],
            'planet_glyph': meta['glyph'],
            'retrograde': p_retro,
            'tone': meta['tone'],
            'lon': p_lon,
            'formatted': format_degree_compact(p_lon) + (' ℞' if p_retro else ''),
            'house': house_num,
            'house_short': topic['short'],
            'house_area': topic['area'],
            'is_goal_house': is_goal_house,
            'is_opposite_goal': is_opposite_goal,
            'action_short': meta['action_short'],
        })

    verdict = _build_verdict(angle_hits, slow_houses, iso_date, goal_info['short_label'])

    biwheel_svg = ''
    if include_svg:
        biwheel_svg = build_relocated_biwheel_svg(
            city_label,
            cusps,
            angles,
            chart.get('points') or {},
            sky,
            angle_hits,
            goal_house=goal_house,
            goal_angle=goal_angle,
            verdict_status=verdict['status'],
            iso_date=iso_date,
            include_fast=include_fast,
            excluded_transit_ids=excluded_ids,
            compact=compact_svg,
        )

    natal_points_list = []
    for n_key, n_name, n_glyph in NATAL_WHEEL_BODIES:
        point = natal_points.get(n_key)
        if not point or point.get('longitude') is None:
            continue
        n_lon = float(point['longitude']) % 360.0
        natal_points_list.append({
            'key': n_key,
            'name': n_name,
            'glyph': n_glyph,
            'longitude': n_lon,
            'retrograde': bool(point.get('retrograde')),
            'house_num': house_for_longitude(n_lon, cusps) or 1,
            'sign_formatted': format_degree_pt(n_lon),
        })

    sky_points_list = []
    for p_key in planet_keys:
        if p_key not in sky:
            continue
        p_info = sky[p_key]
        p_lon = float(p_info['longitude']) % 360.0
        p_retro = bool(p_info.get('retrograde'))
        meta = PLANET_META[p_key]
        sky_points_list.append({
            'key': p_key,
            'name': meta['name'],
            'glyph': meta['glyph'],
            'longitude': p_lon,
            'retrograde': p_retro,
            'is_outer': meta['is_outer'],
            'house_num': house_for_longitude(p_lon, cusps) or 1,
            'sign_formatted': format_degree_pt(p_lon),
        })

    return {
        'location_id': location['id'],
        'location': location,
        'city_label': city_label,
        'country': location.get('country') or '',
        'goal_id': goal_id,
        'goal_label': goal_info['label'],
        'goal_short': goal_info['short_label'],
        'goal_house': goal_house,
        'goal_angle': goal_angle,
        'horizon_id': horizon_id,
        'horizon_label': horizon_info['label'],
        'horizon_short': horizon_info['short_label'],
        'natal_note': str(cur.get('note') or ''),
        'natal_lines': natal_lines,
        'natal_profile': primary_profile['label'],
        'natal_profile_id': primary_profile['id'],
        'natal_profile_tone': profile_tone,
        'iso_date': iso_date,
        'date_br': format_date_br(iso_date),
        'month_year': format_month_year(iso_date),
        'use_custom_date': bool(t_cur.get('use_custom_date', False)),
        'custom_date': str(t_cur.get('custom_date') or iso_date),
        'include_in_client': bool(t_cur.get('include_in_client', False)),
        'excluded_transit_ids': excluded_ids,
        'timing_note': str(t_cur.get('timing_note') or ''),
        'houses_available': True,
        'cusps': [float(c) % 360.0 for c in cusps],
        'natal_points': natal_points_list,
        'sky_points': sky_points_list,
        'angles': angles,
        'angles_formatted': angles_formatted,
        'angles_compact': angles_compact,
        'angle_hits': angle_hits,
        'included_angle_hits': included_angle_hits,
        'slow_houses': slow_houses,
        'verdict': verdict,
        'biwheel_svg': biwheel_svg,
    }


def _serialize_sky_strip(sky, *, include_fast=True):
    keys = list(OUTER_PLANETS)
    if include_fast:
        keys.extend(FAST_PLANETS)
    items = []
    for key in keys:
        if key not in sky:
            continue
        p = sky[key]
        items.append({
            'key': key,
            'name': p['name'],
            'glyph': p['glyph'],
            'longitude': p['longitude'],
            'formatted_compact': format_degree_compact(p['longitude']) + (' ℞' if p.get('retrograde') else ''),
            'retrograde': bool(p.get('retrograde')),
            'is_outer': bool(p.get('is_outer')),
        })
    return items


def evaluate_relocated_transits(
    chart,
    relocated_locations,
    ephemeris_path,
    *,
    curated_by_id=None,
    transit_state=None,
    astro_data=None,
    swiss=None,
    include_svg=True,
    compact_svg=False,
    only_client_visible=False,
    relocated_charts_by_id=None,
):
    """Avalia trânsitos para todas as cidades relocadas (com cache de efemérides por data)."""
    if chart.get('uncertainty') or not chart.get('utc'):
        raise ValueError('Trânsitos sobre mapas relocados exigem horário exato de nascimento.')

    loc_ids = [loc['id'] for loc in (relocated_locations or [])]
    normalized = normalize_relocated_transits(transit_state, relocated_ids=loc_ids)
    global_date = normalized['global_date']
    include_fast = normalized['include_fast']

    sky_cache = {}

    def get_sky(iso_d):
        if iso_d not in sky_cache:
            sky_cache[iso_d] = calculate_sky_positions(
                iso_d,
                ephemeris_path,
                include_fast=include_fast,
                swiss=swiss,
            )
        return sky_cache[iso_d]

    global_sky = get_sky(global_date)
    cities_out = []
    cur_map = curated_by_id or {}
    rel_map = relocated_charts_by_id or {}

    for loc in (relocated_locations or []):
        loc_id = loc['id']
        city_cfg = normalized['cities'].get(loc_id, {})
        if only_client_visible and not city_cfg.get('include_in_client'):
            continue
        effective_date = (
            city_cfg['custom_date']
            if city_cfg.get('use_custom_date') and city_cfg.get('custom_date')
            else global_date
        )
        evaluated = evaluate_city_relocated_transits(
            chart,
            loc,
            effective_date,
            ephemeris_path,
            include_fast=include_fast,
            curated_city=cur_map.get(loc_id),
            transit_curation=city_cfg,
            astro_data=astro_data,
            swiss=swiss,
            sky=get_sky(effective_date),
            relocated_chart=rel_map.get(loc_id),
            compact_svg=compact_svg,
            include_svg=include_svg,
        )
        cities_out.append(evaluated)

    active_client_count = sum(
        1 for cfg in normalized['cities'].values() if cfg.get('include_in_client')
    )

    return {
        'global_date': global_date,
        'global_date_br': format_date_br(global_date),
        'global_month_year': format_month_year(global_date),
        'include_fast': include_fast,
        'sky_strip': _serialize_sky_strip(global_sky, include_fast=include_fast),
        'cities': cities_out,
        'active_client_count': active_client_count,
    }
