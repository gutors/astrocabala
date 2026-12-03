"""Consulta de localidades em um índice SQLite produzido offline."""

import sqlite3
import unicodedata
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from portal.countries_pt import (
    COUNTRY_ALIASES_TO_EN,
    country_to_catalog_key,
    country_to_pt,
)


def normalize(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(c)).strip()


def search(path, prefix, limit=30):
    prefix = normalize(prefix)
    if not prefix:
        return []
    if not 1 <= limit <= 100:
        raise ValueError('Limite deve estar entre 1 e 100')
    with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        upper = prefix + chr(0x10ffff)
        rows = db.execute('''WITH matches AS (
                                SELECT id, normalized, name AS matched FROM locations WHERE normalized >= ? AND normalized < ?
                                UNION ALL
                                SELECT location_id, normalized, name FROM aliases WHERE normalized >= ? AND normalized < ?
                             ), ranked AS (
                                SELECT l.*, m.matched, m.normalized AS match_normalized,
                                  ROW_NUMBER() OVER (PARTITION BY l.id ORDER BY (m.normalized = ?) DESC, m.normalized) AS preference
                                FROM matches m JOIN locations l ON l.id = m.id
                             )
                             SELECT id, matched AS name, municipality, municipality_code, region, country, latitude, longitude,
                                    timezone, timezone_source, source, source_version
                             FROM ranked WHERE preference = 1
                             ORDER BY (match_normalized = ?) DESC, is_seat DESC, population DESC, match_normalized, region, country LIMIT ?''',
                          (prefix, upper, prefix, upper, prefix, prefix, limit)).fetchall()
        return [dict(row) for row in rows]


def municipality_seat(path, code):
    with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT * FROM locations WHERE municipality_code = ? AND is_seat = 1', (str(code),)).fetchall()
        if len(rows) != 1:
            raise ValueError(f'Sede não identificada de forma única para {code}')
        return dict(rows[0])


def get_location(path, location_id):
    with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute('SELECT * FROM locations WHERE id = ?', (location_id,)).fetchone()
        if row is None:
            raise KeyError(location_id)
        return dict(row)


@lru_cache(maxsize=8)
def _cached_cities_by_population(resolved_path, mtime_ns, size, min_population, country_norm):
    with closing(sqlite3.connect(f'file:{resolved_path}?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        if country_norm:
            rows = db.execute(
                '''SELECT id, name, municipality, region, country, latitude, longitude, population, timezone
                   FROM locations
                   WHERE population >= ? AND lower(TRIM(country)) = ?
                   ORDER BY population DESC, name, region''',
                (min_population, country_norm),
            ).fetchall()
        else:
            rows = db.execute(
                '''SELECT id, name, municipality, region, country, latitude, longitude, population, timezone
                   FROM locations
                   WHERE population >= ?
                   ORDER BY population DESC, name, region, country''',
                (min_population,),
            ).fetchall()
        return tuple(dict(row) for row in rows)


def list_cities_by_population(path, min_population=100000, country=None):
    if min_population < 0:
        raise ValueError('População mínima deve ser não negativa')
    target = Path(path).resolve()
    stat = target.stat()
    country_norm = country_to_catalog_key(country) if country else ''
    return list(
        _cached_cities_by_population(
            str(target),
            stat.st_mtime_ns,
            stat.st_size,
            int(min_population),
            country_norm,
        )
    )


def _normalize_lon(lon):
    return ((lon + 180.0) % 360.0) - 180.0


def list_cities_in_bbox(
    path,
    *,
    lon_min,
    lon_max,
    lat_min,
    lat_max,
    min_population=100000,
    limit=100,
):
    """Retorna as cidades mais populosas dentro da janela geográfica informada."""
    if not 1 <= int(limit) <= 500:
        raise ValueError('Limite deve estar entre 1 e 500')
    lat_lo = max(-90.0, min(float(lat_min), float(lat_max)))
    lat_hi = min(90.0, max(float(lat_min), float(lat_max)))
    span = float(lon_max) - float(lon_min)
    full_world = span >= 360.0
    if not full_world:
        norm_min = _normalize_lon(float(lon_min))
        norm_max = _normalize_lon(float(lon_max))
        wraps_antimeridian = norm_min > norm_max
    else:
        norm_min = -180.0
        norm_max = 180.0
        wraps_antimeridian = False

    cities = list_cities_by_population(path, min_population=min_population)
    matched = []
    max_items = int(limit)
    for city in cities:
        clat = float(city['latitude'])
        if clat < lat_lo or clat > lat_hi:
            continue
        if not full_world:
            clon = _normalize_lon(float(city['longitude']))
            if wraps_antimeridian:
                if not (clon >= norm_min or clon <= norm_max):
                    continue
            else:
                if not (norm_min <= clon <= norm_max):
                    continue
        matched.append(city)
        if len(matched) >= max_items:
            break
    return matched


@lru_cache(maxsize=4)
def _cached_countries(resolved_path, mtime_ns, size):
    with closing(sqlite3.connect(f'file:{resolved_path}?mode=ro', uri=True)) as db:
        rows = db.execute(
            '''SELECT DISTINCT TRIM(country) AS country
               FROM locations
               WHERE country IS NOT NULL AND TRIM(country) != ''
               ORDER BY country'''
        ).fetchall()
    alias_by_en = {}
    for alias_norm, en_name in COUNTRY_ALIASES_TO_EN.items():
        alias_by_en.setdefault(en_name.lower(), []).append(alias_norm)

    seen = {}
    for (raw_country,) in rows:
        pt_name = country_to_pt(raw_country)
        pt_norm = normalize(pt_name)
        if pt_norm in seen:
            continue
        extra_keys = tuple(alias_by_en.get(raw_country.strip().lower(), []))
        seen[pt_norm] = (pt_name, pt_norm, extra_keys)

    return tuple(sorted(seen.values(), key=lambda item: item[1]))


def search_countries(path, query, limit=15):
    """Busca países distintos em português (PT-BR) no catálogo offline, sem sensibilidade a acentos."""
    needle = normalize(query or '')
    if len(needle) < 2:
        return []
    if not 1 <= int(limit) <= 50:
        raise ValueError('Limite deve estar entre 1 e 50')
    target = Path(path).resolve()
    stat = target.stat()
    countries = _cached_countries(str(target), stat.st_mtime_ns, stat.st_size)

    prefix_matches = []
    contains_matches = []
    alias_matches = []
    for pt_name, pt_norm, extra_keys in countries:
        if pt_norm.startswith(needle):
            prefix_matches.append(pt_name)
        elif needle in pt_norm:
            contains_matches.append(pt_name)
        elif any(alias.startswith(needle) or needle in alias for alias in extra_keys):
            alias_matches.append(pt_name)

    return (prefix_matches + contains_matches + alias_matches)[: int(limit)]
