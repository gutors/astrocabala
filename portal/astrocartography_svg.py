"""Renderizador SVG vetorial offline para mapas astrocartográficos."""

import json
from functools import lru_cache
from html import escape
from pathlib import Path

from portal.astrocartography import BODY_LABELS
from portal.glyphs import planet_bounds

BODY_COLORS = {
    'sun': '#b86e00',
    'moon': '#3b5b8c',
    'mercury': '#6b4c9a',
    'venus': '#1c7c54',
    'mars': '#b8322a',
    'jupiter': '#265c96',
    'saturn': '#495857',
    'uranus': '#0e7490',
    'neptune': '#3749a6',
    'pluto': '#6b2749',
    'north_node': '#8a5a14',
    'south_node': '#5f4b32',
}

ANGLE_STYLES = {
    'MC': {'dash': '', 'width': '1.6'},
    'IC': {'dash': '6,3', 'width': '1.4'},
    'ASC': {'dash': '', 'width': '1.6'},
    'DSC': {'dash': '2.5,2.5', 'width': '1.4'},
}

WORLD_BBOX = (-180.0, 180.0, -66.0, 76.0)


@lru_cache(maxsize=4)
def _load_map_json(path_str):
    path = Path(path_str)
    if not path.is_file():
        raise FileNotFoundError(
            f'Arquivo de mapa offline ausente em {path}. Execute scripts/build_maps.py para gerar data/maps/.'
        )
    return json.loads(path.read_text(encoding='utf-8'))


def load_map_data(maps_dir, scale='110m'):
    """Carrega geometria offline; recortes 50m fazem fallback explícito para world_110m.json."""
    maps_path = Path(maps_dir)
    if scale == '110m':
        return _load_map_json(str(maps_path / 'world_110m.json'))
    path_50 = maps_path / 'world_50m.json'
    if path_50.is_file():
        return _load_map_json(str(path_50))
    path_110 = maps_path / 'world_110m.json'
    if path_110.is_file():
        return _load_map_json(str(path_110))
    raise FileNotFoundError(
        f'Arquivos de mapa offline ausentes em {maps_path}. Execute scripts/build_maps.py para gerar data/maps/.'
    )


def _project(lat, lon, bbox, width, height):
    lon_min, lon_max, lat_min, lat_max = bbox
    x = (lon - lon_min) / (lon_max - lon_min) * width
    y = (lat_max - lat) / (lat_max - lat_min) * height
    return x, y


def _split_antimeridian(points):
    segments = []
    current = []
    for lat, lon in points:
        if current and abs(lon - current[-1][1]) > 180.0:
            prev_lat, prev_lon = current[-1]
            if prev_lon > 0.0 and lon < 0.0:
                lon_unwrapped = lon + 360.0
                edge_out, edge_in = 180.0, -180.0
            else:
                lon_unwrapped = lon - 360.0
                edge_out, edge_in = -180.0, 180.0
            denom = lon_unwrapped - prev_lon
            if abs(denom) > 1e-9:
                t = (edge_out - prev_lon) / denom
                edge_lat = prev_lat + t * (lat - prev_lat)
                current.append((edge_lat, edge_out))
                if len(current) >= 2:
                    segments.append(current)
                current = [(edge_lat, edge_in), (lat, lon)]
            else:
                if len(current) >= 2:
                    segments.append(current)
                current = [(lat, lon)]
        else:
            current.append((lat, lon))
    if len(current) >= 2:
        segments.append(current)
    return segments


def _glyph_svg(body_key, x, y, color, size=12.0):
    path, bounds, units = planet_bounds()[body_key]
    x_min, y_min, x_max, y_max = bounds
    scale = size / units
    tx = x - ((x_min + x_max) / 2.0) * scale
    ty = y + ((y_min + y_max) / 2.0) * scale
    return (
        f'<path fill="{color}" transform="translate({tx:.2f} {ty:.2f}) '
        f'scale({scale:.5f} {-scale:.5f})" d="{path}"/>'
    )


def _label_anchor(points, bbox):
    lon_min, lon_max, lat_min, lat_max = bbox
    inside = [
        (lat, lon)
        for lat, lon in points
        if lon_min <= lon <= lon_max and lat_min <= lat <= lat_max
    ]
    if not inside:
        return None
    return inside[len(inside) // 2]


def _boxes_overlap(box_a, box_b):
    return not (
        box_a[2] < box_b[0]
        or box_a[0] > box_b[2]
        or box_a[3] < box_b[1]
        or box_a[1] > box_b[3]
    )


def _place_radar_label(x, y, label_text, width, height, placed_boxes):
    est_w = max(26.0, len(label_text) * 5.2 + 6.0)
    est_h = 11.5
    candidates = (
        (x + 6.5, y + 3.0, (x + 4.0, y - 7.5, x + 6.5 + est_w, y + 5.0)),
        (x - 6.5 - est_w, y + 3.0, (x - 7.5 - est_w, y - 7.5, x - 4.0, y + 5.0)),
        (x - est_w / 2.0, y - 7.0, (x - est_w / 2.0 - 2.0, y - 7.0 - est_h, x + est_w / 2.0 + 2.0, y - 4.5)),
        (x - est_w / 2.0, y + 13.0, (x - est_w / 2.0 - 2.0, y + 3.5, x + est_w / 2.0 + 2.0, y + 3.5 + est_h)),
    )
    for tx, ty, box in candidates:
        if box[0] < 4.0 or box[2] > width - 4.0 or box[1] < 4.0 or box[3] > height - 4.0:
            continue
        if any(_boxes_overlap(box, existing) for existing in placed_boxes):
            continue
        placed_boxes.append(box)
        return tx, ty
    return None


def render_map_svg(
    astro_data,
    maps_dir,
    *,
    bbox=WORLD_BBOX,
    scale='110m',
    width=960,
    height=460,
    birth_point=None,
    relocated_points=None,
    radar_points=None,
    title='Mapa astrocartográfico mundial',
    clip_id='map-clip',
):
    """Renderiza SVG vetorial offline a partir das linhas calculadas e geometria Natural Earth."""
    map_data = load_map_data(maps_dir, scale=scale)
    lon_min, lon_max, lat_min, lat_max = bbox

    land_paths = []
    for feature in map_data.get('features', []):
        for polygon in feature.get('polygons', []):
            lons = [pt[0] for pt in polygon]
            lats = [pt[1] for pt in polygon]
            if max(lons) < lon_min or min(lons) > lon_max or max(lats) < lat_min or min(lats) > lat_max:
                continue
            parts = []
            for idx, (lon, lat) in enumerate(polygon):
                x, y = _project(lat, lon, bbox, width, height)
                cmd = 'M' if idx == 0 else 'L'
                parts.append(f'{cmd}{x:.1f},{y:.1f}')
            parts.append('Z')
            land_paths.append(''.join(parts))

    grid_lines = []
    for lat in range(-60, 80, 30):
        if lat_min <= lat <= lat_max:
            _, y = _project(lat, lon_min, bbox, width, height)
            stroke = '#a4bab1' if lat == 0 else '#d5e0db'
            grid_lines.append(
                f'<line x1="0" y1="{y:.1f}" x2="{width}" y2="{y:.1f}" stroke="{stroke}" stroke-width="0.8"/>'
            )
    for lon in range(-150, 181, 30):
        if lon_min <= lon <= lon_max:
            x, _ = _project(lat_min, lon, bbox, width, height)
            stroke = '#a4bab1' if lon == 0 else '#d5e0db'
            grid_lines.append(
                f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{height}" stroke="{stroke}" stroke-width="0.8"/>'
            )

    line_elements = []
    label_elements = []
    for idx, line in enumerate(astro_data.get('lines', [])):
        body = line['body']
        angle = line['angle']
        color = BODY_COLORS.get(body, '#245c4a')
        style = ANGLE_STYLES.get(angle, {'dash': '', 'width': '1.4'})
        dash_attr = f' stroke-dasharray="{style["dash"]}"' if style['dash'] else ''
        for segment in _split_antimeridian(line.get('points', [])):
            pts_str = ' '.join(
                f'{_project(lat, lon, bbox, width, height)[0]:.1f},{_project(lat, lon, bbox, width, height)[1]:.1f}'
                for lat, lon in segment
            )
            label_text = f'{BODY_LABELS.get(body, body)} · {angle}'
            line_elements.append(
                f'<polyline fill="none" stroke="{color}" stroke-width="{style["width"]}"'
                f'{dash_attr} points="{pts_str}"><title>{escape(label_text)}</title></polyline>'
            )

        anchor = _label_anchor(line.get('points', []), bbox)
        if anchor is not None:
            ax, ay = _project(anchor[0], anchor[1], bbox, width, height)
            offset_y = ((idx % 4) - 1.5) * 8.0
            ly = max(14.0, min(height - 14.0, ay + offset_y))
            lx = max(16.0, min(width - 28.0, ax))
            label_elements.append(
                f'<g class="line-label">'
                f'<rect x="{lx - 9:.1f}" y="{ly - 8:.1f}" width="38" height="15" rx="3" '
                f'fill="#ffffff" fill-opacity="0.86" stroke="{color}" stroke-width="0.7"/>'
                f'{_glyph_svg(body, lx - 1.0, ly - 0.5, color, size=10.5)}'
                f'<text x="{lx + 6:.1f}" y="{ly + 2.8:.1f}" font-size="8.5" font-weight="700" '
                f'font-family="system-ui, sans-serif" fill="{color}">{escape(angle)}</text>'
                f'</g>'
            )

    zenith_elements = []
    for zenith in astro_data.get('zeniths', []):
        zlat = float(zenith['latitude'])
        zlon = float(zenith['longitude'])
        if lon_min <= zlon <= lon_max and lat_min <= zlat <= lat_max:
            zx, zy = _project(zlat, zlon, bbox, width, height)
            body = zenith['body']
            color = BODY_COLORS.get(body, '#245c4a')
            zlabel = escape(zenith.get('label', f'Zênite de {BODY_LABELS.get(body, body)}'))
            zenith_elements.append(
                f'<g class="zenith-marker" data-body="{escape(body)}">'
                f'<title>{zlabel}</title>'
                f'<circle cx="{zx:.1f}" cy="{zy:.1f}" r="10.5" fill="none" stroke="{color}" '
                f'stroke-width="0.9" stroke-dasharray="2,2" opacity="0.75"/>'
                f'<circle cx="{zx:.1f}" cy="{zy:.1f}" r="7.5" fill="#ffffff" fill-opacity="0.94" '
                f'stroke="{color}" stroke-width="1.6"/>'
                f'{_glyph_svg(body, zx, zy - 0.5, color, size=10.5)}'
                f'</g>'
            )

    marker_elements = []
    placed_boxes = []
    priority_ids = set()
    priority_coords = []

    if birth_point:
        blat, blon = birth_point['latitude'], birth_point['longitude']
        if birth_point.get('id'):
            priority_ids.add(str(birth_point['id']))
        priority_coords.append((float(blat), float(blon)))
        if lon_min <= blon <= lon_max and lat_min <= blat <= lat_max:
            bx, by = _project(blat, blon, bbox, width, height)
            bname_raw = str(birth_point.get('name', 'Nascimento'))
            bname = escape(bname_raw)
            est_w = max(28.0, len(bname_raw) * 5.8 + 6.0)
            placed_boxes.append((bx - 6.0, by - 7.0, bx + 7.0 + est_w, by + 7.0))
            marker_elements.append(
                f'<g class="birth-marker">'
                f'<rect x="{bx + 5.0:.1f}" y="{by - 6.8:.1f}" width="{est_w:.1f}" height="12.5" rx="2.5" '
                f'fill="#f7f5ec" fill-opacity="0.88"/>'
                f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="4.5" fill="#183e33" stroke="#ffffff" stroke-width="1.5"/>'
                f'<text x="{bx + 7:.1f}" y="{by + 3:.1f}" font-size="10" font-weight="700" '
                f'font-family="system-ui, sans-serif" fill="#183e33">{bname}</text>'
                f'</g>'
            )

    for rel in relocated_points or []:
        rlat, rlon = rel['latitude'], rel['longitude']
        if rel.get('id'):
            priority_ids.add(str(rel['id']))
        priority_coords.append((float(rlat), float(rlon)))
        if lon_min <= rlon <= lon_max and lat_min <= rlat <= lat_max:
            rx, ry = _project(rlat, rlon, bbox, width, height)
            rname_raw = str(rel['name'])
            rname = escape(rname_raw)
            est_w = max(28.0, len(rname_raw) * 5.8 + 6.0)
            placed_boxes.append((rx - 6.0, ry - 7.0, rx + 7.0 + est_w, ry + 7.0))
            marker_elements.append(
                f'<g class="relocated-marker">'
                f'<rect x="{rx + 5.0:.1f}" y="{ry - 6.8:.1f}" width="{est_w:.1f}" height="12.5" rx="2.5" '
                f'fill="#f7f5ec" fill-opacity="0.88"/>'
                f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="4.5" fill="#b77b18" stroke="#ffffff" stroke-width="1.5"/>'
                f'<text x="{rx + 7:.1f}" y="{ry + 3:.1f}" font-size="10" font-weight="700" '
                f'font-family="system-ui, sans-serif" fill="#7c4f07">{rname}</text>'
                f'</g>'
            )

    radar_dot_elements = []
    radar_label_elements = []
    seen_radar_ids = set()
    for city in radar_points or []:
        cid = str(city.get('id') or '')
        if cid and (cid in priority_ids or cid in seen_radar_ids):
            continue
        clat = float(city['latitude'])
        clon = float(city['longitude'])
        if not (lon_min <= clon <= lon_max and lat_min <= clat <= lat_max):
            continue
        if any(abs(clat - plat) < 0.02 and abs(clon - plon) < 0.02 for plat, plon in priority_coords):
            continue
        if cid:
            seen_radar_ids.add(cid)
        cx, cy = _project(clat, clon, bbox, width, height)
        cname_raw = str(city.get('name') or '')
        cname = escape(cname_raw)
        radar_dot_elements.append(
            f'<g class="radar-marker" data-city-id="{escape(cid)}">'
            f'<title>{cname}</title>'
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.1" fill="#234e6f" stroke="#ffffff" stroke-width="1.1"/>'
            f'</g>'
        )
        label_pos = _place_radar_label(cx, cy, cname_raw, width, height, placed_boxes) if cname_raw else None
        if label_pos is not None:
            tx, ty = label_pos
            label_w = max(22.0, len(cname_raw) * 4.9 + 5.0)
            radar_label_elements.append(
                f'<g class="radar-label" data-city-id="{escape(cid)}">'
                f'<rect x="{tx - 2.0:.1f}" y="{ty - 8.2:.1f}" width="{label_w:.1f}" height="10.8" rx="2" '
                f'fill="#f7f5ec" fill-opacity="0.88"/>'
                f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="8.5" font-weight="600" '
                f'font-family="system-ui, sans-serif" fill="#1d3d57">{cname}</text>'
                f'</g>'
            )
    radar_marker_elements = radar_dot_elements + radar_label_elements

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="100%" role="img" aria-label="{escape(title)}">'
        f'<defs><clipPath id="{escape(clip_id)}"><rect x="0" y="0" width="{width}" height="{height}"/></clipPath></defs>'
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#e9f2f5" stroke="#b9cbc3" stroke-width="1"/>'
        f'<g clip-path="url(#{escape(clip_id)})">'
        f'{"".join(grid_lines)}'
        f'<path d="{" ".join(land_paths)}" fill="#f7f5ec" stroke="#9ab0a6" stroke-width="0.7"/>'
        f'{"".join(line_elements)}'
        f'{"".join(zenith_elements)}'
        f'{"".join(label_elements)}'
        f'{"".join(radar_marker_elements)}'
        f'{"".join(marker_elements)}'
        f'</g>'
        f'</svg>'
    )
