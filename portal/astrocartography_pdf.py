"""Renderização HTML (A4 landscape) e exportação PDF offline da Astrocartografia."""

import math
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
    find_radar_cities,
    inspect_city_lines,
    resolve_relocated_locations,
    validate_region,
    validate_regions,
)
from portal.astrocartography_interpretations import describe_line, intensity_label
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
from portal.glyphs import PLANET_CODEPOINTS, planet_icon, zodiac_icon
from portal.pdf import _safe_fetch
from portal.relocated_transits import (
    evaluate_relocated_transits,
    has_client_visible_transits,
)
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


def _radar_table_html(nearby_cities, *, mode='lines'):
    if not nearby_cities:
        return '<p class="meta">Nenhuma cidade com população &ge; 100.000 encontrada dentro do raio selecionado.</p>'
    rows = []
    if mode == 'location':
        for city in nearby_cities[:14]:
            region_country = ', '.join(filter(None, (city.get('region'), city.get('country'))))
            rows.append(
                f'<tr>'
                f'<td>{escape(city["name"])}</td>'
                f'<td>{escape(region_country)}</td>'
                f'<td class="num">{city["distance_km"]:.1f} km</td>'
                f'</tr>'
            )
        return (
            '<table><thead><tr><th>Cidade</th><th>Região / País</th>'
            '<th class="num">Distância do local</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
        )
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
        '<p class="meta">Seleção validada nas 3 etapas (Mapa Natal, Linhas/Parans e Mapa Relocado)</p>'
        '</div>'
        f'<div class="conventions">Astrocartografia de {escape(person_name)}</div>'
        '</header>'
        f'{"".join(body_parts)}'
        f'{"".join(footer_parts)}'
        '</section>'
    )


ELEMENT_COLORS = {
    'fire': '#ae352d',
    'earth': '#1b6644',
    'air': '#725204',
    'water': '#205c96',
    'neutral': '#465e58',
}


def _zodiac_svg(sign_glyph, element):
    clean = str(sign_glyph or '').replace('\ufe0e', '').strip()
    if not clean:
        return ''
    color = ELEMENT_COLORS.get(element, '#465e58')
    try:
        return zodiac_icon(clean, color)
    except KeyError:
        return escape(clean)


def _planet_svg(body_key):
    if body_key in PLANET_CODEPOINTS:
        return planet_icon(body_key, '#183e33')
    return ''


def _sign_badge_html(sign_info, fallback_label):
    if not sign_info:
        return f'<span>{escape(fallback_label)}</span>'
    element = sign_info.get('element') or 'neutral'
    icon = _zodiac_svg(sign_info.get('sign_glyph'), element)
    return (
        f'<span class="sign-badge is-{escape(element)}">'
        f'<span class="sign-sym">{icon}</span>'
        f'<span>{escape(sign_info["sign_name"])}</span>'
        f'<span class="sign-deg">{escape(sign_info["degree"])}</span>'
        '</span>'
    )


def _format_coords_pt(lat, lon):
    lat_dir = 'N' if float(lat) >= 0 else 'S'
    lon_dir = 'L' if float(lon) >= 0 else 'O'
    lat_str = f'{abs(float(lat)):.3f}'.replace('.', ',')
    lon_str = f'{abs(float(lon)):.3f}'.replace('.', ',')
    return f'{lat_str}° {lat_dir}, {lon_str}° {lon_dir}'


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

        nearest_rows = []
        for line in (item.get('nearest_lines') or [])[:5]:
            strong_cls = ' is-strong' if float(line['distance_km']) <= 250.0 else ''
            raw_intensity = intensity_label(line['distance_km'])
            short_intensity = (
                raw_intensity.split('(')[0].replace('Influência ', '').strip().capitalize()
                if raw_intensity
                else ''
            )
            intensity_suffix = f' · {escape(short_intensity)}' if short_intensity else ''
            nearest_rows.append(
                f'<li class="relocated-line-row{strong_cls}">'
                f'<span class="relocated-line-dist">{line["distance_km"]:.1f} km{intensity_suffix}</span>'
                f'<strong>{escape(line["line_label"])}</strong> '
                f'<span class="line-human">· {escape(human_line_label(line["body"], line["angle"]))}</span>'
                '</li>'
            )
        if nearest_rows:
            nearest_block = f'<ul class="nearest-list">{"".join(nearest_rows)}</ul>'
        else:
            nearest_block = '<p class="meta" style="margin-bottom:2.5mm">Nenhuma linha ativa dentro de 1000 km.</p>'

        positions_rows = []
        for pos in item['positions']:
            p_icon = _planet_svg(pos.get('key'))
            p_icon_html = f'<span class="planet-sym">{p_icon}</span> ' if p_icon else ''
            el = pos.get('element') or 'neutral'
            z_icon = _zodiac_svg(pos.get('sign_glyph'), el)
            retro = ' ℞' if pos.get('retrograde') else ''
            if pos.get('sign_name') and pos.get('degree'):
                sign_html = (
                    f'<span class="sign-text is-{escape(el)}">'
                    f'<span class="sign-sym">{z_icon}</span> '
                    f'{escape(pos["sign_name"])} {escape(pos["degree"])}{retro}'
                    '</span>'
                )
            else:
                sign_html = escape(pos['formatted'])
            positions_rows.append(
                '<div class="position-row">'
                f'<strong>{p_icon_html}{escape(pos["label"])}:</strong> {sign_html}'
                '</div>'
            )

        house_axes = item.get('house_axes') or []
        if house_axes:
            houses_rows = []
            for axis in house_axes:
                tag = f' <span class="axis-tag">({escape(axis["angle_tag"])})</span>' if axis.get('angle_tag') else ''
                el_a = axis.get('sign_a_element') or 'neutral'
                el_b = axis.get('sign_b_element') or 'neutral'
                icon_a = _zodiac_svg(axis.get('sign_a_glyph'), el_a)
                icon_b = _zodiac_svg(axis.get('sign_b_glyph'), el_b)
                houses_rows.append(
                    '<div class="house-axis-row">'
                    f'<strong>{escape(axis["axis_label"])}{tag}:</strong> '
                    '<span class="house-axis-signs">'
                    f'<span class="sign-text is-{escape(el_a)}"><span class="sign-sym">{icon_a}</span> {escape(axis["sign_a"])}</span>'
                    ' <span class="axis-sep">/</span> '
                    f'<span class="sign-text is-{escape(el_b)}"><span class="sign-sym">{icon_b}</span> {escape(axis["sign_b"])}</span>'
                    f' <span class="axis-deg">· {escape(axis["degree"])}</span>'
                    '</span>'
                    '</div>'
                )
            houses_heading = 'Eixos das casas'
        else:
            houses_rows = [
                f'<div class="house-axis-row"><strong>Casa {idx}:</strong> {escape(cusp)}</div>'
                for idx, cusp in enumerate(item['houses_formatted'], start=1)
            ]
            houses_heading = 'Cúspides das casas'

        asc_badge = _sign_badge_html(item.get('ascendant_info'), item['ascendant_label'])
        mc_badge = _sign_badge_html(item.get('midheaven_info'), item['midheaven_label'])
        coords_pt = _format_coords_pt(loc['latitude'], loc['longitude'])

        pages.append(
            '<section class="page page-break">'
            '<header>'
            f'<div><h2>Mapa relocado · {escape(loc_title)}</h2>'
            f'<p class="meta">Mesmo instante UTC do nascimento · Coordenadas: {escape(coords_pt)}</p></div>'
            f'<div class="conventions">Astrocartografia de {escape(person_name)}</div>'
            '</header>'
            f'{cur_block}'
            '<div class="relocated-grid">'
            f'<div class="wheel-col"><div class="wheel-box">{item["wheel_svg"]}</div></div>'
            '<div class="info-col">'
            '<div class="angles-highlight">'
            f'<div class="angle-row"><strong>Ascendente relocado:</strong> {asc_badge}</div>'
            f'<div class="angle-row"><strong>Meio do Céu relocado:</strong> {mc_badge}</div>'
            '</div>'
            '<h3>Linhas mais próximas (até 1000 km)</h3>'
            f'{nearest_block}'
            '<div class="compact-lists">'
            f'<div class="compact-col"><h3>Posições</h3><div class="positions-list">{"".join(positions_rows)}</div></div>'
            f'<div class="compact-col"><h3>{houses_heading}</h3><div class="house-axes-list">{"".join(houses_rows)}</div></div>'
            '</div>'
            '</div>'
            '</div>'
            '</section>'
        )
    return ''.join(pages)


CITY_CROP_CLUSTER_KM = 1200.0
CITY_CROP_ASPECT = 760.0 / 440.0


def _haversine_km(lat1, lon1, lat2, lon2):
    """Distância geodésica aproximada em km entre duas coordenadas."""
    r = 6371.0
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    dphi = math.radians(float(lat2) - float(lat1))
    dlambda = math.radians(float(lon2) - float(lon1))
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(dlambda / 2.0) ** 2)
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _format_cluster_title(cities):
    """Formata título legível para um recorte de 1 ou mais cidades agrupadas."""
    if len(cities) == 1:
        city = cities[0]
        name = str(city.get('name') or '').strip()
        region = str(city.get('region') or '').strip()
        country = str(city.get('country') or '').strip()
        parts = [name]
        if region and region.lower() != name.lower():
            parts.append(region)
        elif country and country.lower() != name.lower():
            parts.append(country)
        return ', '.join(parts)
    names = [city['name'] for city in cities]
    if len(names) == 2:
        return f'{names[0]} e {names[1]}'
    return ', '.join(names[:-1]) + f' e {names[-1]}'


def _cluster_bbox(cities):
    """Calcula recorte (lon_min, lon_max, lat_min, lat_max) centrado no grupo de cidades."""
    lats = [float(city['latitude']) for city in cities]
    lons = [float(city['longitude']) for city in cities]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)

    mid_lat = (min_lat + max_lat) / 2.0
    mid_lon = (min_lon + max_lon) / 2.0

    pad_lat = max(7.5, (max_lat - min_lat) * 0.45)
    pad_lon = max(13.0, (max_lon - min_lon) * 0.45)

    lat_span = max(16.0, (max_lat - min_lat) + 2.0 * pad_lat)
    lon_span = max(28.0, (max_lon - min_lon) + 2.0 * pad_lon)

    if (lon_span / lat_span) < CITY_CROP_ASPECT:
        lon_span = lat_span * CITY_CROP_ASPECT
    else:
        lat_span = lon_span / CITY_CROP_ASPECT

    lon_min = max(-180.0, mid_lon - lon_span / 2.0)
    lon_max = min(180.0, mid_lon + lon_span / 2.0)
    lat_min = max(-82.0, mid_lat - lat_span / 2.0)
    lat_max = min(82.0, mid_lat + lat_span / 2.0)
    return (
        round(lon_min, 2),
        round(lon_max, 2),
        round(lat_min, 2),
        round(lat_max, 2),
    )


def build_city_regional_crops(relocated_locations, *, cluster_km=CITY_CROP_CLUSTER_KM):
    """Agrupa cidades próximas (<= cluster_km) e calcula o recorte regional de cada grupo."""
    locations = list(relocated_locations or [])
    if not locations:
        return []

    visited = [False] * len(locations)
    crops = []
    for idx in range(len(locations)):
        if visited[idx]:
            continue
        queue = [idx]
        visited[idx] = True
        cluster_indices = []
        while queue:
            current = queue.pop(0)
            cluster_indices.append(current)
            c_lat = locations[current]['latitude']
            c_lon = locations[current]['longitude']
            for other in range(len(locations)):
                if visited[other]:
                    continue
                dist = _haversine_km(
                    c_lat,
                    c_lon,
                    locations[other]['latitude'],
                    locations[other]['longitude'],
                )
                if dist <= cluster_km:
                    visited[other] = True
                    queue.append(other)
        cluster_indices.sort()
        cluster_cities = [locations[i] for i in cluster_indices]
        crops.append({
            'title': _format_cluster_title(cluster_cities),
            'cities': cluster_cities,
            'bbox': _cluster_bbox(cluster_cities),
        })
    return crops


def _city_crop_pages_html(
    astro_data,
    relocated_locations,
    maps_dir,
    catalog_path,
    *,
    radius_km,
    birth_loc,
    person_name,
):
    """Renderiza páginas de recorte regional com zoom automático nas cidades selecionadas."""
    crops = build_city_regional_crops(relocated_locations)
    if not crops:
        return ''
    pages = []
    for idx, crop in enumerate(crops):
        reference_points = [
            (city['latitude'], city['longitude'])
            for city in crop['cities']
        ]
        exclude_ids = {city['id'] for city in crop['cities']}
        nearby_cities, radar_mode = find_radar_cities(
            astro_data,
            catalog_path,
            radius_km=radius_km,
            country=None,
            bbox=crop['bbox'],
            reference_points=reference_points,
            exclude_ids=exclude_ids,
            fallback_limit=14,
        )
        regional_svg = render_map_svg(
            astro_data,
            maps_dir,
            bbox=crop['bbox'],
            scale='50m',
            width=760,
            height=440,
            birth_point=birth_loc,
            relocated_points=relocated_locations,
            radar_points=nearby_cities[:14],
            title=f"Recorte regional · {crop['title']}",
            clip_id=f'pdf-clip-city-crop-{idx}',
        )
        city_count_note = (
            'Zoom automático centrado na cidade selecionada'
            if len(crop['cities']) == 1
            else f'Zoom automático agrupando {len(crop["cities"])} cidades selecionadas próximas'
        )
        if radar_mode == 'location':
            radar_heading = 'Cidades próximas ao local selecionado'
            radar_subnote = (
                f'<p class="meta" style="margin:0 0 2mm">'
                f'Sem linha ativa no raio de {radius_km} km — cidades com população &ge; 100.000 mais próximas.'
                f'</p>'
            )
        else:
            radar_heading = 'Radar de cidades próximas às linhas'
            radar_subnote = ''
        pages.append(
            '<section class="page page-break">'
            '<header>'
            '<div>'
            f'<h2>Recorte regional · {escape(crop["title"])}</h2>'
            f'<p class="meta">{city_count_note} · Raio do radar: {radius_km} km (população &ge; 100.000)</p>'
            '</div>'
            f'<div class="conventions">Astrocartografia de {escape(person_name)}</div>'
            '</header>'
            '<div class="two-col">'
            '<div>'
            f'<div class="regional-map">{regional_svg}</div>'
            '</div>'
            '<div>'
            f'<h3>{radar_heading}</h3>'
            f'{radar_subnote}'
            f'{_radar_table_html(nearby_cities, mode=radar_mode)}'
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
        nearby_cities = find_nearby_cities(
            astro_data,
            catalog_path,
            radius_km=radius_km,
            country=country,
            bbox=None if country else region_info['bbox'],
        )
        regional_svg = render_map_svg(
            astro_data,
            maps_dir,
            bbox=region_info['bbox'],
            scale='50m',
            width=760,
            height=440,
            birth_point=birth_loc,
            relocated_points=relocated_locations,
            radar_points=nearby_cities[:14],
            title=f"Recorte regional · {region_info['label']}",
            clip_id=f'pdf-clip-region-{idx}',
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


def _relocated_transits_page_html(
    chart,
    appointment,
    relocated_locations,
    curated_by_id,
    transit_state,
    astro_data,
    ephemeris_path,
    relocated_charts_by_id,
):
    """Renderiza seção editorial opcional de Trânsitos sobre os Mapas Relocados."""
    loc_ids = [loc['id'] for loc in (relocated_locations or [])]
    if not transit_state or not has_client_visible_transits({'relocated_transits': transit_state}, relocated_ids=loc_ids):
        return ''

    rt_data = evaluate_relocated_transits(
        chart,
        relocated_locations,
        ephemeris_path,
        curated_by_id=curated_by_id,
        transit_state=transit_state,
        astro_data=astro_data,
        include_svg=True,
        compact_svg=True,
        only_client_visible=True,
        relocated_charts_by_id=relocated_charts_by_id,
    )
    active_cities = rt_data.get('cities') or []
    if not active_cities:
        return ''

    city_blocks = []
    for city in active_cities:
        selected_hits = city.get('included_angle_hits') or []
        if not city.get('houses_available'):
            rows_html = (
                '<tr><td colspan="3" style="color:#465e58">'
                'Casas Placidus indisponíveis para latitude polar (|lat| &ge; 66,5&deg;).'
                '</td></tr>'
            )
        elif selected_hits:
            rows = []
            for hit in selected_hits:
                retro = ' ℞' if hit.get('retrograde') else ''
                natal_cross = hit.get('natal_aspects') or []
                natal_suffix = ''
                if natal_cross:
                    natal_labels = ', '.join(escape(na['label']) for na in natal_cross)
                    natal_suffix = (
                        f'<br><span style="font-size:8pt;color:#465e58">'
                        f'Cruza mapa natal: {natal_labels}</span>'
                    )
                rows.append(
                    '<tr>'
                    f'<td style="white-space:nowrap"><strong>{escape(hit["planet_glyph"])} '
                    f'{escape(hit["planet_name"])}{retro} {escape(hit["aspect_glyph"])} '
                    f'{escape(hit["angle_short"])}</strong></td>'
                    f'<td class="num">{escape(hit["orb_br"])}&deg;</td>'
                    f'<td>{escape(hit["client_summary"])}{natal_suffix}</td>'
                    '</tr>'
                )
            rows_html = ''.join(rows)
        else:
            rows_html = (
                '<tr><td colspan="3" style="color:#465e58">'
                f'Sem conjunções nos ângulos relocados (≤ 2&deg;) para {escape(city["date_br"])} — '
                'janela limpa e fiel ao mapa relocado natal.'
                '</td></tr>'
            )

        natal_lines_str = ' · '.join(escape(line) for line in (city.get('natal_lines') or []))
        lines_suffix = f' · {natal_lines_str}' if natal_lines_str else ''
        wheel_html = (
            f'<div class="rt-pdf-wheel">{city["biwheel_svg"]}</div>'
            if city.get('biwheel_svg')
            else '<div class="rt-pdf-wheel" style="font-size:8pt;color:#465e58;padding:4mm">Bi-Wheel indisponível</div>'
        )
        note_text = _text(city.get('timing_note')) or escape(city['verdict']['client_summary'])
        country_suffix = f' · {escape(city["country"])}' if city.get('country') else ''

        city_blocks.append(
            '<div class="rt-pdf-city">'
            '<div class="rt-pdf-city-head">'
            f'<h3>{escape(city["city_label"])}{country_suffix}</h3>'
            f'<span class="pill pill-{escape(city["verdict"]["status"])}">'
            f'{escape(city["verdict"]["pill_label"])} · {escape(city["date_br"])}</span>'
            '</div>'
            '<p class="rt-pdf-city-meta">'
            f'Objetivo: <strong>{escape(city["goal_label"])}</strong> · '
            f'Horizonte: <strong>{escape(city["horizon_label"])}</strong>{lines_suffix}'
            '</p>'
            '<div class="rt-pdf-city-grid">'
            f'{wheel_html}'
            '<div>'
            '<table>'
            '<thead><tr><th>Trânsito local</th><th class="num">Orbe</th><th>Leitura prática</th></tr></thead>'
            f'<tbody>{rows_html}</tbody>'
            '</table>'
            '<div class="rt-pdf-note">'
            f'<strong>Orientação de timing ({escape(city["month_year"])}):</strong> {note_text}'
            '</div>'
            '</div>'
            '</div>'
            '</div>'
        )

    return (
        '<section class="page page-break">'
        '<header>'
        '<div>'
        '<h2>Trânsitos sobre os Mapas Relocados</h2>'
        f'<p class="meta">{escape(appointment["name"])} · Data global base: {escape(rt_data["global_date_br"])}</p>'
        '</div>'
        '<div class="conventions">Curadoria temporal · Swiss Ephemeris</div>'
        '</header>'
        f'{"".join(city_blocks)}'
        '</section>'
    )


def render_astrocartography_pdf(
    chart,
    appointment,
    draft_data,
    maps_dir,
    catalog_path,
    ephemeris_path,
    *,
    client_share_url=None,
    relocated_transits=None,
    brand=None,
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
    include_city_crops = bool(draft_data.get('include_city_crops', False))
    city_crop_pages = (
        _city_crop_pages_html(
            astro_data,
            relocated_locations,
            maps_dir,
            catalog_path,
            radius_km=radius_km,
            birth_loc=birth_loc,
            person_name=appointment['name'],
        )
        if include_city_crops
        else ''
    )
    regional_pages = city_crop_pages + _regional_pages_html(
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
    effective_relocated_transits = (
        relocated_transits
        if relocated_transits is not None
        else draft_data.get('relocated_transits')
    )
    relocated_transits_page = _relocated_transits_page_html(
        chart,
        appointment,
        relocated_locations,
        curated_by_id,
        effective_relocated_transits,
        astro_data,
        ephemeris_path,
        {item['location']['id']: item for item in relocated_charts},
    )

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
            brand=brand,
        ),
        'BRAND_BANNER': report_banner_html(compact=True, brand=brand),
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
        'RELOCATED_TRANSITS_PAGE': relocated_transits_page,
    }
    html = re.sub(r'%%([A-Z_]+)%%', lambda match: values[match.group(1)], template)
    colophon = report_colophon_html(compact=True, brand=brand)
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
    brand=None,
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
        brand=brand,
    )
    return document.write_pdf()
