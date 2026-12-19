"""Motor de cálculo astrocartográfico offline (In Mundo e Zodiacal) via Swiss Ephemeris."""

import json
import math
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from portal.domain import sign_for_longitude
from portal.glyphs import PLANET_CODEPOINTS
from portal.locations import get_location, list_cities_by_population
from portal.natal import EphemerisError, calculate_instant
from portal.report import POINT_LABELS
from portal.wheel import wheel_svg

DEFAULT_BODIES = (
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
ALL_BODIES = DEFAULT_BODIES + ('north_node', 'south_node')
BODY_LABELS = {
    'sun': 'Sol',
    'moon': 'Lua',
    'mercury': 'Mercúrio',
    'venus': 'Vênus',
    'mars': 'Marte',
    'jupiter': 'Júpiter',
    'saturn': 'Saturno',
    'uranus': 'Urano',
    'neptune': 'Netuno',
    'pluto': 'Plutão',
    'north_node': 'Nodo Norte',
    'south_node': 'Nodo Sul',
}
BODY_SYMBOLS = {
    body_key: chr(PLANET_CODEPOINTS[body_key])
    for body_key in ALL_BODIES
    if body_key in PLANET_CODEPOINTS
}
SIGN_META_BY_ID = {
    'aries': {'glyph': '♈\ufe0e', 'element': 'fire'},
    'taurus': {'glyph': '♉\ufe0e', 'element': 'earth'},
    'gemini': {'glyph': '♊\ufe0e', 'element': 'air'},
    'cancer': {'glyph': '♋\ufe0e', 'element': 'water'},
    'leo': {'glyph': '♌\ufe0e', 'element': 'fire'},
    'virgo': {'glyph': '♍\ufe0e', 'element': 'earth'},
    'libra': {'glyph': '♎\ufe0e', 'element': 'air'},
    'scorpio': {'glyph': '♏\ufe0e', 'element': 'water'},
    'sagittarius': {'glyph': '♐\ufe0e', 'element': 'fire'},
    'capricorn': {'glyph': '♑\ufe0e', 'element': 'earth'},
    'aquarius': {'glyph': '♒\ufe0e', 'element': 'air'},
    'pisces': {'glyph': '♓\ufe0e', 'element': 'water'},
}
ANGLE_LABELS = {
    'MC': 'Meio do Céu',
    'IC': 'Fundo do Céu',
    'ASC': 'Ascendente',
    'DSC': 'Descendente',
}
METHODS = ('in_mundo', 'zodiacal')
METHOD_DESCRIPTIONS = {
    'in_mundo': {
        'label': 'In Mundo (Clássico / Astro.com)',
        'summary': (
            'Usa a posição física real do astro no céu (com sua latitude eclíptica). '
            'É o padrão clássico do Astro.com para mapas astrocartográficos mundiais.'
        ),
    },
    'zodiacal': {
        'label': 'Zodiacal (Projeção na Eclíptica)',
        'summary': (
            'Projeta os astros exatamente sobre o plano da eclíptica (latitude 0°). '
            'Ideal quando você quer correspondência 1:1 com os graus das cúspides no mapa relocado.'
        ),
    },
}

DEFAULT_REGION = 'south_america'
REGIONS = {
    'south_america': {
        'label': 'América do Sul / Brasil',
        'bbox': (-85.0, -30.0, -58.0, 15.0),
    },
    'europe': {
        'label': 'Europa',
        'bbox': (-15.0, 45.0, 34.0, 72.0),
    },
    'north_america': {
        'label': 'América do Norte',
        'bbox': (-135.0, -55.0, 14.0, 62.0),
    },
    'asia_oceania': {
        'label': 'Ásia / Oceania',
        'bbox': (60.0, 180.0, -48.0, 56.0),
    },
}
EARTH_RADIUS_KM = 6371.0
DEFAULT_RADIUS_KM = 150
MIN_RADIUS_KM = 10
MAX_RADIUS_KM = 1000
MAX_INFLUENCE_DISTANCE_KM = 1000.0
MAX_RELOCATED_CITIES = 4


@lru_cache(maxsize=1)
def _sign_names_pt():
    path = Path(__file__).resolve().parent.parent / 'signs_dictionary.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    return {item['id']: item['sign_name_pt'] for item in data['signs']}


def format_degree_pt(longitude):
    """Formata longitude eclíptica em signo em português, grau e minuto."""
    lon = longitude % 360.0
    sign_id = sign_for_longitude(lon)
    sign_name = _sign_names_pt()[sign_id]
    minutes = min(1799, int((lon % 30.0) * 60 + 0.5))
    return f'{sign_name} {minutes // 60:02d}°{minutes % 60:02d}′'


def sign_info_for_longitude(longitude):
    """Retorna metadados estruturados (signo, símbolo, elemento e grau) para uma longitude."""
    lon = longitude % 360.0
    sign_id = sign_for_longitude(lon)
    sign_name = _sign_names_pt()[sign_id]
    meta = SIGN_META_BY_ID.get(sign_id, {'glyph': '', 'element': 'neutral'})
    minutes = min(1799, int((lon % 30.0) * 60 + 0.5))
    degree = f'{minutes // 60:02d}°{minutes % 60:02d}′'
    return {
        'sign_id': sign_id,
        'sign_name': sign_name,
        'sign_glyph': meta['glyph'],
        'element': meta['element'],
        'degree': degree,
        'label': f'{sign_name} {degree}',
    }


def normalize_longitude(lon):
    """Normaliza longitude geográfica para o intervalo [-180, 180)."""
    return ((lon + 180.0) % 360.0) - 180.0


def _swiss_body_name(body_key):
    return 'TRUE_NODE' if body_key in ('north_node', 'south_node') else body_key.upper()


def _equatorial_position(swiss, julian_day, obliquity_deg, body_key, method):
    body_id = getattr(swiss, _swiss_body_name(body_key))
    is_south = body_key == 'south_node'
    if method == 'in_mundo':
        try:
            values, flags, warning = swiss.calc_ut(
                julian_day,
                body_id,
                swiss.FLG_SWIEPH | swiss.FLG_EQUATORIAL,
            )
        except Exception as exc:
            raise EphemerisError(f'Falha no cálculo de {body_key}: {exc}') from exc
        if not flags & swiss.FLG_SWIEPH:
            raise EphemerisError(
                f'Arquivos Swiss indisponíveis para {body_key}: {warning or "fonte alternativa detectada"}'
            )
        ra = values[0] % 360.0
        dec = values[1]
        if is_south:
            ra = (ra + 180.0) % 360.0
            dec = -dec
        return ra, dec

    try:
        values, flags, warning = swiss.calc_ut(julian_day, body_id, swiss.FLG_SWIEPH)
    except Exception as exc:
        raise EphemerisError(f'Falha no cálculo de {body_key}: {exc}') from exc
    if not flags & swiss.FLG_SWIEPH:
        raise EphemerisError(
            f'Arquivos Swiss indisponíveis para {body_key}: {warning or "fonte alternativa detectada"}'
        )
    ecl_lon = values[0] % 360.0
    if is_south:
        ecl_lon = (ecl_lon + 180.0) % 360.0
    lam_r = math.radians(ecl_lon)
    eps_r = math.radians(obliquity_deg)
    ra = math.degrees(math.atan2(math.sin(lam_r) * math.cos(eps_r), math.cos(lam_r))) % 360.0
    dec_sin = max(-1.0, min(1.0, math.sin(lam_r) * math.sin(eps_r)))
    dec = math.degrees(math.asin(dec_sin))
    return ra, dec


def calculate_astrocartography(chart, ephemeris_path, *, method='in_mundo', bodies=None, lat_step=1, swiss=None):
    """Calcula as linhas MC, IC, ASC e DSC em In Mundo ou Zodiacal para um mapa exato."""
    if chart.get('uncertainty') or not chart.get('utc'):
        raise ValueError('A astrocartografia exige horário exato de nascimento')
    if method not in METHODS:
        raise ValueError(f'Método inválido: {method}. Escolha entre in_mundo e zodiacal')
    if bodies is None:
        selected_bodies = list(DEFAULT_BODIES)
    else:
        selected_bodies = list(dict.fromkeys(item for item in bodies if item))
    if not selected_bodies:
        raise ValueError('Selecione ao menos um astro para exibir no mapa')
    unknown = [item for item in selected_bodies if item not in ALL_BODIES]
    if unknown:
        raise ValueError(f'Astro desconhecido: {", ".join(unknown)}')
    if not isinstance(lat_step, int) or not 1 <= lat_step <= 10:
        raise ValueError('Passo de latitude inválido')

    if swiss is None:
        import swisseph as swiss

    utc = datetime.fromisoformat(chart['utc'])
    if utc.tzinfo is None or utc.utcoffset() is None:
        raise ValueError('O instante UTC do mapa é obrigatório')
    utc = utc.astimezone(timezone.utc)
    hour = utc.hour + utc.minute / 60 + (utc.second + utc.microsecond / 1_000_000) / 3600

    swiss.set_ephe_path(str(ephemeris_path))
    julian_day = swiss.julday(utc.year, utc.month, utc.day, hour)
    gmst_deg = swiss.sidtime(julian_day) * 15.0
    obliquity_deg = swiss.calc_ut(julian_day, swiss.ECL_NUT, 0)[0][0]

    max_lat = 85.0
    meridian_lats = list(range(-85, 86, lat_step))
    if meridian_lats[-1] != 85:
        meridian_lats.append(85)

    lines = []
    zeniths = []
    for body_key in selected_bodies:
        ra, dec = _equatorial_position(swiss, julian_day, obliquity_deg, body_key, method)
        mc_lon = normalize_longitude(ra - gmst_deg)
        ic_lon = normalize_longitude(mc_lon + 180.0)
        zeniths.append({
            'body': body_key,
            'label': f'Zênite de {BODY_LABELS.get(body_key, body_key)}',
            'latitude': round(dec, 4),
            'longitude': round(mc_lon, 4),
        })
        lines.append({
            'body': body_key,
            'angle': 'MC',
            'points': [[float(lat), round(mc_lon, 4)] for lat in meridian_lats],
        })
        lines.append({
            'body': body_key,
            'angle': 'IC',
            'points': [[float(lat), round(ic_lon, 4)] for lat in meridian_lats],
        })

        tan_dec = math.tan(math.radians(dec))
        lat_limit = 90.0 - abs(dec)
        bound = min(max_lat, lat_limit)
        curve_lats = [float(lat) for lat in meridian_lats if abs(lat) < bound - 1e-6]
        if lat_limit <= max_lat:
            for offset in (0.6, 0.25, 0.08, 0.015, 0.0):
                val = lat_limit - offset
                if val > 0.0:
                    curve_lats.append(-val)
                    curve_lats.append(val)
        else:
            curve_lats.extend((-max_lat, max_lat))
        curve_lats = sorted({round(lat, 5) for lat in curve_lats if -bound <= lat <= bound})

        asc_points = []
        dsc_points = []
        for lat in curve_lats:
            arg = -math.tan(math.radians(lat)) * tan_dec
            if arg < -1.0:
                arg = -1.0
            elif arg > 1.0:
                arg = 1.0
            h0 = math.degrees(math.acos(arg))
            asc_lon = normalize_longitude(ra - h0 - gmst_deg)
            dsc_lon = normalize_longitude(ra + h0 - gmst_deg)
            asc_points.append([round(lat, 4), round(asc_lon, 4)])
            dsc_points.append([round(lat, 4), round(dsc_lon, 4)])
        lines.append({'body': body_key, 'angle': 'ASC', 'points': asc_points})
        lines.append({'body': body_key, 'angle': 'DSC', 'points': dsc_points})

    return {
        'schema_version': 1,
        'utc': utc.isoformat(),
        'conventions': {
            'method': method,
            'zodiac': 'tropical',
            'node': 'true',
            'positions': 'geocentric',
        },
        'bodies': selected_bodies,
        'lines': lines,
        'zeniths': zeniths,
    }


def validate_region(region):
    if region not in REGIONS:
        raise ValueError(f'Região inválida: {region}')
    return region


def validate_regions(regions, *, allow_empty=False):
    """Valida de 0 (quando allow_empty) ou 1 até todos os recortes regionais disponíveis."""
    cleaned = list(dict.fromkeys(str(item).strip() for item in (regions or []) if str(item).strip()))
    if not cleaned:
        if allow_empty:
            return []
        raise ValueError('Selecione ao menos um recorte regional')
    return [validate_region(item) for item in cleaned]


def validate_radius_km(radius_km):
    if isinstance(radius_km, bool) or not isinstance(radius_km, int):
        raise ValueError('O raio em km deve ser um número inteiro')
    if not MIN_RADIUS_KM <= radius_km <= MAX_RADIUS_KM:
        raise ValueError(f'O raio deve estar entre {MIN_RADIUS_KM} e {MAX_RADIUS_KM} km')
    return radius_km


def haversine_km(lat1, lon1, lat2, lon2):
    """Distância geodésica aproximada (esfera média) em quilômetros."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(normalize_longitude(lon2 - lon1))
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def _closest_point_on_segment(lat, lon, lat1, lon1, lat2, lon2):
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    dx = normalize_longitude(lon2 - lon1) * cos_lat
    dy = lat2 - lat1
    denom = dx * dx + dy * dy
    if denom == 0.0:
        return lat1, lon1
    px = normalize_longitude(lon - lon1) * cos_lat
    py = lat - lat1
    t = max(0.0, min(1.0, (px * dx + py * dy) / denom))
    proj_lat = lat1 + t * (lat2 - lat1)
    proj_lon = normalize_longitude(lon1 + t * normalize_longitude(lon2 - lon1))
    return proj_lat, proj_lon


def distance_to_line_km(lat, lon, line, *, max_deg_lat=None):
    """Menor distância em km de (lat, lon) até os segmentos da linha astrocartográfica."""
    points = line.get('points') or []
    if not points:
        return float('inf')
    if len(points) == 1:
        return haversine_km(lat, lon, points[0][0], points[0][1])

    best = float('inf')
    for idx in range(len(points) - 1):
        lat1, lon1 = points[idx]
        lat2, lon2 = points[idx + 1]
        if abs(lon2 - lon1) > 180.0:
            continue
        if max_deg_lat is not None:
            if max(lat1, lat2) < lat - max_deg_lat or min(lat1, lat2) > lat + max_deg_lat:
                continue
        proj_lat, proj_lon = _closest_point_on_segment(lat, lon, lat1, lon1, lat2, lon2)
        dist = haversine_km(lat, lon, proj_lat, proj_lon)
        if dist < best:
            best = dist
    return best


def _line_label(body, angle):
    return f'{BODY_LABELS.get(body, body)} · {angle}'


def inspect_city_lines(astro_data, location, *, limit=10, max_distance_km=None):
    """Calcula a distância de uma cidade específica até todas as linhas ativas."""
    lat = float(location['latitude'])
    lon = float(location['longitude'])
    matches = []
    for line in astro_data.get('lines', []):
        dist = distance_to_line_km(lat, lon, line)
        if not math.isfinite(dist):
            continue
        rounded = round(dist, 1)
        if max_distance_km is not None and rounded > max_distance_km:
            continue
        matches.append({
            'body': line['body'],
            'angle': line['angle'],
            'line_label': _line_label(line['body'], line['angle']),
            'distance_km': rounded,
        })
    matches.sort(key=lambda item: (item['distance_km'], item['body'], item['angle']))
    return matches[:limit] if limit else matches


def inspect_point_lines(astro_data, latitude, longitude, *, limit=10, max_distance_km=None):
    """Calcula a distância de uma coordenada geográfica livre até todas as linhas ativas."""
    lat = float(latitude)
    lon = normalize_longitude(float(longitude))
    if not -90.0 <= lat <= 90.0:
        raise ValueError('Latitude deve estar entre -90 e 90 graus')
    return inspect_city_lines(
        astro_data,
        {'latitude': lat, 'longitude': lon},
        limit=limit,
        max_distance_km=max_distance_km,
    )


def inspect_point_zeniths(astro_data, latitude, longitude, *, max_distance_km=500.0):
    """Retorna os pontos de Zênite dentro de max_distance_km do local informado."""
    lat = float(latitude)
    lon = normalize_longitude(float(longitude))
    if not -90.0 <= lat <= 90.0:
        raise ValueError('Latitude deve estar entre -90 e 90 graus')
    matches = []
    for zenith in astro_data.get('zeniths', []):
        dist = haversine_km(lat, lon, float(zenith['latitude']), float(zenith['longitude']))
        if dist <= max_distance_km:
            matches.append({
                'body': zenith['body'],
                'label': zenith['label'],
                'latitude': float(zenith['latitude']),
                'longitude': float(zenith['longitude']),
                'distance_km': round(dist, 1),
            })
    matches.sort(key=lambda item: (item['distance_km'], item['body']))
    return matches


PARAN_EXCLUDED_BODIES = frozenset({'south_node'})


def find_line_crossings(astro_data):
    """Encontra todos os cruzamentos (parans) entre linhas de astros distintos.

    O Nodo Sul é ignorado nos parans por ser sempre oposto ao Nodo Norte; apenas o
    Nodo Norte participa dos cruzamentos com os demais planetas.
    """
    lines = astro_data.get('lines', [])
    crossings = []
    total = len(lines)

    for idx_a in range(total):
        line_a = lines[idx_a]
        if line_a['body'] in PARAN_EXCLUDED_BODIES:
            continue
        pts_a = line_a.get('points') or []
        if len(pts_a) < 2:
            continue
        is_meridian_a = line_a['angle'] in ('MC', 'IC')

        for idx_b in range(idx_a + 1, total):
            line_b = lines[idx_b]
            if line_b['body'] in PARAN_EXCLUDED_BODIES:
                continue
            if line_a['body'] == line_b['body']:
                continue
            pts_b = line_b.get('points') or []
            if len(pts_b) < 2:
                continue
            is_meridian_b = line_b['angle'] in ('MC', 'IC')

            if is_meridian_a and is_meridian_b:
                continue

            found_coords = []
            if is_meridian_a or is_meridian_b:
                meridian_lon = pts_a[0][1] if is_meridian_a else pts_b[0][1]
                curve_pts = pts_b if is_meridian_a else pts_a
                for k in range(len(curve_pts) - 1):
                    lat1, lon1 = curve_pts[k]
                    lat2, lon2 = curve_pts[k + 1]
                    d1 = normalize_longitude(lon1 - meridian_lon)
                    d2 = normalize_longitude(lon2 - meridian_lon)
                    if abs(d2 - d1) > 90.0:
                        continue
                    if d1 == 0.0:
                        found_coords.append((float(lat1), float(meridian_lon)))
                    elif (d1 < 0.0 < d2) or (d2 < 0.0 < d1):
                        t = -d1 / (d2 - d1)
                        cross_lat = lat1 + t * (lat2 - lat1)
                        found_coords.append((cross_lat, float(meridian_lon)))
            else:
                lon_by_lat_b = {pt[0]: pt[1] for pt in pts_b}
                for k in range(len(pts_a) - 1):
                    lat1, lon1 = pts_a[k]
                    lat2, lon2 = pts_a[k + 1]
                    if lat1 not in lon_by_lat_b or lat2 not in lon_by_lat_b:
                        continue
                    lon1_b = lon_by_lat_b[lat1]
                    lon2_b = lon_by_lat_b[lat2]
                    if abs(lon2 - lon1) > 90.0 or abs(lon2_b - lon1_b) > 90.0:
                        continue
                    d1 = normalize_longitude(lon1 - lon1_b)
                    d2 = normalize_longitude(lon2 - lon2_b)
                    if abs(d2 - d1) > 90.0:
                        continue
                    if d1 == 0.0:
                        found_coords.append((float(lat1), float(lon1)))
                    elif (d1 < 0.0 < d2) or (d2 < 0.0 < d1):
                        t = -d1 / (d2 - d1)
                        cross_lat = lat1 + t * (lat2 - lat1)
                        cross_lon = normalize_longitude(lon1 + t * normalize_longitude(lon2 - lon1))
                        found_coords.append((cross_lat, cross_lon))

            deduped = []
            for c_lat, c_lon in found_coords:
                if not any(abs(c_lat - prev_lat) < 0.05 for prev_lat, _ in deduped):
                    deduped.append((c_lat, c_lon))
                    crossings.append({
                        'body_a': line_a['body'],
                        'angle_a': line_a['angle'],
                        'body_b': line_b['body'],
                        'angle_b': line_b['angle'],
                        'label': (
                            f'{BODY_LABELS.get(line_a["body"], line_a["body"])} {line_a["angle"]}'
                            f' × '
                            f'{BODY_LABELS.get(line_b["body"], line_b["body"])} {line_b["angle"]}'
                        ),
                        'latitude': round(c_lat, 3),
                        'longitude': round(c_lon, 3),
                    })

    return crossings


def inspect_latitude_crossings(astro_data, latitude, *, max_lat_diff=1.0, limit=8):
    """Retorna os cruzamentos (parans) situados na mesma faixa de latitude do local."""
    lat = float(latitude)
    if not -90.0 <= lat <= 90.0:
        raise ValueError('Latitude deve estar entre -90 e 90 graus')
    matches = []
    for crossing in find_line_crossings(astro_data):
        diff = abs(crossing['latitude'] - lat)
        if diff <= max_lat_diff:
            matches.append({
                **crossing,
                'lat_diff_deg': round(diff, 2),
                'lat_diff_km': round(diff * 111.0, 1),
            })
    matches.sort(key=lambda item: (item['lat_diff_deg'], item['body_a'], item['body_b']))
    return matches[:limit] if limit else matches


def _lon_within_segment_margin(clon, lon1, lon2, margin):
    if abs(lon2 - lon1) <= 180.0:
        lo, hi = min(lon1, lon2), max(lon1, lon2)
        if lo - margin <= clon <= hi + margin:
            return True
        if clon + 360.0 <= hi + margin or clon - 360.0 >= lo - margin:
            return True
        return False
    return abs(normalize_longitude(clon - lon1)) <= margin or abs(normalize_longitude(clon - lon2)) <= margin


def find_nearby_cities(
    astro_data,
    catalog_path,
    *,
    radius_km=DEFAULT_RADIUS_KM,
    min_population=100000,
    country=None,
    bbox=None,
):
    """Encontra cidades do catálogo dentro de radius_km das linhas ativas, ordenadas por distância."""
    validate_radius_km(radius_km)
    cities = list_cities_by_population(catalog_path, min_population=min_population, country=country)
    if bbox is not None:
        lon_min, lon_max, lat_min, lat_max = bbox
        cities = [
            city
            for city in cities
            if lon_min <= float(city['longitude']) <= lon_max
            and lat_min <= float(city['latitude']) <= lat_max
        ]
    lines = astro_data.get('lines', [])
    deg_lat_margin = radius_km / 111.0 + 1.5

    prepared = []
    for line in lines:
        points = line.get('points') or []
        if not points:
            continue
        is_meridian = line['angle'] in ('MC', 'IC')
        min_lat = min(pt[0] for pt in points)
        max_lat = max(pt[0] for pt in points)
        segments = []
        if not is_meridian:
            for idx in range(len(points) - 1):
                lat1, lon1 = points[idx]
                lat2, lon2 = points[idx + 1]
                if abs(lon2 - lon1) <= 180.0:
                    segments.append((min(lat1, lat2), max(lat1, lat2), lon1, lon2))
        prepared.append((line, is_meridian, min_lat, max_lat, points[0][1], segments))

    results = []
    for city in cities:
        clat = float(city['latitude'])
        clon = float(city['longitude'])
        cos_lat = max(0.1, math.cos(math.radians(clat)))
        deg_lon_margin = radius_km / (111.0 * cos_lat) + 2.0

        best_dist = float('inf')
        best_line = None
        for line, is_meridian, min_lat, max_lat, meridian_lon, segments in prepared:
            if clat < min_lat - deg_lat_margin or clat > max_lat + deg_lat_margin:
                continue
            if is_meridian:
                if abs(normalize_longitude(clon - meridian_lon)) > deg_lon_margin:
                    continue
            else:
                if len(segments) == 0:
                    pt = line['points'][0]
                    if abs(clat - pt[0]) > deg_lat_margin or abs(normalize_longitude(clon - pt[1])) > deg_lon_margin:
                        continue
                elif not any(
                    seg_lat_max >= clat - deg_lat_margin
                    and seg_lat_min <= clat + deg_lat_margin
                    and _lon_within_segment_margin(clon, lon1, lon2, deg_lon_margin)
                    for seg_lat_min, seg_lat_max, lon1, lon2 in segments
                ):
                    continue
            dist = distance_to_line_km(clat, clon, line, max_deg_lat=deg_lat_margin)
            if dist < best_dist:
                best_dist = dist
                best_line = line

        if best_line is not None and best_dist <= radius_km:
            results.append({
                'id': city['id'],
                'name': city['name'],
                'region': city['region'] or '',
                'country': city['country'] or '',
                'population': city['population'] or 0,
                'latitude': clat,
                'longitude': clon,
                'body': best_line['body'],
                'angle': best_line['angle'],
                'line_label': _line_label(best_line['body'], best_line['angle']),
                'distance_km': round(best_dist, 1),
                '_raw_distance': best_dist,
            })

    results.sort(key=lambda item: (item['_raw_distance'], -item['population'], item['name'], item['region']))
    for item in results:
        item.pop('_raw_distance', None)
    return results


def find_closest_cities_to_points(
    catalog_path,
    reference_points,
    *,
    min_population=100000,
    country=None,
    bbox=None,
    exclude_ids=None,
    limit=80,
):
    """Encontra cidades (pop. >= min_population) mais próximas de um ou mais pontos de referência."""
    points = [
        (float(lat), normalize_longitude(float(lon)))
        for lat, lon in (reference_points or [])
    ]
    if not points:
        return []

    all_cities = list_cities_by_population(
        catalog_path,
        min_population=min_population,
        country=country,
    )
    cities = all_cities
    if bbox is not None:
        lon_min, lon_max, lat_min, lat_max = bbox
        in_bbox = [
            city
            for city in all_cities
            if lon_min <= float(city['longitude']) <= lon_max
            and lat_min <= float(city['latitude']) <= lat_max
        ]
        if in_bbox:
            cities = in_bbox

    excluded = {str(item).strip() for item in (exclude_ids or ()) if str(item).strip()}
    results = []
    for city in cities:
        if str(city['id']) in excluded:
            continue
        clat = float(city['latitude'])
        clon = float(city['longitude'])
        best_dist = min(
            haversine_km(clat, clon, ref_lat, ref_lon)
            for ref_lat, ref_lon in points
        )
        if best_dist < 1.0:
            continue
        results.append({
            'id': city['id'],
            'name': city['name'],
            'region': city['region'] or '',
            'country': city['country'] or '',
            'population': city['population'] or 0,
            'latitude': clat,
            'longitude': clon,
            'body': None,
            'angle': None,
            'line_label': 'Sem linha ativa',
            'distance_km': round(best_dist, 1),
            'distance_kind': 'location',
            '_raw_distance': best_dist,
        })

    results.sort(key=lambda item: (item['_raw_distance'], -item['population'], item['name'], item['region']))
    for item in results:
        item.pop('_raw_distance', None)
    return results[:limit] if limit else results


def find_radar_cities(
    astro_data,
    catalog_path,
    *,
    radius_km=DEFAULT_RADIUS_KM,
    min_population=100000,
    country=None,
    bbox=None,
    reference_points=None,
    exclude_ids=None,
    fallback_limit=80,
):
    """Retorna (cidades, modo) do radar: 'lines' quando há linhas ativas próximas, ou 'location' por proximidade."""
    validate_radius_km(radius_km)
    if astro_data and astro_data.get('lines'):
        nearby = find_nearby_cities(
            astro_data,
            catalog_path,
            radius_km=radius_km,
            min_population=min_population,
            country=country,
            bbox=bbox,
        )
        if nearby:
            return nearby, 'lines'

    if reference_points:
        closest = find_closest_cities_to_points(
            catalog_path,
            reference_points,
            min_population=min_population,
            country=country,
            bbox=bbox,
            exclude_ids=exclude_ids,
            limit=fallback_limit,
        )
        return closest, 'location'

    return [], 'lines'


def resolve_relocated_locations(catalog_path, location_ids):
    """Valida e carrega até MAX_RELOCATED_CITIES localidades do catálogo offline."""
    cleaned = [str(item).strip() for item in (location_ids or []) if str(item).strip()]
    if len(cleaned) > MAX_RELOCATED_CITIES:
        raise ValueError(f'É possível comparar no máximo {MAX_RELOCATED_CITIES} cidades relocadas')
    unique_ids = list(dict.fromkeys(cleaned))
    locations = []
    for loc_id in unique_ids:
        try:
            locations.append(get_location(catalog_path, loc_id))
        except KeyError as exc:
            raise ValueError(f'Localidade não encontrada: {loc_id}') from exc
    return locations


def calculate_relocated_chart(chart, location, ephemeris_path, astro_data=None, *, swiss=None, include_svg=True):
    """Calcula o mapa relocado mantendo o instante UTC do nascimento e usando as coordenadas da cidade."""
    if chart.get('uncertainty') or not chart.get('utc'):
        raise ValueError('O mapa relocado exige horário exato de nascimento')
    utc = datetime.fromisoformat(chart['utc'])
    relocated = calculate_instant(
        utc,
        float(location['latitude']),
        float(location['longitude']),
        ephemeris_path,
        swiss=swiss,
    )
    points = relocated['points']
    asc = points.get('ascendant')
    mc = points.get('midheaven')
    positions = []
    for key, _, label in POINT_LABELS:
        point = points.get(key)
        if not point:
            continue
        pos_sign = sign_info_for_longitude(point['longitude'])
        positions.append({
            'key': key,
            'symbol': BODY_SYMBOLS.get(key, ''),
            'label': label,
            'sign': point['sign'],
            'sign_name': pos_sign['sign_name'],
            'sign_glyph': pos_sign['sign_glyph'],
            'element': pos_sign['element'],
            'degree': pos_sign['degree'],
            'retrograde': bool(point.get('retrograde')),
            'formatted': format_degree_pt(point['longitude']) + (' ℞' if point.get('retrograde') else ''),
        })
    houses_list = relocated.get('houses') or []
    houses_formatted = [format_degree_pt(cusp) for cusp in houses_list]
    house_axes = []
    if len(houses_list) == 12:
        sign_names = _sign_names_pt()
        axis_tags = {0: 'ASC / DSC', 3: 'IC / MC'}
        for idx in range(6):
            lon_a = houses_list[idx] % 360.0
            lon_b = houses_list[idx + 6] % 360.0
            sign_a_id = sign_for_longitude(lon_a)
            sign_b_id = sign_for_longitude(lon_b)
            sign_a = sign_names[sign_a_id]
            sign_b = sign_names[sign_b_id]
            meta_a = SIGN_META_BY_ID.get(sign_a_id, {'glyph': '', 'element': 'neutral'})
            meta_b = SIGN_META_BY_ID.get(sign_b_id, {'glyph': '', 'element': 'neutral'})
            minutes = min(1799, int((lon_a % 30.0) * 60 + 0.5))
            deg_label = f'{minutes // 60:02d}°{minutes % 60:02d}′'
            house_axes.append({
                'axis_label': f'Casas {idx + 1} / {idx + 7}',
                'angle_tag': axis_tags.get(idx, ''),
                'sign_a': sign_a,
                'sign_a_glyph': meta_a['glyph'],
                'sign_a_element': meta_a['element'],
                'sign_b': sign_b,
                'sign_b_glyph': meta_b['glyph'],
                'sign_b_element': meta_b['element'],
                'degree': deg_label,
            })
    nearest = (
        inspect_city_lines(
            astro_data,
            location,
            limit=10,
            max_distance_km=MAX_INFLUENCE_DISTANCE_KM,
        )
        if astro_data
        else []
    )
    return {
        'location': location,
        'chart': relocated,
        'ascendant_label': format_degree_pt(asc['longitude']) if asc else 'Indisponível',
        'midheaven_label': format_degree_pt(mc['longitude']) if mc else 'Indisponível',
        'ascendant_info': sign_info_for_longitude(asc['longitude']) if asc else None,
        'midheaven_info': sign_info_for_longitude(mc['longitude']) if mc else None,
        'positions': positions,
        'houses_formatted': houses_formatted,
        'house_axes': house_axes,
        'nearest_lines': nearest,
        'wheel_svg': wheel_svg(relocated) if include_svg else None,
    }
