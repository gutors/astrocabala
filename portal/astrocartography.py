"""Motor de cálculo astrocartográfico offline (In Mundo e Zodiacal) via Swiss Ephemeris."""

import math
from datetime import datetime, timezone

from portal.natal import EphemerisError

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
        selected_bodies = [item for item in bodies if item]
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

    latitudes = list(range(-66, 67, lat_step))
    lines = []
    for body_key in selected_bodies:
        ra, dec = _equatorial_position(swiss, julian_day, obliquity_deg, body_key, method)
        mc_lon = normalize_longitude(ra - gmst_deg)
        ic_lon = normalize_longitude(mc_lon + 180.0)
        lines.append({
            'body': body_key,
            'angle': 'MC',
            'points': [[float(lat), round(mc_lon, 4)] for lat in latitudes],
        })
        lines.append({
            'body': body_key,
            'angle': 'IC',
            'points': [[float(lat), round(ic_lon, 4)] for lat in latitudes],
        })

        tan_dec = math.tan(math.radians(dec))
        asc_points = []
        dsc_points = []
        for lat in latitudes:
            arg = -math.tan(math.radians(lat)) * tan_dec
            if -1.0 <= arg <= 1.0:
                h0 = math.degrees(math.acos(arg))
                asc_lon = normalize_longitude(ra - h0 - gmst_deg)
                dsc_lon = normalize_longitude(ra + h0 - gmst_deg)
                asc_points.append([float(lat), round(asc_lon, 4)])
                dsc_points.append([float(lat), round(dsc_lon, 4)])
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
    }
