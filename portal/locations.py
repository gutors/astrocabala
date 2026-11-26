"""Consulta de localidades em um índice SQLite produzido offline."""

import sqlite3
import unicodedata
from contextlib import closing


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
        rows = db.execute('''SELECT id, name, municipality, municipality_code, region, country, latitude, longitude,
                                    timezone, timezone_source, source, source_version
                             FROM locations WHERE normalized >= ? AND normalized < ?
                             ORDER BY CASE WHEN normalized = ? THEN 0 ELSE 1 END,
                                      is_seat DESC, normalized, region, country LIMIT ?''',
                          (prefix, prefix + chr(0x10ffff), prefix, limit)).fetchall()
        return [dict(row) for row in rows]


def municipality_seat(path, code):
    with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT * FROM locations WHERE municipality_code = ? AND is_seat = 1', (str(code),)).fetchall()
        if len(rows) != 1:
            raise ValueError(f'Sede não identificada de forma única para {code}')
        return dict(rows[0])
