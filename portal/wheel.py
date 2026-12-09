"""Adapta o mapa próprio à mandala ephemvis aprovada."""

import json
import math
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from ephemvis import render_svg
from ephemvis.wheel import SIGN_GLYPHS, SYM_FAMILY, body_label
from portal.glyphs import zodiac_paths

POINT_NAMES = {
    'sun': 'Sun',
    'moon': 'Moon',
    'mercury': 'Mercury',
    'venus': 'Venus',
    'mars': 'Mars',
    'jupiter': 'Jupiter',
    'saturn': 'Saturn',
    'uranus': 'Uranus',
    'neptune': 'Neptune',
    'pluto': 'Pluto',
    'north_node': 'TrueNode',
    'south_node': 'SouthNode',
}
TITLE_TO_KEY = {
    'Sun': 'sun',
    'Moon': 'moon',
    'Mercury': 'mercury',
    'Venus': 'venus',
    'Mars': 'mars',
    'Jupiter': 'jupiter',
    'Saturn': 'saturn',
    'Uranus': 'uranus',
    'Neptune': 'neptune',
    'Pluto': 'pluto',
    'North Node': 'north_node',
    'True Node': 'north_node',
    'TrueNode': 'north_node',
    'South Node': 'south_node',
    'SouthNode': 'south_node',
}
PALETTE = {'Fogo': ('#ae352d', '#f2b0a8'), 'Terra': ('#1b6644', '#c2e3cc'),
           'Ar': ('#725204', '#f9de80'), 'Água': ('#205c96', '#c2ddf4')}


def wheel_svg(chart):
    points = chart['points']
    uncertain = bool(chart.get('uncertainty'))
    bodies = {} if uncertain else {draw_name: {'lon': points[name]['longitude'], 'retro': points[name]['retrograde']}
                                   for name, draw_name in POINT_NAMES.items() if points.get(name)}
    drawn_aspects = [
        a for a in chart['aspects']
        if a['first'] in POINT_NAMES
        and a['second'] in POINT_NAMES
        and POINT_NAMES[a['first']] in bodies
        and POINT_NAMES[a['second']] in bodies
    ]
    aspects = [
        {
            'a': POINT_NAMES[a['first']],
            'b': POINT_NAMES[a['second']],
            'aspect': a['type'],
            'orb': a['orb'],
        }
        for a in drawn_aspects
    ]
    angles = {} if uncertain else {key: points[name]['longitude'] for key, name in
                                   (('asc', 'ascendant'), ('mc', 'midheaven')) if points.get(name)}
    svg = render_svg({'angles': angles, 'cusps': chart['houses'], 'bodies': bodies, 'aspects': aspects},
                     theme='light', show_warnings=False, show_profection=False)
    ns = 'http://www.w3.org/2000/svg'
    ET.register_namespace('', ns)
    root = ET.fromstring(svg)
    for style in root.iter(f'{{{ns}}}style'):
        if style.text:
            style.text = re.sub(r'font:(\d+) ([\d.]+)px ([^;}]+)',
                                r'font-weight:\1;font-size:\2px;font-family:\3', style.text)
            style.text = style.text.replace('stroke:url(#ringgrad)', 'stroke:#aaa')
    root.attrib.update(viewBox='-31 -31 822 822', width='822', height='822')
    root.set('aria-label', 'Mandala do mapa natal com os signos coloridos por elemento')
    aspect_lines = [
        line for line in root.iter(f'{{{ns}}}line')
        if 'aspect' in line.get('class', '').split()
    ]
    for line, aspect in zip(aspect_lines, drawn_aspects):
        line.set('data-aspect-first', aspect['first'])
        line.set('data-aspect-second', aspect['second'])
        line.set('data-aspect-type', aspect['type'])
    signs = json.loads((Path(__file__).resolve().parent.parent / 'signs_dictionary.json').read_text(encoding='utf-8'))['signs']
    colors = {glyph: PALETTE[sign['zodiac_element'].split()[0]][0] for glyph, sign in zip(SIGN_GLYPHS, signs)}
    # A biblioteca arredonda antes de escolher o glifo; preservar o signo real perto da virada.
    near_boundary = {}
    for name, body in bodies.items():
        lon = body['lon'] % 360
        if int(round(lon * 60)) % 21600 // 1800 != int(lon // 30):
            near_boundary[body_label(name, body)] = (int(lon // 30), body['retro'])

    def coord(radius, longitude):
        angle = math.radians(180 + longitude - (chart['houses'][0] if chart['houses'] else 0))
        return 380 + radius * math.cos(angle), 380 - radius * math.sin(angle)

    def xy(point):
        return f'{point[0]:.2f},{point[1]:.2f}'

    band = ET.SubElement(root, f'{{{ns}}}g', {'aria-label': 'Signos do zodíaco'})
    for index, (glyph, sign) in enumerate(zip(SIGN_GLYPHS, signs)):
        start, end = index * 30, (index + 1) * 30
        inner, outer = 345, 376
        path = (f'M {xy(coord(outer, start))} A {outer},{outer} 0 0 0 {xy(coord(outer, end))} '
                f'L {xy(coord(inner, end))} A {inner},{inner} 0 0 1 {xy(coord(inner, start))} Z')
        element = sign['zodiac_element'].split()[0]
        ink, fill = PALETTE[element]
        sector = ET.SubElement(band, f'{{{ns}}}g')
        ET.SubElement(sector, f'{{{ns}}}title').text = f"{sign['sign_name_pt']} · {element}"
        ET.SubElement(sector, f'{{{ns}}}path', d=path, fill=fill, stroke='#fff', **{'stroke-width': '1.4'})
        x, y = coord((outer + inner) / 2, start + 15)
        label = ET.SubElement(sector, f'{{{ns}}}text', x=str(x), y=str(y), fill=ink,
                              **{'font-family': SYM_FAMILY, 'font-size': '26', 'dominant-baseline': 'central', 'text-anchor': 'middle'})
        label.text = glyph + '\ufe0e'
    retro_markers = []
    for label in root.findall(f'{{{ns}}}text'):
        classes = label.get('class', '').split()
        title = label.find(f'{{{ns}}}title')
        boundary = near_boundary.get(title.text) if title is not None else None
        if boundary and title.tail:
            if 'signn' in classes:
                title.tail = SIGN_GLYPHS[boundary[0]] + '\ufe0e'
            elif 'deg' in classes and '°' in title.tail:
                title.tail = '29°'
            elif 'deg' in classes and '′' in title.tail:
                title.tail = '59′'
        if 'deg' in classes:
            if title is not None and title.tail and '℞' in title.tail:
                title.tail = title.tail.replace('℞', '')
            if label.text and '℞' in label.text:
                label.text = label.text.replace('℞', '')
        if 'planet' in classes and title is not None:
            title_prefix = (title.text or '').split(' in ', 1)[0].strip()
            planet_key = TITLE_TO_KEY.get(title_prefix)
            if planet_key:
                label.set('data-planet-key', planet_key)
        if 'planet' in classes and title is not None and (title.text or '').endswith(' ℞'):
            x = float(label.get('x', '0'))
            y = float(label.get('y', '0'))
            retro_markers.append((label, x, y, title.text))
        if 'anglelab' in classes:
            title = label.find(f'{{{ns}}}title')
            key = 'asc' if title is not None and title.tail == 'A' else 'mc'
            x, y = coord(395, angles[key])
            label.set('x', str(x))
            label.set('y', str(y + 6))
        if {'sign', 'sign-icept'} & set(classes):
            title = label.find(f'{{{ns}}}title')
            if title is not None and title.tail and title.tail[0] in colors:
                label.set('style', f'fill:{colors[title.tail[0]]}')
        if {'deg', 'cuspdeg', 'cuspmin', 'cuspsec'} & set(classes) and 'deg-rx' not in classes:
            label.set('style', 'fill:#465454')
    for planet_label, x, y, title_text in retro_markers:
        marker = ET.Element(
            f'{{{ns}}}text',
            {
                'x': f'{x + 14.5:.1f}',
                'y': f'{y + 5.5:.1f}',
                'class': 'planet-rx deg-rx',
                'font-size': '14',
                'font-weight': '700',
                'fill': '#ae352d',
                'dominant-baseline': 'central',
                'text-anchor': 'start',
            },
        )
        ET.SubElement(marker, f'{{{ns}}}title').text = title_text
        marker.find(f'{{{ns}}}title').tail = '℞'
        root.insert(list(root).index(planet_label) + 1, marker)
    # A biblioteca também arredonda os rótulos das cúspides antes de decidir o signo.
    children = list(root)
    for index, label in enumerate(children):
        if label.tag != f'{{{ns}}}text' or 'sign' not in label.get('class', '').split():
            continue
        title = label.find(f'{{{ns}}}title')
        match = re.match(r'House (\d+) cusp:', title.text or '') if title is not None else None
        if not match or not chart.get('houses'):
            continue
        longitude = chart['houses'][int(match.group(1)) - 1] % 360
        actual = int(longitude // 30)
        rounded = int(round(longitude * 3600)) % 1296000 // 108000
        if actual != rounded:
            title.tail = SIGN_GLYPHS[actual] + '\ufe0e'
            title.text = f"Casa {match.group(1)}: {signs[actual]['sign_name_pt']} 29°59′59″"
            for following, content in zip(children[index + 1:index + 4], ('29°', '59′', '59″')):
                following.text = content
    # Pango pode escolher emoji colorido para os signos, mesmo com a fonte
    # incorporada. Os contornos da mesma fonte mantêm o desenho no PDF.
    outlines = zodiac_paths()
    for parent in root.iter():
        for label in list(parent):
            if label.tag != f'{{{ns}}}text':
                continue
            content = ''.join(label.itertext()).replace('\ufe0e', '')
            glyph = next((c for c in content if c in outlines), None)
            if not glyph:
                continue
            path, width, units, height = outlines[glyph]
            classes = label.get('class', '').split()
            size = float(label.get('font-size', '26' if 'signn' not in classes else '18.79'))
            x, y = float(label.get('x', '0')), float(label.get('y', '0'))
            scale = size / units
            transform = (label.get('transform', '') + f' translate({x - width * scale / 2:g} '
                         f'{y + height * scale / 2:g}) scale({scale:g} {-scale:g})').strip()
            attrs = {'d': path, 'transform': transform}
            for key in ('class', 'fill', 'style'):
                if label.get(key):
                    attrs[key] = label.get(key)
            parent.insert(list(parent).index(label) + 1, ET.Element(f'{{{ns}}}path', attrs))
            label.set('opacity', '0')
    return ET.tostring(root, encoding='unicode')
