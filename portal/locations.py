"""Consulta de localidades em um índice SQLite produzido offline."""

import sqlite3
import unicodedata
from contextlib import closing
from functools import lru_cache
from pathlib import Path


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
                   WHERE population >= ? AND lower(country) = ?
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
    country_norm = country.strip().lower() if country else ''
    return list(
        _cached_cities_by_population(
            str(target),
            stat.st_mtime_ns,
            stat.st_size,
            int(min_population),
            country_norm,
        )
    )
