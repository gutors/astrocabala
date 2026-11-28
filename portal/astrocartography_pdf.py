"""Renderização HTML (A4 landscape) e exportação PDF offline da Astrocartografia."""

import re
from html import escape
from pathlib import Path

from ephemvis.wheel import font_face_css
from weasyprint import HTML

from portal.astrocartography import (
    BODY_LABELS,
    DEFAULT_RADIUS_KM,
    DEFAULT_REGION,
    METHOD_DESCRIPTIONS,
    REGIONS,
    calculate_astrocartography,
    calculate_relocated_chart,
    find_nearby_cities,
    resolve_relocated_locations,
)
from portal.astrocartography_svg import BODY_COLORS, render_map_svg
from portal.glyphs import planet_icon
from portal.pdf import _safe_fetch
from portal.report import birth_description


def _text(value):
    cleaned = str(value or '').strip()
    if not cleaned:
        return 'Nenhuma nota autoral registrada.'
    return escape(cleaned).replace('\n', '<br>')


def _body_legend_html(bodies):
    items = []
    for body in bodies:
        color = BODY_COLORS.get(body, '#245c4a')
        icon = planet_icon(body, color)
        label = escape(BODY_LABELS.get(body, body))
        items.append(
            f'<span class="legend-body" style="color:{color}">{icon}<strong>{label}</strong></span>'
        )
    return ''.join(items)


def _radar_table_html(nearby_cities):
    if not nearby_cities:
        return '<p class="meta">Nenhuma cidade com população &ge; 100.000 encontrada dentro do raio selecionado.</p>'
    rows = []
    for city in nearby_cities[:14]:
        region_country = ', '.join(filter(None, (city.get('region'), city.get('country'))))
        rows.append(
            f'<tr>'
            f'<td>{escape(city["name"])}</td>'
            f'<td>{escape(region_country)}</td>'
            f'<td>{escape(city["line_label"])}</td>'
            f'<td class="num">{city["distance_km"]:.1f} km</td>'
            f'</tr>'
        )
    return (
        '<table><thead><tr><th>Cidade</th><th>Região / País</th><th>Linha</th>'
        '<th class="num">Distância</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>'
    )


def _relocated_pages_html(relocated_charts, person_name):
    pages = []
    for item in relocated_charts:
        loc = item['location']
        loc_title = ', '.join(filter(None, (loc.get('name'), loc.get('region'), loc.get('country'))))
        nearest = ''.join(
            f'<li>{escape(line["line_label"])} — {line["distance_km"]:.1f} km</li>'
            for line in item['nearest_lines'][:5]
        )
        positions = ''.join(
            f'<div><strong>{escape(pos["label"])}:</strong> {escape(pos["formatted"])}</div>'
            for pos in item['positions']
        )
        houses = ''.join(
            f'<div><strong>Casa {idx}:</strong> {escape(cusp)}</div>'
            for idx, cusp in enumerate(item['houses_formatted'], start=1)
        )
        pages.append(
            '<section class="page page-break">'
            '<header>'
            f'<div><h2>Mapa relocado · {escape(loc_title)}</h2>'
            f'<p class="meta">Mesmo instante UTC do nascimento calculado para {loc["latitude"]:.3f}°, {loc["longitude"]:.3f}°</p></div>'
            f'<div class="conventions">Astrocartografia de {escape(person_name)}</div>'
            '</header>'
            '<div class="relocated-grid">'
            f'<div class="wheel-box">{item["wheel_svg"]}</div>'
            '<div>'
            '<div class="angles-highlight">'
            f'<strong>Ascendente relocado:</strong> {escape(item["ascendant_label"])} &nbsp;·&nbsp; '
            f'<strong>Meio do Céu relocado:</strong> {escape(item["midheaven_label"])}'
            '</div>'
            '<h3>Linhas astrocartográficas mais próximas</h3>'
            f'<ul class="nearest-list">{nearest}</ul>'
            '<div class="compact-lists">'
            f'<div><h3>Posições</h3>{positions}</div>'
            f'<div><h3>Cúspides das casas</h3>{houses}</div>'
            '</div>'
            '</div>'
            '</div>'
            '</section>'
        )
    return ''.join(pages)


def render_astrocartography_pdf(chart, appointment, draft_data, maps_dir, catalog_path, ephemeris_path):
    """Monta a prévia HTML (A4 landscape) e renderiza o documento WeasyPrint offline."""
    if chart.get('uncertainty') or not chart.get('utc'):
        raise ValueError('A astrocartografia exige horário exato de nascimento')

    method = draft_data.get('method', 'in_mundo')
    region = draft_data.get('region', DEFAULT_REGION)
    bodies = draft_data.get('bodies') or []
    radius_km = int(draft_data.get('radius_km', DEFAULT_RADIUS_KM))
    country = draft_data.get('country') or None
    relocated_ids = draft_data.get('relocated_location_ids') or []
    notes = draft_data.get('notes', '')

    astro_data = calculate_astrocartography(chart, ephemeris_path, method=method, bodies=bodies)
    relocated_locations = resolve_relocated_locations(catalog_path, relocated_ids)
    birth_loc = chart.get('birth', {}).get('location')

    world_svg = render_map_svg(
        astro_data,
        maps_dir,
        scale='110m',
        birth_point=birth_loc,
        relocated_points=relocated_locations,
        clip_id='pdf-clip-world',
    )
    regional_svg = render_map_svg(
        astro_data,
        maps_dir,
        bbox=REGIONS[region]['bbox'],
        scale='50m',
        width=760,
        height=440,
        birth_point=birth_loc,
        relocated_points=relocated_locations,
        title=f"Recorte regional · {REGIONS[region]['label']}",
        clip_id='pdf-clip-region',
    )
    nearby_cities = find_nearby_cities(
        astro_data,
        catalog_path,
        radius_km=radius_km,
        country=country,
        bbox=None if country else REGIONS[region]['bbox'],
    )
    relocated_charts = [
        calculate_relocated_chart(chart, loc, ephemeris_path, astro_data)
        for loc in relocated_locations
    ]

    method_info = METHOD_DESCRIPTIONS[method]
    template = (Path(__file__).parent / 'templates' / 'astrocartography_pdf.html').read_text(encoding='utf-8')
    values = {
        'FONT': font_face_css(),
        'NAME': escape(appointment['name']),
        'BIRTH': escape(birth_description(appointment['birth_label'])),
        'LOCATION': escape(appointment['location_label'].removesuffix(', Brasil')),
        'METHOD_LABEL': escape(method_info['label']),
        'METHOD_SUMMARY': escape(method_info['summary']),
        'WORLD_SVG': world_svg,
        'BODY_LEGEND': _body_legend_html(astro_data['bodies']),
        'REGION_LABEL': escape(REGIONS[region]['label']),
        'RADIUS_KM': str(radius_km),
        'COUNTRY_NOTE': f' · País: {escape(country)}' if country else '',
        'REGIONAL_SVG': regional_svg,
        'NOTES': _text(notes),
        'RADAR_TABLE': _radar_table_html(nearby_cities),
        'RELOCATED_PAGES': _relocated_pages_html(relocated_charts, appointment['name']),
    }
    html = re.sub(r'%%([A-Z_]+)%%', lambda match: values[match.group(1)], template)
    document = HTML(string=html, url_fetcher=_safe_fetch).render()
    return html, document


def export_astrocartography_pdf(chart, appointment, draft_data, maps_dir, catalog_path, ephemeris_path):
    """Gera o PDF binário astrocartográfico após validar a conferência histórica do horário."""
    if chart.get('birth', {}).get('historical_review_required'):
        raise ValueError('Confirme o horário histórico antes de exportar')
    _, document = render_astrocartography_pdf(
        chart,
        appointment,
        draft_data,
        maps_dir,
        catalog_path,
        ephemeris_path,
    )
    return document.write_pdf()
