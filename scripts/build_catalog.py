"""Gera catálogo local a partir das distribuições oficiais, sem baixar na execução."""

import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import zipfile
from io import BytesIO
from xml.etree import ElementTree
from functools import lru_cache
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from portal.civil_time import pinned_zone
from portal.locations import normalize


def digest(path):
    value = hashlib.sha256()
    with open(path, 'rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def tables(countries_path, admin_path):
    countries, regions = {}, {}
    with open(countries_path, encoding='utf-8') as source:
        for row in csv.reader(source, delimiter='\t'):
            if row and not row[0].startswith('#') and len(row) > 4:
                countries[row[0]] = row[4]
    with open(admin_path, encoding='utf-8') as source:
        for row in csv.reader(source, delimiter='\t'):
            if len(row) >= 2:
                regions[row[0]] = row[1]
    return countries, regions


@lru_cache(maxsize=2048)
def valid_zone(name):
    try:
        pinned_zone(name)
        return True
    except (KeyError, ValueError):
        return False


def dtb_municipalities(path):
    ns = {'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0'}
    with zipfile.ZipFile(path) as outer:
        matches = [name for name in outer.namelist() if 'MUNICIPIOS' in name and name.endswith('.ods')]
        if len(matches) != 1:
            raise ValueError('Arquivo DTB sem tabela única de municípios')
        content = outer.read(matches[0])
    with zipfile.ZipFile(BytesIO(content)) as ods:
        root = ElementTree.fromstring(ods.read('content.xml'))
    result = {}
    for row in root.findall('.//table:table-row', ns):
        cells = [' '.join(cell.itertext()).strip() for cell in row.findall('table:table-cell', ns)]
        if len(cells) > 8 and len(cells[7]) == 7 and cells[7].isdigit():
            result[cells[7]] = cells[8]
    if not result:
        raise ValueError('Tabela DTB sem códigos de município')
    return result


def apply_brazil_populations(db, geonames_path):
    """Preenche população das sedes municipais do IBGE usando registros BR do GeoNames."""
    seats = db.execute(
        "SELECT id, normalized, latitude, longitude FROM locations WHERE source = 'IBGE' AND is_seat = 1"
    ).fetchall()
    by_norm = {}
    for loc_id, norm_name, lat, lon in seats:
        by_norm.setdefault(norm_name, []).append((loc_id, lat, lon))

    best_pop = {}
    with zipfile.ZipFile(geonames_path) as archive:
        filename = next(n for n in archive.namelist() if n.endswith('allCountries.txt'))
        with archive.open(filename) as raw:
            for row in csv.reader(io.TextIOWrapper(raw, encoding='utf-8'), delimiter='\t'):
                if len(row) < 19 or row[6] != 'P' or row[7] == 'PPLX' or row[8] != 'BR':
                    continue
                pop = int(row[14] or 0)
                if pop <= 0:
                    continue
                glat, glon = float(row[4]), float(row[5])
                names = [row[1]] + [alias for alias in row[3].split(',') if alias]
                best_seat = None
                for candidate in names:
                    for loc_id, slat, slon in by_norm.get(normalize(candidate), []):
                        dist = math.hypot(glat - slat, glon - slon)
                        if dist <= 1.2 and (best_seat is None or dist < best_seat[0]):
                            best_seat = (dist, loc_id)
                if best_seat is not None:
                    loc_id = best_seat[1]
                    if pop > best_pop.get(loc_id, 0):
                        best_pop[loc_id] = pop

    if best_pop:
        db.executemany(
            'UPDATE locations SET population = ? WHERE id = ?',
            [(pop, loc_id) for loc_id, pop in best_pop.items()],
        )
    return len(best_pop)


def build(ibge_path, municipalities_path, geonames_path, countries_path, admin_path, output, *, dtb_path):
    from timezonefinder import TimezoneFinder
    import io
    finder = TimezoneFinder(in_memory=True)
    source_version = digest(ibge_path)
    geo_version = digest(geonames_path)
    countries, regions = tables(countries_path, admin_path)
    with open(municipalities_path, encoding='utf-8') as source:
        municipalities = {str(row['id']): row for row in json.load(source)}
    dtb = dtb_municipalities(dtb_path)
    if set(dtb) != set(municipalities):
        raise ValueError('Lista de municípios diverge da edição DTB: confira os dados antes de importar')
    ibge = sqlite3.connect(f'file:{ibge_path}?mode=ro', uri=True)
    temporary = Path(str(output) + '.building')
    if temporary.exists():
        temporary.unlink()
    try:
        with closing(sqlite3.connect(temporary)) as db, db:
            db.execute('''CREATE TABLE locations (id TEXT PRIMARY KEY, name TEXT NOT NULL,
                municipality TEXT, municipality_code TEXT, is_seat INTEGER, population INTEGER, region TEXT, country TEXT, latitude REAL, longitude REAL,
                timezone TEXT, timezone_source TEXT, source TEXT, source_version TEXT, normalized TEXT NOT NULL)''')
            db.execute('CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            db.execute('CREATE TABLE aliases (location_id TEXT NOT NULL, normalized TEXT NOT NULL, name TEXT NOT NULL)')
            found = {}
            query = '''SELECT id, NM_LOCALIDADE, NM_MUN, SIGLA_UF, CD_MUN,
                              CT_LOCALIDADE, SCT_LOCALIDADE, LAT_LOCALIDADE, LONG_LOCALIDADE FROM BR_localidades_2022'''
            for ident, name, municipality, region, code, category, subcategory, lat, lon in ibge.execute(query):
                is_seat = subcategory in ('Sede Municipal', 'Capital Federal') or category == 'Distrito Estadual de Fernando de Noronha'
                if is_seat:
                    found[code] = found.get(code, 0) + 1
                if not name or lat is None or lon is None:
                    raise ValueError(f'Localidade IBGE sem dados completos: {ident}')
                zone = finder.timezone_at(lat=lat, lng=lon)
                if zone and not valid_zone(zone):
                    zone = None
                db.execute('INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                           ('ibge:' + str(ident), name, municipality, code, int(is_seat), 0, region, 'Brasil', lat, lon,
                            zone, 'timezonefinder:8.1.0' if zone else 'pending', 'IBGE', source_version, normalize(name)))
            missing = sorted(set(municipalities) - found.keys())
            if missing:
                raise ValueError('Sedes ausentes do IBGE: ' + ', '.join(f"{code} {municipalities[code]['nome']}" for code in missing))
            duplicates = sorted(code for code in municipalities if found[code] != 1)
            if duplicates:
                raise ValueError('Sedes duplicadas no IBGE: ' + ', '.join(duplicates))
            with zipfile.ZipFile(geonames_path) as archive:
                filename = next(n for n in archive.namelist() if n.endswith('allCountries.txt'))
                with archive.open(filename) as raw:
                    for row in csv.reader(io.TextIOWrapper(raw, encoding='utf-8'), delimiter='\t'):
                        if len(row) < 19 or row[6] != 'P' or row[8] == 'BR':
                            continue
                        ident, name, lat, lon, country_code, admin, zone = row[0], row[1], float(row[4]), float(row[5]), row[8], row[10], row[17]
                        if not name or not country_code:
                            continue
                        if valid_zone(zone):
                            zone_source = 'GeoNames'
                        else:
                            zone = finder.timezone_at(lat=lat, lng=lon)
                            if zone and valid_zone(zone):
                                zone_source = 'timezonefinder:8.1.0'
                            else:
                                zone, zone_source = None, 'pending'
                        db.execute('INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                                   ('geonames:' + ident, name, '', None, 0, int(row[14] or 0), regions.get(country_code + '.' + admin, admin), countries.get(country_code, country_code), lat, lon, zone, zone_source, 'GeoNames', geo_version, normalize(name)))
                        aliases = {}
                        for alias in row[3].split(','):
                            normalized = normalize(alias)
                            if normalized and normalized != normalize(name):
                                aliases.setdefault(normalized, alias)
                        db.executemany('INSERT INTO aliases VALUES (?, ?, ?)',
                                       [('geonames:' + ident, normalized, alias) for normalized, alias in aliases.items()])
            apply_brazil_populations(db, geonames_path)
            db.execute('CREATE INDEX location_name ON locations(normalized)')
            db.execute('CREATE INDEX aliases_name ON aliases(normalized)')
            db.execute('CREATE INDEX location_municipality ON locations(municipality_code)')
            for key, value in [('ibge_sha256', source_version), ('municipalities_sha256', digest(municipalities_path)), ('dtb_sha256', digest(dtb_path)), ('geonames_sha256', geo_version), ('geonames_countries_sha256', digest(countries_path)), ('geonames_regions_sha256', digest(admin_path))]:
                db.execute('INSERT INTO metadata VALUES (?, ?)', (key, value))
        os.replace(temporary, output)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    finally:
        ibge.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('ibge', 'municipalities', 'dtb', 'geonames', 'countries', 'admin', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    build(args.ibge, args.municipalities, args.geonames, args.countries, args.admin, args.output, dtb_path=args.dtb)
