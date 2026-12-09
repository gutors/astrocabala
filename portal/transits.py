"""Cálculo e interpretação de trânsitos astrológicos com foco nos 5 planetas lentos."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from portal.domain import sign_for_longitude

EPHEMERIS_DIR = Path(__file__).resolve().parent.parent / 'data' / 'ephe'

OUTER_PLANETS = ('jupiter', 'saturn', 'uranus', 'neptune', 'pluto')
FAST_TRIGGER_PLANETS = ('mars', 'venus')

NATAL_TARGETS = (
    'sun',
    'moon',
    'mercury',
    'venus',
    'mars',
    'jupiter',
    'saturn',
    'uranus',
    'neptune',
    'pluto',
    'ascendant',
    'midheaven',
)

PLANET_META = {
    'sun': {'name': 'Sol', 'glyph': '☉'},
    'moon': {'name': 'Lua', 'glyph': '☽'},
    'mercury': {'name': 'Mercúrio', 'glyph': '☿'},
    'venus': {'name': 'Vênus', 'glyph': '♀'},
    'mars': {'name': 'Marte', 'glyph': '♂'},
    'jupiter': {'name': 'Júpiter', 'glyph': '♃', 'duration': '~1 ano por casa'},
    'saturn': {'name': 'Saturno', 'glyph': '♄', 'duration': '~2,5 anos por casa'},
    'uranus': {'name': 'Urano', 'glyph': '♅', 'duration': '~7 anos por casa'},
    'neptune': {'name': 'Netuno', 'glyph': '♆', 'duration': '~14 anos por casa'},
    'pluto': {'name': 'Plutão', 'glyph': '♇', 'duration': '~12 a 30 anos por casa'},
    'ascendant': {'name': 'Ascendente', 'glyph': 'AC'},
    'midheaven': {'name': 'Meio do Céu', 'glyph': 'MC'},
}

SIGN_NAMES_PT = {
    'aries': 'Áries',
    'taurus': 'Touro',
    'gemini': 'Gêmeos',
    'cancer': 'Câncer',
    'leo': 'Leão',
    'virgo': 'Virgem',
    'libra': 'Libra',
    'scorpio': 'Escorpião',
    'sagittarius': 'Sagitário',
    'capricorn': 'Capricórnio',
    'aquarius': 'Aquário',
    'pisces': 'Peixes',
}

TRADITIONAL_SIGN_RULER = {
    'aries': 'mars',
    'taurus': 'venus',
    'gemini': 'mercury',
    'cancer': 'moon',
    'leo': 'sun',
    'virgo': 'mercury',
    'libra': 'venus',
    'scorpio': 'mars',
    'sagittarius': 'jupiter',
    'capricorn': 'saturn',
    'aquarius': 'saturn',
    'pisces': 'jupiter',
}

HOUSE_TOPICS = {
    1: {'short': 'Identidade e postura', 'detail': 'identidade, corpo, energia pessoal e forma de se posicionar'},
    2: {'short': 'Recursos próprios', 'detail': 'dinheiro próprio, estabilidade material e senso de valor'},
    3: {'short': 'Comunicação e estudos', 'detail': 'comunicação, estudos, escrita, rotina local e negociações'},
    4: {'short': 'Lar e raízes', 'detail': 'casa, família, vida privada e base emocional'},
    5: {'short': 'Criação e prazer', 'detail': 'criatividade, projetos autorais, romances, lazer e filhos'},
    6: {'short': 'Rotina e saúde', 'detail': 'trabalho cotidiano, hábitos, organização e saúde física'},
    7: {'short': 'Relações e parcerias', 'detail': 'relacionamentos, casamentos, sócios e acordos a dois'},
    8: {'short': 'Recursos compartilhados', 'detail': 'dinheiro compartilhado, contratos, intimidade e transformações'},
    9: {'short': 'Expansão e viagens', 'detail': 'estudos superiores, viagens, visão de futuro e publicações'},
    10: {'short': 'Carreira e autoridade', 'detail': 'carreira, reputação, metas públicas e responsabilidade'},
    11: {'short': 'Projetos em rede', 'detail': 'grupos, amizades, alianças coletivas e planos de longo prazo'},
    12: {'short': 'Bastidores e mundo interno', 'detail': 'bastidores, descanso, sono, inconsciente e encerramentos'},
}

TRANSIT_PLANET_ACTION = {
    'jupiter': {
        'verb': 'amplia oportunidades, confiança e crescimento em',
        'short_action': 'expansão',
        'practical_harmonic': 'aproveitar convites, avançar em projetos e colocar ideias em circulação.',
        'practical_tense': 'crescer com critério e evitar prometer mais do que consegue sustentar.',
        'practical_portal': 'iniciar um novo ciclo de crescimento com foco claro.',
    },
    'saturn': {
        'verb': 'cobra estrutura, responsabilidade e maturidade em',
        'short_action': 'estruturação',
        'practical_harmonic': 'consolidar acordos, formalizar planos e colher resultados de esforço constante.',
        'practical_tense': 'definir limites claros, cortar excessos e sustentar apenas o que é consistente.',
        'practical_portal': 'assumir um novo patamar de compromisso com método e realismo.',
    },
    'uranus': {
        'verb': 'traz renovação, rupturas e busca por liberdade em',
        'short_action': 'renovação',
        'practical_harmonic': 'testar caminhos novos e modernizar rotinas sem medo de sair do padrão.',
        'practical_tense': 'criar espaço para mudanças conscientes antes que a impaciência gere rupturas bruscas.',
        'practical_portal': 'oxigenar hábitos antigos e abrir espaço para soluções originais.',
    },
    'neptune': {
        'verb': 'traz sensibilidade, dissolução de rigidez e busca de sentido em',
        'short_action': 'sensibilização',
        'practical_harmonic': 'usar intuição e criatividade a favor de escolhas mais alinhadas ao seu propósito.',
        'practical_tense': 'checar fatos antes de fechar acordos e evitar idealizações ou desgaste silencioso.',
        'practical_portal': 'escutar sua intuição mantendo combinados práticos bem definidos.',
    },
    'pluto': {
        'verb': 'promove revisão profunda, cortes e reconstrução em',
        'short_action': 'transformação',
        'practical_harmonic': 'concentrar energia no essencial e fortalecer sua autonomia com firmeza.',
        'practical_tense': 'encarar verdades adiadas, revisar dinâmicas de poder e soltar o que já cumpriu seu papel.',
        'practical_portal': 'reconstruir a base pela raiz com honestidade e foco estratégico.',
    },
    'mars': {
        'verb': 'ativa iniciativa direta, ritmo acelerado e ação prática em',
        'short_action': 'gatilho de ação',
        'practical_harmonic': 'destravar pendências práticas e agir com objetividade nos próximos dias.',
        'practical_tense': 'canalizar a energia em entregas concretas e evitar discussões por impulso.',
        'practical_portal': 'dar o primeiro passo em uma decisão que estava parada.',
    },
    'venus': {
        'verb': 'suaviza trocas, acordos e busca por harmonia em',
        'short_action': 'gatilho afetivo',
        'practical_harmonic': 'favorecer conversas diplomáticas, encontros e pequenos acordos.',
        'practical_tense': 'revisar expectativas e equilibrar prazer com limites realistas.',
        'practical_portal': 'valorizar vínculos e escolhas alinhadas ao que realmente importa.',
    },
}

NATAL_FUNCTION = {
    'sun': 'sua identidade, vitalidade e direção central',
    'moon': 'suas emoções, rotina afetiva e necessidade de segurança',
    'mercury': 'sua mente, comunicação, negociações e decisões',
    'venus': 'seus vínculos, valores pessoais, prazer e finanças',
    'mars': 'sua iniciativa, coragem, energia física e limites',
    'jupiter': 'sua confiança, projetos de expansão e visão de futuro',
    'saturn': 'suas estruturas, disciplina e senso de responsabilidade',
    'uranus': 'sua autonomia, originalidade e desejo de liberdade',
    'neptune': 'sua sensibilidade, intuição e ideais',
    'pluto': 'sua força interior, controle e capacidade de regeneração',
    'ascendant': 'sua postura pessoal, corpo e presença no mundo',
    'midheaven': 'sua vocação, reputação e direção profissional',
}

TRANSIT_ASPECTS = (
    ('conjunction', 0, 'Conjunção', '☌', 'portal', 3.0, 2.0),
    ('sextile', 60, 'Sextil', '⚹', 'harmonic', 2.0, 1.5),
    ('square', 90, 'Quadratura', '□', 'tense', 3.0, 2.0),
    ('trine', 120, 'Trígono', '△', 'harmonic', 3.0, 2.0),
    ('opposition', 180, 'Oposição', '☍', 'tense', 3.0, 2.0),
)

NATURE_LABELS = {
    'tense': 'Tensão',
    'harmonic': 'Fluxo',
    'portal': 'Conjunção',
}


def format_degree(longitude):
    """Formata longitude zodiacal como 'Signo GG°MM′'."""
    sign_id = sign_for_longitude(longitude)
    sign_pt = SIGN_NAMES_PT.get(sign_id, sign_id)
    in_sign = float(longitude) % 30.0
    total_minutes = int(round(in_sign * 60))
    if total_minutes >= 1800:
        total_minutes = 1799
    degrees = total_minutes // 60
    minutes = total_minutes % 60
    return f'{sign_pt} {degrees:02d}°{minutes:02d}′'


def house_for_longitude(longitude, cusps):
    """Retorna a casa natal (1..12) contendo `longitude`, ou None sem cúspides."""
    if not cusps or len(cusps) != 12:
        return None
    lon = float(longitude) % 360.0
    for idx in range(12):
        start = float(cusps[idx]) % 360.0
        end = float(cusps[(idx + 1) % 12]) % 360.0
        if start <= end:
            if start <= lon < end:
                return idx + 1
        elif lon >= start or lon < end:
            return idx + 1
    return 1


def natal_house_rulerships(cusps):
    """Mapeia cada planeta clássico às casas natais cujas cúspides ele rege."""
    rulerships = {}
    if not cusps or len(cusps) != 12:
        return rulerships
    for idx, cusp_lon in enumerate(cusps, start=1):
        sign_id = sign_for_longitude(cusp_lon)
        ruler = TRADITIONAL_SIGN_RULER.get(sign_id)
        if ruler:
            rulerships.setdefault(ruler, []).append(idx)
    return rulerships


def _format_rulership_label(planet_key, rulerships):
    houses = rulerships.get(planet_key)
    if not houses:
        return ''
    if len(houses) == 1:
        return f'Casa {houses[0]}'
    return 'Casas ' + ' e '.join(str(h) for h in houses)


def _angular_separation(lon_a, lon_b):
    return abs((float(lon_a) - float(lon_b) + 180.0) % 360.0 - 180.0)


def _parse_target_date(target_date):
    if target_date is None:
        return datetime.now(timezone.utc).date()
    if isinstance(target_date, datetime):
        return target_date.date()
    if isinstance(target_date, date):
        return target_date
    return datetime.strptime(str(target_date).strip(), '%Y-%m-%d').date()


def calculate_sky_positions(target_date, ephemeris_path=None, *, include_fast=False, swiss=None):
    """Calcula posições geocêntricas tropicais do céu para a data (12h UTC)."""
    resolved_date = _parse_target_date(target_date)
    if swiss is None:
        import swisseph as swiss
    ephe = Path(ephemeris_path) if ephemeris_path else EPHEMERIS_DIR
    swiss.set_ephe_path(str(ephe))
    julian_day = swiss.julday(resolved_date.year, resolved_date.month, resolved_date.day, 12.0)

    planet_keys = list(OUTER_PLANETS)
    if include_fast:
        planet_keys.extend(FAST_TRIGGER_PLANETS)

    sky = {}
    for key in planet_keys:
        body_const = getattr(swiss, key.upper())
        values, _, _ = swiss.calc_ut(julian_day, body_const, swiss.FLG_SWIEPH | swiss.FLG_SPEED)
        lon = float(values[0]) % 360.0
        speed = float(values[3])
        sky[key] = {
            'key': key,
            'name': PLANET_META[key]['name'],
            'glyph': PLANET_META[key]['glyph'],
            'longitude': lon,
            'sign': sign_for_longitude(lon),
            'sign_formatted': format_degree(lon),
            'speed': speed,
            'retrograde': speed < 0,
            'is_outer': key in OUTER_PLANETS,
        }
    return sky


def _estimate_peak_and_window(
    transit_key,
    natal_lon,
    aspect_angle,
    max_orb,
    base_date,
    ephemeris_path,
    *,
    is_outer=True,
    swiss=None,
):
    """Estima data do pico exato e janela ativa do aspecto em torno de base_date."""
    if swiss is None:
        import swisseph as swiss
    ephe = Path(ephemeris_path) if ephemeris_path else EPHEMERIS_DIR
    swiss.set_ephe_path(str(ephe))
    body_const = getattr(swiss, transit_key.upper())

    step_days = 5 if is_outer else 1
    span_days = 150 if is_outer else 18

    def orb_at(day_offset):
        d = base_date + timedelta(days=day_offset)
        jd = swiss.julday(d.year, d.month, d.day, 12.0)
        values, _, _ = swiss.calc_ut(jd, body_const, swiss.FLG_SWIEPH)
        return abs(_angular_separation(values[0], natal_lon) - aspect_angle)

    today_orb = orb_at(0)
    tomorrow_orb = orb_at(1)
    if today_orb <= 0.25:
        phase = 'Exato'
    elif tomorrow_orb < today_orb:
        phase = 'Aplicativo'
    else:
        phase = 'Separativo'

    best_offset = 0
    best_orb = today_orb
    active_offsets = [0]

    for direction in (-1, 1):
        offset = direction * step_days
        while abs(offset) <= span_days:
            current_orb = orb_at(offset)
            if current_orb <= max_orb + 0.15:
                active_offsets.append(offset)
                if current_orb < best_orb:
                    best_orb = current_orb
                    best_offset = offset
                offset += direction * step_days
            else:
                break

    # Refinar pico dia a dia em torno de best_offset
    if step_days > 1:
        for fine in range(best_offset - step_days, best_offset + step_days + 1):
            fine_orb = orb_at(fine)
            if fine_orb < best_orb:
                best_orb = fine_orb
                best_offset = fine

    start_date = base_date + timedelta(days=min(active_offsets))
    end_date = base_date + timedelta(days=max(active_offsets))
    peak_date = base_date + timedelta(days=best_offset)

    months_short = ('Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez')
    if is_outer:
        window_label = (
            f'{months_short[start_date.month - 1]} {start_date.year} – '
            f'{months_short[end_date.month - 1]} {end_date.year}'
        )
    else:
        window_label = (
            f'{start_date.day:02d} {months_short[start_date.month - 1]} – '
            f'{end_date.day:02d} {months_short[end_date.month - 1]} {end_date.year}'
        )

    return {
        'phase': phase,
        'peak_date_iso': peak_date.isoformat(),
        'peak_date_label': peak_date.strftime('%d/%m/%Y'),
        'start_date_iso': start_date.isoformat(),
        'end_date_iso': end_date.isoformat(),
        'window_label': window_label,
    }


def _build_two_house_copy(transit_key, transit_house, aspect_name, nature, natal_key, natal_house):
    """Gera leitura direta e sucinta unindo planeta transitante + casa transitada + planeta/casa natal."""
    t_name = PLANET_META[transit_key]['name']
    n_name = PLANET_META[natal_key]['name']
    t_action = TRANSIT_PLANET_ACTION[transit_key]
    n_func = NATAL_FUNCTION[natal_key]

    t_house_info = HOUSE_TOPICS.get(transit_house)
    n_house_info = HOUSE_TOPICS.get(natal_house)

    if t_house_info:
        headline = f'{t_name} na Casa {transit_house} · {t_action["short_action"].capitalize()} em {t_house_info["short"].lower()}'
        first_sentence = f'{t_name} na Casa {transit_house} {t_action["verb"]} {t_house_info["detail"]}.'
    else:
        headline = f'{t_name} {aspect_name.lower()} {n_name} natal'
        first_sentence = f'{t_name} em trânsito ativa um ciclo de {t_action["short_action"]}.'

    aspect_bridge = {
        'tense': 'gera fricção e pede ajuste consciente em',
        'harmonic': 'cria fluxo favorável e abre caminho para',
        'portal': 'concentra força direta e intensifica',
    }[nature]

    if n_house_info and transit_house and n_house_info != t_house_info:
        second_sentence = (
            f'A {aspect_name.lower()} com {n_name} natal (Casa {natal_house}) {aspect_bridge} '
            f'{n_func}, repercutindo em {n_house_info["short"].lower()}.'
        )
    elif n_house_info and transit_house and natal_house == transit_house:
        second_sentence = (
            f'Ao formar {aspect_name.lower()} com {n_name} natal dentro da mesma Casa {natal_house}, '
            f'o trânsito {aspect_bridge} {n_func}.'
        )
    else:
        second_sentence = (
            f'A {aspect_name.lower()} com {n_name} natal {aspect_bridge} {n_func}.'
        )

    practical_key = f'practical_{nature}'
    practical_focus = t_action[practical_key][0].upper() + t_action[practical_key][1:]

    return {
        'headline': headline,
        'reading': f'{first_sentence} {second_sentence}',
        'practical_focus': practical_focus,
    }


def build_outer_house_transits(chart, sky_points):
    """Camada 1: posição dos 5 planetas lentos nas casas natais."""
    cusps = chart.get('houses')
    items = []
    for key in OUTER_PLANETS:
        point = sky_points.get(key)
        if not point:
            continue
        house_num = house_for_longitude(point['longitude'], cusps)
        topic = HOUSE_TOPICS.get(house_num)
        action = TRANSIT_PLANET_ACTION[key]
        if topic:
            summary = f'{point["name"]} {action["verb"]} {topic["detail"]}.'
        else:
            summary = f'{point["name"]} em {point["sign_formatted"]} marca um ciclo de {action["short_action"]}.'
        items.append({
            'planet_key': key,
            'name': point['name'],
            'glyph': point['glyph'],
            'sign_formatted': point['sign_formatted'],
            'retrograde': point['retrograde'],
            'longitude': point['longitude'],
            'house_num': house_num,
            'house_short': topic['short'] if topic else 'Sem casas (horário incerto)',
            'duration': PLANET_META[key]['duration'],
            'summary': summary,
        })
    return items


def calculate_transits(chart, target_date=None, ephemeris_path=None, *, include_fast=False, swiss=None):
    """Calcula Camada 1 (5 lentos por casa), Camada 2 (aspectos ativos) e dados da bimandala."""
    resolved_date = _parse_target_date(target_date)
    ephe = Path(ephemeris_path) if ephemeris_path else EPHEMERIS_DIR
    sky_points = calculate_sky_positions(
        resolved_date,
        ephe,
        include_fast=include_fast,
        swiss=swiss,
    )
    cusps = chart.get('houses')
    rulerships = natal_house_rulerships(cusps)
    natal_points_raw = chart.get('points', {})

    outer_houses = build_outer_house_transits(chart, sky_points)

    natal_wheel_points = []
    for key in NATAL_TARGETS:
        pdata = natal_points_raw.get(key)
        if not pdata or pdata.get('longitude') is None:
            continue
        lon = float(pdata['longitude']) % 360.0
        house_num = house_for_longitude(lon, cusps)
        natal_wheel_points.append({
            'key': key,
            'name': PLANET_META[key]['name'],
            'glyph': PLANET_META[key]['glyph'],
            'longitude': lon,
            'sign_formatted': format_degree(lon),
            'retrograde': bool(pdata.get('retrograde')),
            'house_num': house_num,
            'rules_label': _format_rulership_label(key, rulerships),
        })

    active_aspects = []
    for t_key, t_data in sky_points.items():
        t_lon = t_data['longitude']
        t_house = house_for_longitude(t_lon, cusps)
        t_topic = HOUSE_TOPICS.get(t_house)

        for n_item in natal_wheel_points:
            n_key = n_item['key']
            n_lon = n_item['longitude']
            n_house = n_item['house_num']
            n_topic = HOUSE_TOPICS.get(n_house)

            separation = _angular_separation(t_lon, n_lon)
            for aspect_key, angle, aspect_label, aspect_glyph, nature, outer_orb, fast_orb in TRANSIT_ASPECTS:
                max_orb = outer_orb if t_data['is_outer'] else fast_orb
                orb = abs(separation - angle)
                if orb <= max_orb:
                    timing = _estimate_peak_and_window(
                        t_key,
                        n_lon,
                        angle,
                        max_orb,
                        resolved_date,
                        ephe,
                        is_outer=t_data['is_outer'],
                        swiss=swiss,
                    )
                    copy = _build_two_house_copy(
                        t_key,
                        t_house,
                        aspect_label,
                        nature,
                        n_key,
                        n_house,
                    )
                    transit_id = f'{t_key}_{aspect_key}_{n_key}'
                    active_aspects.append({
                        'id': transit_id,
                        'is_outer': t_data['is_outer'],
                        'transit_key': t_key,
                        'transit_name': t_data['name'],
                        'transit_glyph': t_data['glyph'],
                        'transit_sign': t_data['sign_formatted'],
                        'transit_retrograde': t_data['retrograde'],
                        'transit_longitude': t_lon,
                        'transit_house_num': t_house,
                        'transit_house_short': t_topic['short'] if t_topic else '',
                        'aspect_key': aspect_key,
                        'aspect_name': aspect_label,
                        'aspect_glyph': aspect_glyph,
                        'nature': nature,
                        'nature_label': NATURE_LABELS[nature] if t_data['is_outer'] else 'Gatilho rápido',
                        'natal_key': n_key,
                        'natal_name': n_item['name'],
                        'natal_glyph': n_item['glyph'],
                        'natal_sign': n_item['sign_formatted'],
                        'natal_longitude': n_lon,
                        'natal_house_num': n_house,
                        'natal_house_short': n_topic['short'] if n_topic else '',
                        'natal_rules_label': n_item['rules_label'],
                        'orb': round(orb, 2),
                        'phase': timing['phase'],
                        'peak_date_iso': timing['peak_date_iso'],
                        'peak_date_label': timing['peak_date_label'],
                        'start_date_iso': timing['start_date_iso'],
                        'end_date_iso': timing['end_date_iso'],
                        'window_label': timing['window_label'],
                        'headline': copy['headline'],
                        'reading': copy['reading'],
                        'practical_focus': copy['practical_focus'],
                    })
                    break

    # Ordenar: lentos primeiro, depois menor orbe
    active_aspects.sort(key=lambda item: (0 if item['is_outer'] else 1, item['orb']))

    return {
        'reference_date_iso': resolved_date.isoformat(),
        'reference_date_label': resolved_date.strftime('%d/%m/%Y'),
        'has_houses': bool(cusps and len(cusps) == 12),
        'cusps': [float(c) % 360.0 for c in cusps] if cusps and len(cusps) == 12 else None,
        'outer_houses': outer_houses,
        'aspects': active_aspects,
        'natal_points': natal_wheel_points,
        'sky_points': list(sky_points.values()),
    }


def build_six_month_timeline(aspects, reference_date_iso):
    """Calcula posições percentuais (0..100%) na janela de 6 meses para a Linha do Tempo do Cliente."""
    base = _parse_target_date(reference_date_iso)
    total_days = 180
    months_short = ('Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez')
    month_labels = []
    for i in range(6):
        d = base + timedelta(days=i * 30)
        month_labels.append(months_short[d.month - 1])

    rows = []
    for item in aspects:
        if not item.get('is_outer'):
            continue
        start_d = _parse_target_date(item['start_date_iso'])
        end_d = _parse_target_date(item['end_date_iso'])
        peak_d = _parse_target_date(item['peak_date_iso'])

        start_offset = max(0, min(total_days, (start_d - base).days))
        end_offset = max(start_offset + 6, min(total_days, (end_d - base).days))
        peak_offset = max(0, min(total_days, (peak_d - base).days))

        start_pct = round((start_offset / total_days) * 100, 1)
        width_pct = max(8.0, round(((end_offset - start_offset) / total_days) * 100, 1))
        if start_pct + width_pct > 100:
            width_pct = round(100 - start_pct, 1)
        peak_pct = round((peak_offset / total_days) * 100, 1)

        rows.append({
            'id': item['id'],
            'label': (
                f'{item["transit_glyph"]} C{item["transit_house_num"]} → C{item["natal_house_num"]}'
                if item.get('transit_house_num') and item.get('natal_house_num')
                else f'{item["transit_glyph"]} {item["aspect_glyph"]} {item["natal_glyph"]}'
            ),
            'title': item['headline'],
            'nature': item['nature'],
            'window_label': item['window_label'],
            'peak_date_label': item['peak_date_label'],
            'start_pct': start_pct,
            'width_pct': width_pct,
            'peak_pct': peak_pct,
        })

    return {
        'months': month_labels,
        'rows': rows,
    }


def merge_curated_transits(transit_data, draft_data):
    """Mescla os trânsitos calculados com a curadoria salva (fixados p/ cliente, PDF e notas)."""
    draft = draft_data or {}
    pinned_ids = set(draft.get('pinned_ids') or [])
    pdf_ids = set(draft.get('pdf_ids') or [])
    notes_by_id = draft.get('notes') or {}

    for item in transit_data['aspects']:
        tid = item['id']
        item['pinned_client'] = tid in pinned_ids
        item['include_pdf'] = tid in pdf_ids
        item['astrologer_note'] = str(notes_by_id.get(tid) or '').strip()

    transit_data['general_message'] = str(draft.get('general_message') or '').strip()
    return transit_data


def build_ephemeris_track(
    center_date=None,
    ephemeris_path=None,
    *,
    days_before=365,
    days_after=730,
    step_days=10,
    swiss=None,
):
    """Pré-calcula posições dos 5 lentos (+ Marte/Vênus) para animação fluida em 60fps no slider."""
    anchor = _parse_target_date(center_date)
    if swiss is None:
        import swisseph as swiss
    ephe = Path(ephemeris_path) if ephemeris_path else EPHEMERIS_DIR
    swiss.set_ephe_path(str(ephe))

    planet_keys = list(OUTER_PLANETS) + list(FAST_TRIGGER_PLANETS)
    body_consts = {key: getattr(swiss, key.upper()) for key in planet_keys}

    total_span = int(days_before) + int(days_after)
    steps = (total_span // step_days) + 2
    start_date = anchor - timedelta(days=days_before)

    series = {key: [] for key in planet_keys}
    for idx in range(steps):
        d = start_date + timedelta(days=idx * step_days)
        jd = swiss.julday(d.year, d.month, d.day, 12.0)
        for key in planet_keys:
            values, _, _ = swiss.calc_ut(jd, body_consts[key], swiss.FLG_SWIEPH)
            series[key].append(round(float(values[0]) % 360.0, 2))

    return {
        'anchor_iso': anchor.isoformat(),
        'days_before': int(days_before),
        'days_after': int(days_after),
        'step_days': int(step_days),
        'series': series,
    }
