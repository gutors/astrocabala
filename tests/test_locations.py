import sqlite3
import tempfile
import unittest
import json
import zipfile
from io import BytesIO
from contextlib import closing
from pathlib import Path

from portal.locations import municipality_seat, normalize, search
from scripts.build_catalog import build


class LocationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'catalog.sqlite'
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('''CREATE TABLE locations (id TEXT, name TEXT, municipality TEXT, municipality_code TEXT, is_seat INTEGER, population INTEGER, region TEXT,
                country TEXT, latitude REAL, longitude REAL, timezone TEXT, timezone_source TEXT,
                source TEXT, source_version TEXT, normalized TEXT)''')
            db.execute('CREATE TABLE aliases (location_id TEXT, normalized TEXT, name TEXT)')
            for ident, name, region, country in [('1', 'São Paulo', 'SP', 'Brasil'), ('2', 'Bom Jesus', 'PI', 'Brasil'), ('3', 'Bom Jesus', 'RS', 'Brasil'), ('4', 'Lisboa', 'Lisboa', 'Portugal')]:
                db.execute('INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                           (ident, name, '', None, 0, 0, region, country, 0, 0, 'Etc/UTC', 'fixture', 'fixture', '1', normalize(name)))

    def test_prefix_ignores_case_and_accents_and_distinguishes_regions(self):
        self.assertEqual(search(self.path, 'sAO paU')[0]['name'], 'São Paulo')
        self.assertEqual({r['region'] for r in search(self.path, 'bom jesus')}, {'PI', 'RS'})
        self.assertEqual(search(self.path, 'lisboa')[0]['country'], 'Portugal')

    def test_population_prioritizes_without_excluding_small_places(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE locations SET population=500000 WHERE id='4'")
            db.execute('INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                       ('5', 'Lisboa', '', None, 0, 120, 'Interior', 'Outro país', 0, 0, 'Etc/UTC', 'fixture', 'fixture', '1', 'lisboa'))
        rows = search(self.path, 'lisboa')
        self.assertEqual(rows[0]['country'], 'Portugal')
        self.assertIn('Outro país', [row['country'] for row in rows])

    def test_import_includes_district_and_small_foreign_locality(self):
        root = Path(self.tmp.name)
        ibge, municipalities, archive = root / 'source.sqlite', root / 'municipalities.json', root / 'world.zip'
        countries, admin, output, dtb = root / 'countries.txt', root / 'admin.txt', root / 'out.sqlite', root / 'dtb.zip'
        with closing(sqlite3.connect(ibge)) as db, db:
            db.execute('''CREATE TABLE BR_localidades_2022 (id INTEGER, NM_LOCALIDADE TEXT, NM_MUN TEXT,
                SIGLA_UF TEXT, CD_MUN TEXT, CT_LOCALIDADE TEXT, SCT_LOCALIDADE TEXT,
                LAT_LOCALIDADE REAL, LONG_LOCALIDADE REAL)''')
            db.executemany('INSERT INTO BR_localidades_2022 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', [
                (1, 'São Paulo', 'São Paulo', 'SP', '3550308', 'Cidade', 'Sede Municipal', -23.55, -46.63),
                (2, 'Distrito Pequeno', 'São Paulo', 'SP', '3550308', 'Vila', None, -23.5, -46.6)])
        municipalities.write_text(json.dumps([{'id': 3550308, 'nome': 'São Paulo'}]))
        ods = BytesIO()
        with zipfile.ZipFile(ods, 'w') as inner:
            inner.writestr('content.xml', '''<root xmlns:t="urn:oasis:names:tc:opendocument:xmlns:table:1.0"><t:table-row><t:table-cell/><t:table-cell/><t:table-cell/><t:table-cell/><t:table-cell/><t:table-cell/><t:table-cell/><t:table-cell>3550308</t:table-cell><t:table-cell>São Paulo</t:table-cell></t:table-row></root>''')
        with zipfile.ZipFile(dtb, 'w') as outer:
            outer.writestr('RELATORIO_DTB_BRASIL_2025_MUNICIPIOS.ods', ods.getvalue())
        countries.write_text('PT\tPRT\t620\tPO\tPortugal\n')
        admin.write_text('PT.14\tLisboa\n')
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr(
                'allCountries.txt',
                '123\tAldeia Pequena\tAldeia Pequena\tAldeia Antiga\t38.7\t-9.1\tP\tPPL\tPT\t\t14\t\t\t\t120\t\t\tEurope/Lisbon\t2020-01-01\n'
                '456\tSão Paulo\tSao Paulo\t\t-23.547\t-46.636\tP\tPPLA\tBR\t\t27\t\t\t\t12400232\t\t\tAmerica/Sao_Paulo\t2020-01-01\n',
            )
        build(ibge, municipalities, archive, countries, admin, output, dtb_path=dtb)
        self.assertEqual(municipality_seat(output, '3550308')['name'], 'São Paulo')
        self.assertEqual(municipality_seat(output, '3550308')['population'], 12400232)
        self.assertEqual(search(output, 'distrito pequeno')[0]['source'], 'IBGE')
        self.assertEqual(search(output, 'aldeia pequena')[0]['timezone'], 'Europe/Lisbon')
        self.assertEqual(search(output, 'aldeia antiga')[0]['name'], 'Aldeia Antiga')
