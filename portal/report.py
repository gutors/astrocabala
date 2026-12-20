"""Páginas estruturadas do relatório natal derivadas do mapa calculado."""

import json
import re
from datetime import datetime
from html import escape
from pathlib import Path

from ephemvis.wheel import PLANET_GLYPHS, SIGN_GLYPHS, SYM_FAMILY, font_face_css
from portal.branding import report_banner_html, report_branding_css
from portal.domain import (
    ELEMENTS,
    default_elements_notes,
    element_analysis,
    elements_dictionary,
    point_readings_dictionary,
    sign_for_longitude,
    tikun_for_sign,
)
from portal.glyphs import zodiac_icon
from portal.wheel import PALETTE, wheel_svg

POINT_LABELS = [
    ('ascendant', None, 'Ascendente'),
    ('sun', 'Sun', 'Sol'),
    ('moon', 'Moon', 'Lua'),
    ('mercury', 'Mercury', 'Mercúrio'),
    ('venus', 'Venus', 'Vênus'),
    ('mars', 'Mars', 'Marte'),
    ('jupiter', 'Jupiter', 'Júpiter'),
    ('saturn', 'Saturn', 'Saturno'),
    ('uranus', 'Uranus', 'Urano'),
    ('neptune', 'Neptune', 'Netuno'),
    ('pluto', 'Pluto', 'Plutão'),
    ('north_node', 'TrueNode', 'Nodo Norte'),
    ('south_node', 'SouthNode', 'Nodo Sul'),
    ('midheaven', None, 'Meio do Céu'),
]
MAX_PAGE1_ASPECTS = 24
POINT_NAMES = {key: label for key, _, label in POINT_LABELS}
POINT_GLYPH_KEYS = {key: glyph_key for key, glyph_key, _ in POINT_LABELS if glyph_key}
ASPECT_PLANET_ORDER = (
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
)
ASPECT_PLANET_RANK = {key: index for index, key in enumerate(ASPECT_PLANET_ORDER)}
ELEMENT_BACKGROUNDS = {
    'Fogo': '#fbe8e6',
    'Terra': '#edf7f0',
    'Ar': '#fdf5da',
    'Água': '#edf5fc',
}
MAJOR_ASPECTS = {
    'conjunction': ('☌', 'Conjunção'),
    'opposition': ('☍', 'Oposição'),
    'square': ('□', 'Quadratura'),
    'trine': ('△', 'Trígono'),
}
LEVEL_LABELS = {
    'low': 'Pouco (falta)',
    'balanced': 'Equilibrado',
    'high': 'Excesso',
}


def _load_signs():
    path = Path(__file__).resolve().parent.parent / 'signs_dictionary.json'
    return json.loads(path.read_text(encoding='utf-8'))['signs']


def birth_description(birth):
    try:
        value = datetime.strptime(birth, '%d/%m/%Y, %Hh%M')
    except ValueError:
        return birth
    months = (
        'janeiro',
        'fevereiro',
        'março',
        'abril',
        'maio',
        'junho',
        'julho',
        'agosto',
        'setembro',
        'outubro',
        'novembro',
        'dezembro',
    )
    return f'{value.day} de {months[value.month - 1]} de {value.year}, {value:%Hh%M}'


def _format_orb(orb):
    minutes = int(round(float(orb) * 60))
    return f'{minutes // 60}°{minutes % 60:02d}′'


def _escape_with_italics(text):
    return re.sub(r'\*([^*]+)\*', r'<em>\1</em>', escape(str(text or '')))


def _format_rich_text(text):
    """Converte texto livre com parágrafos e linhas iniciadas por '- ' em HTML seguro."""
    cleaned = str(text or '').strip()
    if not cleaned:
        return ''
    blocks = []
    for chunk in re.split(r'\n\s*\n', cleaned):
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        if not lines:
            continue
        paragraph_lines = []
        bullet_items = []
        for line in lines:
            if line.startswith('- '):
                if paragraph_lines:
                    blocks.append('<p>' + '<br>'.join(escape(item) for item in paragraph_lines) + '</p>')
                    paragraph_lines = []
                bullet_items.append(line[2:].strip())
            else:
                if bullet_items:
                    blocks.append(
                        '<ul>' + ''.join(f'<li>{escape(item)}</li>' for item in bullet_items) + '</ul>'
                    )
                    bullet_items = []
                paragraph_lines.append(line)
        if paragraph_lines:
            blocks.append('<p>' + '<br>'.join(escape(item) for item in paragraph_lines) + '</p>')
        if bullet_items:
            blocks.append(
                '<ul>' + ''.join(f'<li>{escape(item)}</li>' for item in bullet_items) + '</ul>'
            )
    return ''.join(blocks)


def _element_icon(element, color):
    """Retorna ícone SVG nítido para o elemento alquímico (Fogo, Terra, Ar ou Água)."""
    if element == 'Fogo':
        shape = f'<polygon points="8,1.8 14.4,13.6 1.6,13.6" fill="none" stroke="{color}" stroke-width="1.7" stroke-linejoin="round"/>'
    elif element == 'Terra':
        shape = (
            f'<polygon points="1.6,2.4 14.4,2.4 8,14.2" fill="none" stroke="{color}" stroke-width="1.7" stroke-linejoin="round"/>'
            f'<line x1="3.4" y1="10.1" x2="12.6" y2="10.1" stroke="{color}" stroke-width="1.55" stroke-linecap="round"/>'
        )
    elif element == 'Ar':
        shape = (
            f'<polygon points="8,1.8 14.4,13.6 1.6,13.6" fill="none" stroke="{color}" stroke-width="1.7" stroke-linejoin="round"/>'
            f'<line x1="3.4" y1="5.9" x2="12.6" y2="5.9" stroke="{color}" stroke-width="1.55" stroke-linecap="round"/>'
        )
    else:
        shape = f'<polygon points="1.6,2.4 14.4,2.4 8,14.2" fill="none" stroke="{color}" stroke-width="1.7" stroke-linejoin="round"/>'
    return (
        f'<svg class="el-icon" viewBox="0 0 16 16" width="13" height="13" '
        f'aria-hidden="true" focusable="false">{shape}</svg>'
    )


def _format_aspects_html(chart):
    if chart.get('uncertainty'):
        return '<p class="aspects-empty">Aspectos não exibidos devido à incerteza do horário de nascimento.</p>'
    points = chart.get('points', {})
    major = []
    for item in chart.get('aspects', []):
        aspect_type = item.get('type')
        first = item.get('first')
        second = item.get('second')
        if (
            aspect_type not in MAJOR_ASPECTS
            or first not in ASPECT_PLANET_RANK
            or second not in ASPECT_PLANET_RANK
        ):
            continue
        if ASPECT_PLANET_RANK[first] > ASPECT_PLANET_RANK[second]:
            first, second = second, first
        major.append((ASPECT_PLANET_RANK[first], ASPECT_PLANET_RANK[second], float(item.get('orb', 99)), first, second, aspect_type))

    major.sort(key=lambda row: (row[0], row[1], row[2]))
    major = major[:MAX_PAGE1_ASPECTS]
    if not major:
        return '<p class="aspects-empty">Nenhum aspecto principal encontrado dentro das orbes adotadas.</p>'

    def planet_badge(point_key):
        glyph = PLANET_GLYPHS[POINT_GLYPH_KEYS[point_key]]
        point_data = points.get(point_key) or {}
        rx_html = '<span class="rx">℞</span>' if point_data.get('retrograde') else ''
        return f'<span class="aspect-planet" title="{escape(POINT_NAMES[point_key])}">{glyph}{rx_html}</span>'

    items = []
    for _, _, orb, first, second, aspect_type in major:
        glyph, aspect_name = MAJOR_ASPECTS[aspect_type]
        orb_label = escape(_format_orb(orb))
        title_text = f'{POINT_NAMES[first]} {aspect_name} {POINT_NAMES[second]}'
        items.append(
            '<div class="aspect-item">'
            f'<span class="aspect-pair" title="{escape(title_text)}">'
            f'{planet_badge(first)}'
            f'<span class="aspect-glyph">{glyph}</span>'
            f'{planet_badge(second)}'
            '</span>'
            f'<span class="aspect-orb">{orb_label}</span>'
            '</div>'
        )
    return '<div class="aspects-grid">' + ''.join(items) + '</div>'


def first_page(chart, name, birth, location, *, brand=None):
    signs = _load_signs()
    by_id = {sign['id']: sign for sign in signs}
    points = chart['points']
    legend = []
    for key, glyph_key, label in POINT_LABELS:
        point = points.get(key)
        if not point:
            continue

        def position_label(longitude):
            longitude %= 360
            sign = by_id[sign_for_longitude(longitude)]['sign_name_pt']
            minutes = min(1799, int((longitude % 30) * 60 + 0.5))
            return f'{sign} {minutes // 60}°{minutes % 60:02d}′'

        if point['longitude'] is None:
            position = position_label(point['range']['minimum']) + ' – ' + position_label(point['range']['maximum'])
            is_retro = False
        else:
            position = position_label(point['longitude'])
            is_retro = bool(point['retrograde'])

        if glyph_key:
            rx_html = '<span class="rx">℞</span>' if is_retro else ''
            marker = f'<span class="symbol">{PLANET_GLYPHS[glyph_key]}{rx_html}</span>'
        else:
            axis_code = 'AC' if key == 'ascendant' else 'MC'
            marker = f'<span class="axis">{axis_code}</span>'
        legend.append(f'<div class="entry"><dt>{marker}{label}</dt><dd>{escape(position)}</dd></div>')

    north, south = points.get('north_node'), points.get('south_node')
    if north and south and north['sign'] and south['sign']:
        tikun = f'{by_id[north["sign"]]["sign_name_pt"]} / {by_id[south["sign"]]["sign_name_pt"]}'
    else:
        possible = ''
        if north and north.get('possible_signs'):
            possible = ' (amostras: ' + ' / '.join(by_id[x]['sign_name_pt'] for x in north['possible_signs']) + ')'
        tikun = 'Pendente' + possible

    template = (Path(__file__).parent / 'templates' / 'natal_first_page.html').read_text(encoding='utf-8')
    uncertainty_note = (
        '<p class="settings">Faixas avaliadas a cada minuto sob hipótese de velocidade máxima de 40°/dia. '
        'A detecção de mudanças entre amostras não é garantida; os extremos indicados são amostrados.</p>'
        if chart.get('uncertainty')
        else ''
    )
    settings = (
        'Zodíaco tropical · Nodo Norte verdadeiro'
        if chart.get('uncertainty') == 'unknown'
        else 'Zodíaco tropical · Casas Placidus · Nodo Norte verdadeiro'
    )
    values = {
        'FONT': font_face_css(),
        'BRAND_CSS': report_branding_css(
            orientation='portrait',
            margin_x_mm=15,
            top_margin_mm=19,
            bottom_margin_mm=16,
            first_bottom_margin_mm=15,
            brand=brand,
        ),
        'BRAND_BANNER': report_banner_html(brand=brand),
        'FAMILY': SYM_FAMILY,
        'SVG': wheel_svg(chart),
        'NAME': escape(name),
        'BIRTH': escape(name + ' · ' + birth_description(birth)),
        'LOCATION': escape(location.removesuffix(', Brasil')),
        'LEGEND': ''.join(legend),
        'ASPECTS': _format_aspects_html(chart),
        'TIKUN': escape(tikun),
        'UNCERTAINTY_NOTE': uncertainty_note,
        'SETTINGS': settings,
    }
    return re.sub(r'%%([A-Z_]+)%%', lambda match: values[match.group(1)], template)


def _detect_element_heading(line):
    for element in ELEMENTS:
        if re.match(rf'^{re.escape(element)}(?:\s*[—–:\-]|\s|$)', line, flags=re.IGNORECASE):
            return element
    return None


def _format_element_recommendations_html(notes_text):
    """Formata os blocos de recomendações dos elementos em cartões coloridos e bem hierarquizados."""
    cleaned = str(notes_text or '').strip()
    if not cleaned:
        return ''
    cards = []
    for chunk in re.split(r'\n\s*\n', cleaned):
        lines = [line.strip() for line in chunk.splitlines() if line.strip()]
        if not lines:
            continue
        element = _detect_element_heading(lines[0])
        if element:
            ink, _ = PALETTE[element]
            bg = ELEMENT_BACKGROUNDS[element]
            icon = _element_icon(element, ink)
            title = escape(lines[0])
            body_parts = []
            bullets = []

            def flush_bullets():
                if bullets:
                    body_parts.append(
                        '<ul class="el-rec-list">'
                        + ''.join(f'<li>{escape(item)}</li>' for item in bullets)
                        + '</ul>'
                    )
                    bullets.clear()

            for line in lines[1:]:
                if line.startswith('- '):
                    bullets.append(line[2:].strip())
                elif line.endswith(':'):
                    flush_bullets()
                    body_parts.append(f'<h4 class="el-rec-sub">{escape(line.rstrip(":"))}</h4>')
                else:
                    flush_bullets()
                    body_parts.append(f'<p class="el-rec-summary">{escape(line)}</p>')
            flush_bullets()

            cards.append(
                f'<div class="el-rec-card" style="--ink:{ink};background:{bg}">'
                f'<div class="el-rec-head">{icon}<h3>{title}</h3></div>'
                f'<div class="el-rec-body">{"".join(body_parts)}</div>'
                f'</div>'
            )
        else:
            cards.append(f'<div class="el-rec-note">{_format_rich_text(chunk)}</div>')
    return ''.join(cards)


def elements_page(chart, elements_notes=None):
    """Página dedicada à distribuição, pesos e recomendações dos elementos."""
    signs = _load_signs()
    analysis = element_analysis(chart['points'])
    dictionary = elements_dictionary()

    if elements_notes is None:
        notes_text = default_elements_notes(chart['points'])
    else:
        notes_text = elements_notes

    total_label = (
        f'{analysis["confirmed"]} pontos no total'
        if not analysis['partial']
        else f'Pontuação parcial: {analysis["confirmed"]} de 22 pontos'
    )
    pending_note = ''
    if analysis['pending']:
        pending_names = ', '.join(POINT_NAMES.get(key, key) for key in analysis['pending'])
        pending_note = f'<p class="el-note">Itens pendentes na contagem: {escape(pending_names)}.</p>'

    cards = []
    for element in ELEMENTS:
        ink, fill = PALETTE[element]
        bg = ELEMENT_BACKGROUNDS[element]
        raw_total = analysis['totals'][element]
        level = analysis['levels'][element]
        level_label = LEVEL_LABELS[level]
        pct = min(100, int(round((raw_total / 22) * 100)))
        icon = _element_icon(element, ink)

        sign_items = ''.join(
            f'<li><span class="el-sign-sym"><span class="symbol-text">{glyph}</span>'
            f'{zodiac_icon(glyph, ink)}</span><span>{escape(sign["sign_name_pt"])}</span></li>'
            for sign, glyph in zip(signs, SIGN_GLYPHS)
            if sign['zodiac_element'].split()[0] == element
        )

        score_text = f'{raw_total} ponto' if raw_total == 1 else f'{raw_total} pontos'

        contributor_parts = []
        for item in analysis['contributors'][element]:
            label = POINT_NAMES.get(item['key'], item['key'])
            rx_mark = ' ℞' if item['retrograde'] else ''
            contributor_parts.append(f'{escape(label)}{rx_mark} ({item["weight"]})')
        contributors_html = (
            ', '.join(contributor_parts)
            if contributor_parts
            else 'Nenhum astro confirmado neste elemento.'
        )

        cards.append(
            f'<div class="el-card" style="--ink:{ink};--fill:{fill};background:{bg}">'
            f'<div class="el-card-head">'
            f'<h3 class="el-title">{icon}<span>{escape(element)}</span></h3>'
            f'<span class="el-badge el-badge-{level}">{escape(level_label)}</span>'
            f'</div>'
            f'<div class="el-score-row">'
            f'<strong>{escape(score_text)}</strong>'
            f'<div class="el-bar"><div class="el-bar-fill" style="width:{pct}%"></div></div>'
            f'</div>'
            f'<ul class="el-signs">{sign_items}</ul>'
            f'<p class="el-essence">{escape(dictionary[element]["essence"])}</p>'
            f'<p class="el-contrib"><strong>Pontos:</strong> {contributors_html}</p>'
            f'</div>'
        )

    notes_html = _format_element_recommendations_html(notes_text)
    recommendations_section = (
        f'<section class="el-recs">'
        f'<h2>Leitura e recomendações práticas</h2>'
        f'{notes_html}'
        f'</section>'
        if notes_html
        else ''
    )

    return (
        '<article class="report-page elements-page">'
        '<div class="page-head">'
        '<h1>Os quatro elementos</h1>'
        f'<p class="page-meta">{escape(total_label)}</p>'
        '</div>'
        '<p class="el-intro">'
        'A distribuição entre Fogo, Terra, Ar e Água mostra quais energias fluem com mais naturalidade no seu mapa '
        'e quais pedem atenção consciente para cultivar equilíbrio no dia a dia.'
        '</p>'
        f'{pending_note}'
        f'<div class="el-grid">{"".join(cards)}</div>'
        f'{recommendations_section}'
        '</article>'
    )


def tikun_page(chart, tikun_notes=None):
    """Página completa e explicativa do Tikun usando todos os campos de tikun_dictionary.json."""
    signs = _load_signs()
    by_id = {sign['id']: sign for sign in signs}
    sign_glyphs_by_id = {sign['id']: glyph for sign, glyph in zip(signs, SIGN_GLYPHS)}
    north = chart['points'].get('north_node')
    north_sign = north.get('sign') if north else None
    entry = tikun_for_sign(north_sign) if north_sign else None

    north_glyph = PLANET_GLYPHS['TrueNode']
    south_glyph = PLANET_GLYPHS['SouthNode']

    intro = (
        '<div class="tikun-intro">'
        '<strong>O que é o Tikun (Conserto da Alma)?</strong> Na Astrologia Cabalística, o <em>Tikun</em> '
        'descreve a jornada de evolução indicada pelo eixo dos Nodos Lunares: saímos dos padrões automáticos do '
        f'<span class="tikun-inline-sym">{south_glyph}</span> <strong>Nodo Sul</strong> (passado) para cultivar '
        f'as qualidades transformadoras do <span class="tikun-inline-sym">{north_glyph}</span> <strong>Nodo Norte</strong> (futuro).'
        '</div>'
    )

    if entry:
        north_info = entry['nodes']['north_node']
        south_info = entry['nodes']['south_node']
        north_pt = by_id[north_info['sign']]['sign_name_pt']
        south_pt = by_id[south_info['sign']]['sign_name_pt']
        north_el = north_info['element']
        south_el = south_info['element']
        north_ink = PALETTE[north_el][0]
        south_ink = PALETTE[south_el][0]
        north_bg = ELEMENT_BACKGROUNDS[north_el]
        south_bg = ELEMENT_BACKGROUNDS[south_el]
        north_sign_icon = zodiac_icon(sign_glyphs_by_id[north_info['sign']], north_ink)
        south_sign_icon = zodiac_icon(sign_glyphs_by_id[south_info['sign']], south_ink)
        past = entry['karmic_past']
        illusion = entry['present_illusion']
        correction = entry['tikun_correction']
        actions_html = ''.join(
            f'<li>{_escape_with_italics(action)}</li>'
            for action in correction.get('practical_actions', [])
        )

        body = (
            f'<h2 class="tikun-axis-title">{escape(entry["tikun_name_pt"])}</h2>'
            '<div class="tikun-nodes">'
            f'<div class="tikun-node-card" style="--ink:{south_ink};background:{south_bg}">'
            f'<span class="tikun-node-tag"><span class="tikun-node-sym">{south_glyph}</span> Nodo Sul · Passado e bagagem</span>'
            f'<div class="tikun-node-sign">{south_sign_icon}<strong>{escape(south_pt)}</strong></div>'
            f'<p>Elemento: <strong>{escape(south_el)}</strong> · Em hebraico: <em>{escape(south_info["hebrew_sign"])}</em> · Letra: {escape(south_info["hebrew_letter"])}</p>'
            '</div>'
            f'<div class="tikun-node-card" style="--ink:{north_ink};background:{north_bg}">'
            f'<span class="tikun-node-tag"><span class="tikun-node-sym">{north_glyph}</span> Nodo Norte · Futuro e correção</span>'
            f'<div class="tikun-node-sign">{north_sign_icon}<strong>{escape(north_pt)}</strong></div>'
            f'<p>Elemento: <strong>{escape(north_el)}</strong> · Em hebraico: <em>{escape(north_info["hebrew_sign"])}</em> · Letra: {escape(north_info["hebrew_letter"])}</p>'
            '</div>'
            '</div>'
            f'<section class="tikun-section tikun-south" style="--ink:{south_ink};background:{south_bg}">'
            f'<h3><span class="tikun-node-sym">{south_glyph}</span> Nodo Sul em {escape(south_pt)} · O passado e os padrões que repetimos</h3>'
            '<p class="tikun-section-lead">'
            'O Nodo Sul mostra o que já é conhecido pela sua alma: hábitos automáticos, zona de conforto e armadilhas '
            'emocionais que podem se repetir quando você age no piloto automático.'
            '</p>'
            '<div class="tikun-subgrid">'
            '<div class="tikun-subblock">'
            '<h4>De onde você vem (bagagem do passado)</h4>'
            f'<p><strong>História da alma:</strong> {_escape_with_italics(past["soul_history"])}</p>'
            f'<p><strong>Zona de conforto:</strong> {_escape_with_italics(past["comfort_zone"])}</p>'
            f'<p><strong>Padrão a superar:</strong> {_escape_with_italics(past["reactive_debt"])}</p>'
            '</div>'
            '<div class="tikun-subblock">'
            '<h4>Como isso aparece hoje (erros e armadilhas)</h4>'
            f'<p><strong>Voz interna limitante:</strong> <em>{_escape_with_italics(illusion["opponent_voice"])}</em></p>'
            f'<p><strong>Medo subconsciente:</strong> {_escape_with_italics(illusion["subconscious_fear"])}</p>'
            f'<p><strong>Armadilha no dia a dia:</strong> {_escape_with_italics(illusion["behavioral_trap"])}</p>'
            '</div>'
            '</div>'
            '</section>'
            f'<section class="tikun-section tikun-north" style="--ink:{north_ink};background:{north_bg}">'
            f'<h3><span class="tikun-node-sym">{north_glyph}</span> Nodo Norte em {escape(north_pt)} · A correção para o futuro</h3>'
            '<p class="tikun-section-lead">'
            'O Nodo Norte indica o caminho de evolução: o que você veio desenvolver, como melhorar e quais escolhas '
            'práticas corrigem os excessos do Nodo Sul.'
            '</p>'
            f'<p><strong>Direção e missão espiritual:</strong> {_escape_with_italics(correction["spiritual_mission"])}</p>'
            f'<div class="tikun-actions"><strong>Como corrigir na prática:</strong><ul>{actions_html}</ul></div>'
            f'<p><strong>Ponto de atenção (perigo a evitar):</strong> {_escape_with_italics(correction["danger_to_avoid"])}</p>'
            f'<p class="tikun-healing"><strong>Chave de cura:</strong> {_escape_with_italics(correction["healing_concept"])}</p>'
            '</section>'
        )
    else:
        possible = ''
        if north and north.get('possible_signs'):
            possible_list = ' / '.join(by_id[s]['sign_name_pt'] for s in north['possible_signs'])
            possible = f' Signos possíveis na faixa analisada: {escape(possible_list)}.'
        body = (
            '<p class="tikun-pending">'
            'O eixo do Tikun está pendente de confirmação porque o Nodo Norte atravessa uma transição de signo '
            f'na janela de nascimento informada.{possible}'
            '</p>'
        )

    authorial_html = _format_rich_text(tikun_notes)
    authorial_section = (
        '<section class="tikun-authorial">'
        '<h3>Leitura personalizada do astrólogo</h3>'
        f'{authorial_html}'
        '</section>'
        if authorial_html
        else ''
    )

    return (
        '<article class="report-page tikun-page">'
        '<h1>Tikun - Conserto da Alma</h1>'
        f'{intro}'
        f'{body}'
        f'{authorial_section}'
        '</article>'
    )


def comments_page(chart, comments):
    """Página de Pontos comentados (2ª seção do relatório), com significado de Sol, Lua e Ascendente."""
    signs = _load_signs()
    by_id = {sign['id']: sign for sign in signs}
    sign_glyphs_by_id = {sign['id']: glyph for sign, glyph in zip(signs, SIGN_GLYPHS)}
    points = chart.get('points', {})
    title_to_key = {label: key for key, _, label in POINT_LABELS}
    descriptions = point_readings_dictionary().get('point_descriptions', {})

    cards = []
    for block in comments or []:
        title = str(block.get('title') or '').strip()
        text = str(block.get('text') or '').strip()
        point_key = title_to_key.get(title)
        point_data = points.get(point_key) if point_key else None
        sign_id = point_data.get('sign') if point_data else None
        sign_entry = by_id.get(sign_id) if sign_id else None
        sign_pt = sign_entry['sign_name_pt'] if sign_entry else None

        marker_html = ''
        if point_key:
            glyph_key = POINT_GLYPH_KEYS.get(point_key)
            if glyph_key:
                rx_html = '<span class="rx">℞</span>' if point_data and point_data.get('retrograde') else ''
                marker_html = f'<span class="comment-sym">{PLANET_GLYPHS[glyph_key]}{rx_html}</span>'
            elif point_key in ('ascendant', 'midheaven'):
                axis_code = 'AC' if point_key == 'ascendant' else 'MC'
                marker_html = f'<span class="comment-axis">{axis_code}</span>'

        if sign_entry and sign_pt:
            element_name = sign_entry['zodiac_element'].split()[0]
            sign_ink = PALETTE[element_name][0]
            sign_glyph = sign_glyphs_by_id[sign_id]
            sign_icon_html = (
                f'<span class="comment-sign-sym" style="--ink:{sign_ink}">'
                f'<span class="symbol-text">{sign_glyph}</span>'
                f'{zodiac_icon(sign_glyph, sign_ink)}'
                '</span>'
            )
            heading_html = f'{escape(title)} em {sign_icon_html}{escape(sign_pt)}'
        else:
            heading_html = escape(title)
        desc = descriptions.get(point_key, '') if point_key else ''
        desc_html = f'<p class="comment-desc">{escape(desc)}</p>' if desc else ''
        body_html = _format_rich_text(text) if text else '<p class="comment-empty">Leitura em aberto.</p>'

        cards.append(
            '<section class="comment-card">'
            f'<div class="comment-head">{marker_html}<h2>{heading_html}</h2></div>'
            f'{desc_html}'
            f'<div class="comment-body">{body_html}</div>'
            '</section>'
        )

    intro = (
        '<p class="comments-intro">'
        'Ascendente, Sol e Lua formam a tríade central da sua personalidade — como você chega ao mundo, '
        'qual é a sua essência e como você sente — acompanhados dos pontos e aspectos em destaque no seu mapa.'
        '</p>'
    )
    return (
        '<article class="report-page comments-page">'
        '<h1>Tríade da Personalidade</h1>'
        f'{intro}'
        f'{"".join(cards)}'
        '</article>'
    )


def transits_page(transits_data):
    """Página opcional de Trânsitos dos 5 Planetas Lentos no relatório PDF."""
    if not transits_data:
        return ''
    items = transits_data.get('items') or []
    outer_houses = transits_data.get('outer_houses') or []
    general_message = str(transits_data.get('general_message') or '').strip()
    ref_label = str(transits_data.get('reference_date_label') or '').strip()
    if not items and not general_message:
        return ''

    meta_html = f'<p class="page-meta">Referência: {escape(ref_label)}</p>' if ref_label else ''
    intro_html = (
        f'<div class="transits-intro">{_format_rich_text(general_message)}</div>'
        if general_message
        else ''
    )

    houses_html = ''
    if outer_houses:
        parts = []
        for h in outer_houses:
            house_text = (
                f'Casa {h["house_num"]} ({h["house_short"]})'
                if h.get('house_num')
                else h.get('sign_formatted', '')
            )
            parts.append(
                f'<span><strong>{escape(h.get("glyph", ""))} {escape(h.get("name", ""))}</strong> '
                f'em {escape(house_text)}</span>'
            )
        houses_html = (
            '<section class="transits-houses-box">'
            '<h3>Panorama dos 5 lentos por casa</h3>'
            f'<div class="transits-houses-list">{" · ".join(parts)}</div>'
            '</section>'
        )

    table_html = ''
    cards_html = ''
    if items:
        rows = []
        cards = []
        for item in items:
            t_house = item.get('transit_house_num')
            n_house = item.get('natal_house_num')
            bridge = (
                f'Casa {t_house} → Casa {n_house}'
                if t_house and n_house
                else (f'Casa {t_house}' if t_house else '—')
            )
            transit_label = (
                f'{item.get("transit_glyph", "")} {item.get("transit_name", "")} '
                f'{item.get("aspect_glyph", "")} {item.get("natal_name", "")} natal'
            ).strip()
            peak = str(item.get('peak_date_label') or '—')
            rows.append(
                '<tr>'
                f'<td><strong>{escape(bridge)}</strong></td>'
                f'<td>{escape(transit_label)}</td>'
                f'<td>{escape(str(item.get("window_label") or ""))}</td>'
                f'<td><strong>{escape(peak)}</strong></td>'
                '</tr>'
            )
            note = str(item.get('note') or item.get('reading') or '').strip()
            headline = str(item.get('headline') or transit_label).strip()
            sub_parts = [transit_label]
            if t_house and item.get('transit_house_short'):
                sub_parts.append(f'Casa {t_house} ({item["transit_house_short"]})')
            if n_house and item.get('natal_house_short'):
                sub_parts.append(f'Casa {n_house} ({item["natal_house_short"]})')
            if peak != '—':
                sub_parts.append(f'Pico {peak}')
            cards.append(
                '<section class="transit-pdf-card">'
                f'<h3>{escape(headline)}</h3>'
                f'<p class="transit-pdf-meta">{escape(" · ".join(sub_parts))}</p>'
                f'<div class="transit-pdf-body">{_format_rich_text(note)}</div>'
                '</section>'
            )

        table_html = (
            '<table class="transits-table">'
            '<thead><tr>'
            '<th>Ponte de Casas</th><th>Trânsito</th><th>Janela</th><th>Pico</th>'
            '</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody>'
            '</table>'
        )
        cards_html = ''.join(cards)

    return (
        '<article class="report-page transits-page">'
        f'<div class="page-head"><h1>Trânsitos do Momento</h1>{meta_html}</div>'
        f'{intro_html}'
        f'{houses_html}'
        f'{table_html}'
        f'{cards_html}'
        '</article>'
    )
