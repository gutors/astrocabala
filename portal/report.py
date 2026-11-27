"""Primeira página do relatório, derivada do mapa sem dados de atendimento no mapa."""

import json
import re
from datetime import datetime
from html import escape
from pathlib import Path

from ephemvis.wheel import PLANET_GLYPHS, SIGN_GLYPHS, SYM_FAMILY, font_face_css
from portal.domain import element_score, sign_for_longitude
from portal.glyphs import zodiac_icon
from portal.wheel import PALETTE, wheel_svg

POINT_LABELS = [('sun', 'Sun', 'Sol'), ('moon', 'Moon', 'Lua'), ('mercury', 'Mercury', 'Mercúrio'),
                ('venus', 'Venus', 'Vênus'), ('mars', 'Mars', 'Marte'), ('jupiter', 'Jupiter', 'Júpiter'),
                ('saturn', 'Saturn', 'Saturno'), ('uranus', 'Uranus', 'Urano'), ('neptune', 'Neptune', 'Netuno'),
                ('pluto', 'Pluto', 'Plutão'), ('north_node', 'TrueNode', 'Nodo Norte'),
                ('south_node', 'SouthNode', 'Nodo Sul'), ('ascendant', None, 'Ascendente'), ('midheaven', None, 'Meio do Céu')]
ELEMENT_BACKGROUNDS = {'Fogo': '#fbe8e6', 'Terra': '#edf7f0', 'Ar': '#fdf5da', 'Água': '#edf5fc'}


def birth_description(birth):
    try:
        value = datetime.strptime(birth, '%d/%m/%Y, %Hh%M')
    except ValueError:
        return birth
    months = ('janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto',
              'setembro', 'outubro', 'novembro', 'dezembro')
    return f'{value.day} de {months[value.month - 1]} de {value.year}, {value:%Hh%M}'


def first_page(chart, name, birth, location):
    signs = json.loads((Path(__file__).resolve().parent.parent / 'signs_dictionary.json').read_text(encoding='utf-8'))['signs']
    by_id = {sign['id']: sign for sign in signs}
    points = chart['points']
    scores = element_score({key: value['sign'] for key, value in points.items() if value})
    elements = []
    for element, (ink, _) in PALETTE.items():
        members = ''.join(f'<li><span class="symbol"><span class="symbol-text">{glyph}</span>{zodiac_icon(glyph, ink)}</span><span>{escape(sign["sign_name_pt"])}</span></li>'
                          for sign, glyph in zip(signs, SIGN_GLYPHS) if sign['zodiac_element'].split()[0] == element)
        elements.append(f'<div class="element" style="--ink:{ink};background:{ELEMENT_BACKGROUNDS[element]}"><h3>{element}<span>{scores["totals"][element]} pontos</span></h3><ul>{members}</ul></div>')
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
        else:
            position = position_label(point['longitude']) + (' ℞' if point['retrograde'] else '')
        marker = (f'<span class="symbol">{PLANET_GLYPHS[glyph_key]}</span>' if glyph_key
                  else f'<span class="axis">{"AC" if key == "ascendant" else "MC"}</span>')
        legend.append(f'<div class="entry"><dt>{marker}{label}</dt><dd>{escape(position)}</dd></div>')
    north, south = points.get('north_node'), points.get('south_node')
    tikun = (f'{by_id[north["sign"]]["sign_name_pt"]} / {by_id[south["sign"]]["sign_name_pt"]}'
             if north and south and north['sign'] and south['sign'] else
             'Pendente' + ((' (amostras: ' + ' / '.join(by_id[x]['sign_name_pt'] for x in north.get('possible_signs', [])) + ')')
                           if north and north.get('possible_signs') else ''))
    total = f'{scores["confirmed"]} pontos no total' if not scores['partial'] else f'Pontuação parcial: {scores["confirmed"]} de 22 pontos'
    template = (Path(__file__).parent / 'templates' / 'natal_first_page.html').read_text(encoding='utf-8')
    values = {'FONT': font_face_css(), 'FAMILY': SYM_FAMILY, 'SVG': wheel_svg(chart), 'NAME': escape(name),
              'BIRTH': escape(name + ' · ' + birth_description(birth)),
              'LOCATION': escape(location.removesuffix(', Brasil')), 'ELEMENTS': ''.join(elements),
              'LEGEND': ''.join(legend), 'TIKUN': escape(tikun), 'TOTAL': escape(total),
              'UNCERTAINTY_NOTE': '<p class="settings">Faixas avaliadas a cada minuto sob hipótese de velocidade máxima de 40°/dia. A detecção de mudanças entre amostras não é garantida; os extremos indicados são amostrados.</p>' if chart.get('uncertainty') else '',
              'SETTINGS': 'Zodíaco tropical · Nodo Norte verdadeiro' if chart.get('uncertainty') == 'unknown' else
                          'Zodíaco tropical · Casas Placidus · Nodo Norte verdadeiro'}
    return re.sub(r'%%([A-Z_]+)%%', lambda match: values[match.group(1)], template)
