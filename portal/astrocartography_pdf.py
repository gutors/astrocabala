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
    inspect_city_lines,
    resolve_relocated_locations,
    validate_region,
    validate_regions,
)
from portal.astrocartography_interpretations import describe_line
from portal.astrocartography_methodology import (
    ENERGY_PROFILES,
    GOALS,
    GOALS_BY_ID,
    HORIZONS,
    human_line_label,
    normalize_curated_cities,
)
from portal.astrocartography_svg import BODY_COLORS, render_map_svg
from portal.branding import report_banner_html, report_branding_css, report_colophon_html
from portal.glyphs import planet_icon
from portal.pdf import _safe_fetch
from portal.report import birth_description


def _text(value):
    cleaned = str(value or '').strip()
    if not cleaned:
        return ''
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


def _curation_page_html(
    curated_entries,
    relocated_locations,
    astro_data,
    person_name,
    notes,
    client_share_url=None,
):
    """Página 2: Curadoria do Astrólogo (até 4 cidades) + síntese geral + link interativo."""
    loc_by_id = {loc['id']: loc for loc in (relocated_locations or [])}
    cards_html = []
    for entry in curated_entries:
        loc = loc_by_id.get(entry['location_id'])
        if not loc:
            continue
        goal_info = GOALS_BY_ID.get(entry['goal'], GOALS[0])
        horizon_info = HORIZONS.get(entry['horizon'], HORIZONS['moradia'])
        loc_title = ', '.join(filter(None, (loc.get('name'), loc.get('region'), loc.get('country'))))
        nearest = inspect_city_lines(astro_data, loc, limit=3)
        primary_profile = ENERGY_PROFILES['fluxo']
        lines_list = []
        for idx, line in enumerate(nearest):
            desc = describe_line(
                line['body'],
                line['angle'],
                line['distance_km'],
                goal_id=goal_info['id'],
            )
            if idx == 0:
                primary_profile = ENERGY_PROFILES[desc['profile']]
            lines_list.append(
                f'<li>{escape(human_line_label(line["body"], line["angle"], goal_id=goal_info["id"]))}'
                f' <span class="dist">({line["distance_km"]:.0f} km)</span></li>'
            )
        note_html = _text(entry.get('note', ''))
        if not note_html:
            note_html = escape(
                f'Cidade selecionada para {goal_info["label"]} no horizonte de {horizon_info["label"]}.'
            )
        cards_html.append(
            '<article class="curation-card">'
            '<div class="curation-card-head">'
            f'<h3>{escape(loc_title)}</h3>'
            f'<span class="pill pill-{escape(primary_profile["id"])}">{escape(primary_profile["label"])}</span>'
            '</div>'
            '<div class="curation-tags">'
            f'<span class="tag">{escape(goal_info["short_label"])}</span>'
            f'<span class="tag">{escape(horizon_info["short_label"])}</span>'
            '</div>'
            f'<p class="curation-note">{note_html}</p>'
            f'<ul class="curation-lines">{"".join(lines_list)}</ul>'
            '</article>'
        )

    notes_html = _text(notes)
    if not cards_html and not notes_html and not client_share_url:
        return ''

    body_parts = []
    if cards_html:
        body_parts.append(f'<div class="curation-grid">{"".join(cards_html)}</div>')
    else:
        body_parts.append(
            '<p class="meta">Nenhuma cidade específica foi fixada na curadoria deste rascunho.</p>'
        )

    footer_parts = []
    if notes_html:
        footer_parts.append(
            '<div class="notes-box">'
            '<h3>Síntese geral do astrólogo</h3>'
            f'<p>{notes_html}</p>'
            '</div>'
        )
    if client_share_url:
        footer_parts.append(
            '<div class="share-box">'
            '<strong>Explore seu mapa interativo:</strong> '
            f'<span>{escape(client_share_url)}</span>'
            '</div>'
        )

    return (
        '<section class="page page-break">'
        '<header>'
        '<div>'
        '<h2>Curadoria do Astrólogo · Cidades Selecionadas</h2>'
        '<p class="meta">Seleção validada nas 4 camadas (Intenção, Mapa Natal, Parans e Mapa Relocado)</p>'
        '</div>'
        f'<div class="conventions">Astrocartografia de {escape(person_name)}</div>'
        '</header>'
        f'{"".join(body_parts)}'
        f'{"".join(footer_parts)}'
        '</section>'
    )


def _relocated_pages_html(relocated_charts, person_name, curated_by_id):
    pages = []
    for item in relocated_charts:
        loc = item['location']
        loc_title = ', '.join(filter(None, (loc.get('name'), loc.get('region'), loc.get('country'))))
        cur = curated_by_id.get(loc['id'])
        cur_block = ''
        if cur:
            goal_info = GOALS_BY_ID.get(cur['goal'], GOALS[0])
            horizon_info = HORIZONS.get(cur['horizon'], HORIZONS['moradia'])
            note_text = _text(cur.get('note', ''))
            note_p = f'<p style="margin-top:1.2mm">{note_text}</p>' if note_text else ''
            cur_block = (
                '<div class="curated-summary-bar">'
                f'<strong>{escape(goal_info["label"])}</strong> · '
                f'<span>Horizonte: {escape(horizon_info["label"])}</span>'
                f'{note_p}'
                '</div>'
            )

        nearest = ''.join(
            f'<li>{escape(human_line_label(line["body"], line["angle"]))} '
            f'<span class="dist">({escape(line["line_label"])} · {line["distance_km"]:.1f} km)</span></li>'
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
            f'{cur_block}'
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


def _regional_pages_html(
    astro_data,
    selected_regions,
    maps_dir,
    catalog_path,
    *,
    radius_km,
    country,
    birth_loc,
    relocated_locations,
    person_name,
):
    if not selected_regions:
        return ''
    country_note = f' · País: {escape(country)}' if country else ''
    pages = []
    for idx, region_key in enumerate(selected_regions):
        region_info = REGIONS[region_key]
        regional_svg = render_map_svg(
            astro_data,
            maps_dir,
            bbox=region_info['bbox'],
            scale='50m',
            width=760,
            height=440,
            birth_point=birth_loc,
            relocated_points=relocated_locations,
            title=f"Recorte regional · {region_info['label']}",
            clip_id=f'pdf-clip-region-{idx}',
        )
        nearby_cities = find_nearby_cities(
            astro_data,
            catalog_path,
            radius_km=radius_km,
            country=country,
            bbox=None if country else region_info['bbox'],
        )
        pages.append(
            '<section class="page page-break">'
            '<header>'
            '<div>'
            f'<h2>Recorte regional · {escape(region_info["label"])}</h2>'
            f'<p class="meta">Raio do radar: {radius_km} km (cidades com população &ge; 100.000){country_note}</p>'
            '</div>'
            f'<div class="conventions">Astrocartografia de {escape(person_name)}</div>'
            '</header>'
            '<div class="two-col">'
            '<div>'
            f'<div class="regional-map">{regional_svg}</div>'
            '</div>'
            '<div>'
            '<h3>Radar de cidades próximas às linhas</h3>'
            f'{_radar_table_html(nearby_cities)}'
            '</div>'
            '</div>'
            '</section>'
        )
    return ''.join(pages)


def render_astrocartography_pdf(
    chart,
    appointment,
    draft_data,
    maps_dir,
    catalog_path,
    ephemeris_path,
    *,
    client_share_url=None,
):
    """Monta a prévia HTML (A4 landscape) e renderiza o documento WeasyPrint offline."""
    if chart.get('uncertainty') or not chart.get('utc'):
        raise ValueError('A astrocartografia exige horário exato de nascimento')

    method = draft_data.get('method', 'in_mundo')
    if 'regions' in draft_data:
        selected_regions = validate_regions(draft_data.get('regions'), allow_empty=True)
    else:
        selected_regions = [validate_region(draft_data.get('region', DEFAULT_REGION))]
    bodies = draft_data.get('bodies') or []
    radius_km = int(draft_data.get('radius_km', DEFAULT_RADIUS_KM))
    country = draft_data.get('country') or None
    relocated_ids = draft_data.get('relocated_location_ids') or []
    notes = draft_data.get('notes', '')

    astro_data = calculate_astrocartography(chart, ephemeris_path, method=method, bodies=bodies)
    relocated_locations = resolve_relocated_locations(catalog_path, relocated_ids)
    curated_entries = normalize_curated_cities(
        draft_data.get('curated_cities'),
        relocated_ids=[loc['id'] for loc in relocated_locations],
    )
    curated_by_id = {entry['location_id']: entry for entry in curated_entries}
    birth_loc = chart.get('birth', {}).get('location')

    world_svg = render_map_svg(
        astro_data,
        maps_dir,
        scale='110m',
        birth_point=birth_loc,
        relocated_points=relocated_locations,
        clip_id='pdf-clip-world',
    )
    curation_page = _curation_page_html(
        curated_entries,
        relocated_locations,
        astro_data,
        appointment['name'],
        notes,
        client_share_url=client_share_url,
    )
    regional_pages = _regional_pages_html(
        astro_data,
        selected_regions,
        maps_dir,
        catalog_path,
        radius_km=radius_km,
        country=country,
        birth_loc=birth_loc,
        relocated_locations=relocated_locations,
        person_name=appointment['name'],
    )
    relocated_charts = [
        calculate_relocated_chart(chart, loc, ephemeris_path, astro_data)
        for loc in relocated_locations
    ]

    method_info = METHOD_DESCRIPTIONS[method]
    template = (Path(__file__).parent / 'templates' / 'astrocartography_pdf.html').read_text(encoding='utf-8')
    values = {
        'FONT': font_face_css(),
        'BRAND_CSS': report_branding_css(
            orientation='landscape',
            margin_x_mm=12,
            top_margin_mm=16,
            bottom_margin_mm=13,
            first_bottom_margin_mm=12,
        ),
        'BRAND_BANNER': report_banner_html(compact=True),
        'NAME': escape(appointment['name']),
        'BIRTH': escape(birth_description(appointment['birth_label'])),
        'LOCATION': escape(appointment['location_label'].removesuffix(', Brasil')),
        'METHOD_LABEL': escape(method_info['label']),
        'METHOD_SUMMARY': escape(method_info['summary']),
        'WORLD_SVG': world_svg,
        'BODY_LEGEND': _body_legend_html(astro_data['bodies']),
        'CURATION_PAGE': curation_page,
        'REGIONAL_PAGES': regional_pages,
        'RELOCATED_PAGES': _relocated_pages_html(relocated_charts, appointment['name'], curated_by_id),
    }
    html = re.sub(r'%%([A-Z_]+)%%', lambda match: values[match.group(1)], template)
    colophon = report_colophon_html(compact=True)
    last_section_close = html.rfind('</section>')
    if last_section_close != -1:
        html = html[:last_section_close] + colophon + html[last_section_close:]
    document = HTML(string=html, url_fetcher=_safe_fetch).render()
    return html, document


def export_astrocartography_pdf(
    chart,
    appointment,
    draft_data,
    maps_dir,
    catalog_path,
    ephemeris_path,
    *,
    client_share_url=None,
):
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
        client_share_url=client_share_url,
    )
    return document.write_pdf()
