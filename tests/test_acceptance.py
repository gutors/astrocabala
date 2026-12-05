"""Exemplos de aceitação do plano; a comparação visual exige prova separada."""
import concurrent.futures
import contextlib
import io
import json
import logging
import os
import re
import sqlite3
import subprocess
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.etree import ElementTree as ET
from unittest.mock import patch

from portal.app import create_app
from portal.civil_time import civil_day_window, offset_segments, utc_candidates
from portal.domain import WEIGHTS, element_score, sign_for_longitude, tikun_for_sign
from portal.locations import municipality_seat, search
from portal.natal import EphemerisError, calculate_instant
from portal.pdf import export_revision
from portal.report import first_page
from portal.service import calculate_exact, calculate_range
from portal.storage import RevisionConflict, Storage
from portal.wheel import wheel_svg
from portal.window import _refine_body_intervals, calculate_window
from scripts.build_catalog import dtb_municipalities
from ephemvis.wheel import SIGN_GLYPHS

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
EPHE = ROOT / os.environ.get('SWISS_EPHEMERIS_PATH', 'data/ephe')
MACEIO = {'name': 'Maceió', 'region': 'AL', 'country': 'Brasil', 'latitude': -9.665,
          'longitude': -35.735, 'timezone': 'America/Maceio', 'source': 'IBGE', 'source_version': 'teste'}
SAO = {**MACEIO, 'name': 'São Paulo', 'region': 'SP', 'latitude': -23.55, 'longitude': -46.63,
       'timezone': 'America/Sao_Paulo'}
APPOINTMENT = {'name': 'Pessoa Exemplo', 'birth_label': '15/07/1990, 10h30', 'location_label': 'Maceió, AL'}
REVISION = {'comments': [{'title': 'Sol', 'text': 'Texto sobre o Sol.'}], 'tikun': 'Correção pessoal.',
            'question': 'Qual é meu caminho?', 'answer': 'Minha leitura autoral.'}


class AcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (DATA / 'catalog.sqlite').exists() or not (EPHE / 'sepl_18.se1').exists():
            raise unittest.SkipTest('catálogo e efemérides locais não configurados')
        cls.chart = calculate_exact(datetime(1990, 7, 15, 10, 30), MACEIO, EPHE)

    def app_client(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)
        (path / 'catalog.sqlite').symlink_to(DATA / 'catalog.sqlite')
        (path / 'ephe').symlink_to(EPHE)
        app = create_app(path)
        app.testing = True
        client = app.test_client()
        initial = client.get('/')
        token = re.search(rb'name="csrf" value="([^"]+)"', initial.data).group(1).decode()
        return client, token

    def create_case(self, client, token, **overrides):
        place = next(item for item in search(DATA / 'catalog.sqlite', 'maceio') if item['source'] == 'IBGE' and item['region'] == 'AL')
        payload = {'csrf': token, 'name': 'Pessoa Exemplo', 'birth_date': '1990-07-15', 'birth_time': '10:30',
                   'location_id': place['id'], 'question': 'Qual é meu caminho?'}
        response = client.post('/calcular', data={**payload, **overrides})
        self.assertEqual(response.status_code, 302)
        return response.location

    def review(self, client, token, chart_url, **overrides):
        payload = {'csrf': token, 'version': '0', 'points': ['sun'], 'comment_sun': 'Texto sobre o Sol.',
                   'tikun': 'Correção pessoal.', 'question': 'Qual é meu caminho?', 'answer': 'Minha leitura autoral.'}
        response = client.post(chart_url + '/revisar', data={**payload, **overrides})
        self.assertEqual(response.status_code, 200)
        ident = re.search(rb'/revisoes/(\d+)/previa', response.data).group(1).decode()
        return response, ident

    def test_ac_01(self):
        client, _ = self.app_client()
        page = client.get('/').get_data(as_text=True)
        for field in ('name', 'birth_date', 'birth_time', 'time_certainty', 'location_id', 'question'):
            self.assertIn(f'name="{field}"', page)

    def test_ac_02(self):
        catalog = DATA / 'catalog.sqlite'
        self.assertEqual(search(catalog, 'sAO paULO')[0]['region'], 'SP')
        self.assertGreaterEqual(len({r['region'] for r in search(catalog, 'Bom Jesus') if r['country'] == 'Brasil'}), 2)
        self.assertEqual(search(catalog, 'Lisboa')[0]['country'], 'Portugal')

    def test_ac_03(self):
        dtb = dtb_municipalities(DATA / 'sources/DTB_2025.zip')
        with contextlib.closing(sqlite3.connect(DATA / 'catalog.sqlite')) as db:
            seats = {row[0] for row in db.execute('SELECT municipality_code FROM locations WHERE is_seat=1')}
            small = db.execute("SELECT population FROM locations WHERE name='Laufnitzgraben' AND country='Austria' LIMIT 1").fetchone()
        self.assertEqual(set(dtb), seats)
        self.assertEqual(municipality_seat(DATA / 'catalog.sqlite', '3550308')['name'], 'São Paulo')
        self.assertTrue(any(r['municipality'] == "Alta Floresta D'Oeste" for r in search(DATA / 'catalog.sqlite', 'Izidolandia')))
        self.assertLess(small[0], 500)
        self.assertEqual(search(DATA / 'catalog.sqlite', 'Laufnitzgraben')[0]['country'], 'Austria')

    def test_ac_04(self):
        client, token = self.app_client()
        page = client.get('/').get_data(as_text=True)
        self.assertIn('Informar local manualmente', page)
        result = client.post('/calcular', data={'csrf': token, 'name': 'Pessoa', 'birth_date': '1990-07-15',
            'birth_time': '10:30', 'manual': 'yes', 'manual_confirmed': 'yes', 'manual_name': 'Maceió',
            'manual_region': 'AL', 'manual_country': 'Brasil', 'manual_latitude': '-9.665',
            'manual_longitude': '-35.735', 'manual_timezone': 'America/Maceio'})
        self.assertEqual(result.status_code, 302)
        self.assertIn('America/Maceio', client.get(result.location).get_data(as_text=True))

    def test_ac_05(self):
        start, end = civil_day_window(date(2019, 2, 16), 'America/Sao_Paulo')
        self.assertEqual([x['offset_seconds'] for x in offset_segments(start, end, 'America/Sao_Paulo')], [-7200, -10800])
        chart = calculate_exact(datetime(1960, 1, 1, 12), MACEIO, EPHE)
        self.assertTrue(chart['birth']['historical_review_required'])
        with self.assertRaises(ValueError):
            calculate_range(datetime(1960, 1, 1, 10), datetime(1960, 1, 1, 11), MACEIO, EPHE,
                            historical_review={'kind': 'correction', 'offset_seconds': -10800, 'source': 'registro'})
        first, middle, last = datetime(1960, 1, 1, 10), datetime(1960, 1, 1, 11), datetime(1960, 1, 1, 12)
        rules = {'kind': 'corrections', 'segments': [
            {'start': first, 'end': middle, 'offset_seconds': -7200, 'source': 'Fonte A'},
            {'start': middle, 'end': last, 'offset_seconds': -10800, 'source': 'Fonte B'}]}
        chart = calculate_range(first, last, MACEIO, EPHE, historical_review=rules)
        self.assertEqual([x['offset_seconds'] for x in chart['birth']['offset_segments']], [-7200, -10800])
        client, token = self.app_client()
        url = self.create_case(client, token, birth_date='1960-01-01')
        self.review(client, token, url, answer='Leitura preservada')
        confirmed = client.post(url + '/conferir-fuso', data={'csrf': token, 'choice': 'iana'})
        self.assertEqual(confirmed.status_code, 302)
        self.assertIn('Leitura preservada', client.get(confirmed.location).get_data(as_text=True))
        _, ident = self.review(client, token, confirmed.location, version='1', answer='Leitura preservada')
        self.assertEqual(client.post(f'/revisoes/{ident}/exportar', data={'csrf': token}).status_code, 302)

    def test_ac_06(self):
        for year, hour in ((2018, 14), (2020, 15)):
            chart = calculate_exact(datetime(year, 12, 1, 12), SAO, EPHE)
            self.assertEqual(datetime.fromisoformat(chart['utc']).hour, hour)
            self.assertIn('sun', chart['points'])
            self.assertEqual(chart['birth']['location']['name'], 'São Paulo')

    def test_ac_07(self):
        self.assertEqual(utc_candidates(datetime(2018, 11, 4, 0, 30), 'America/Sao_Paulo'), [])
        with self.assertRaises(ValueError):
            calculate_exact(datetime(2019, 2, 16, 23, 30), SAO, EPHE)
        self.assertEqual(len(utc_candidates(datetime(2019, 2, 16, 23, 30), 'America/Sao_Paulo')), 2)

    def test_ac_08(self):
        chart = calculate_range(datetime(1990, 7, 15, 10, 30), datetime(1990, 7, 15, 12, 30), MACEIO, EPHE)
        self.assertEqual(chart['points']['ascendant']['possible_signs'], ['libra', 'scorpio'])
        self.assertEqual(len(chart['house_ranges']), 12)
        self.assertLess(chart['house_ranges'][0]['minimum'], chart['house_ranges'][0]['maximum'])
        self.assertTrue(any('não comprova' in warning for warning in chart['warnings']))
        start = datetime(2024, 3, 20, 2, 30, tzinfo=timezone.utc)
        near_boundary = calculate_window(start, start + timedelta(minutes=5), 0, 0, EPHE)
        self.assertEqual(near_boundary['points']['sun']['sign'], 'pisces')
        self.assertEqual(near_boundary['points']['sun']['possible_signs'], ['pisces'])
        start = datetime(2024, 3, 20, 2, 55, tzinfo=timezone.utc)
        near_boundary = calculate_window(start, start + timedelta(minutes=5), 0, 0, EPHE)
        self.assertEqual(near_boundary['points']['sun']['sign'], 'pisces')
        crossing = calculate_window(start + timedelta(minutes=10), start + timedelta(minutes=12), 0, 0, EPHE)
        self.assertIsNone(crossing['points']['sun']['sign'])
        self.assertEqual(set(crossing['points']['sun']['possible_signs']), {'aries', 'pisces'})
        last_second = datetime(2024, 3, 20, 3, 6, 23, tzinfo=timezone.utc)
        almost = calculate_window(last_second, last_second + timedelta(seconds=1.2), 0, 0, EPHE)
        self.assertIsNone(almost['points']['sun']['sign'])
        self.assertEqual(set(almost['points']['sun']['possible_signs']), {'aries', 'pisces'})

    def test_refinement_detects_return_to_original_sign(self):
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)

        def sample(at):
            elapsed = (at - start).total_seconds()
            longitude = 29.9997 + 0.0008 * min(elapsed, 60 - elapsed) / 30
            return {'points': {'sun': {'longitude': longitude, 'sign': sign_for_longitude(longitude),
                                        'speed': 2.31 + elapsed / 1000}}}

        end = start + timedelta(seconds=60)
        values, uncertain = _refine_body_intervals('sun', [[(start, sample(start)), (end, sample(end))]], sample)
        self.assertEqual({value['sign'] for value in values} | uncertain, {'aries', 'taurus'})
        self.assertEqual([value['speed'] for value in values], sorted(value['speed'] for value in values))

        with patch('portal.window.MAX_REFINEMENTS_PER_POINT', 0):
            values, uncertain = _refine_body_intervals('sun', [[(start, sample(start)), (end, sample(end))]], sample)
        self.assertEqual({value['sign'] for value in values} | uncertain, {'aries', 'taurus'})

    def test_refinement_keeps_separate_windows_separate(self):
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        aries = {'points': {'sun': {'longitude': 29.9999, 'sign': 'aries', 'speed': 1}}}
        taurus = {'points': {'sun': {'longitude': 30.0001, 'sign': 'taurus', 'speed': 1}}}
        windows = [[(start, aries), (start + timedelta(seconds=1), aries)],
                   [(start + timedelta(hours=1), taurus), (start + timedelta(hours=1, seconds=1), taurus)]]
        sampled = []
        def sample_within_windows(at):
            sampled.append(at)
            if start < at < start + timedelta(seconds=1):
                return aries
            if start + timedelta(hours=1) < at < start + timedelta(hours=1, seconds=1):
                return taurus
            self.fail('Não deve amostrar o intervalo que separa as janelas')
        values, uncertain = _refine_body_intervals('sun', windows, sample_within_windows)
        self.assertTrue(any(at < start + timedelta(seconds=1) for at in sampled))
        self.assertTrue(any(at > start + timedelta(hours=1) for at in sampled))
        self.assertEqual({value['sign'] for value in values} | uncertain, {'aries', 'taurus'})

    def test_ac_09(self):
        start = datetime(1990, 7, 15)
        chart = calculate_range(start, start + timedelta(days=1), MACEIO, EPHE, unknown=True)
        self.assertIsNone(chart['houses'])
        self.assertIsNone(chart['points']['ascendant'])
        self.assertIsNone(chart['points']['midheaven'])
        self.assertEqual(chart['points']['moon']['possible_signs'], ['aries', 'taurus'])
        root = ET.fromstring(wheel_svg(chart))
        ns = {'s': 'http://www.w3.org/2000/svg'}
        self.assertEqual(len(next(x for x in root.findall('s:g', ns) if x.get('aria-label') == 'Signos do zodíaco')), 12)
        self.assertFalse([x for x in root.findall('s:text', ns) if 'planet' in x.get('class', '').split()])

    def test_ac_10(self):
        chart = calculate_instant(datetime(2000, 1, 1, 12, tzinfo=timezone.utc), 89, 0, EPHE)
        self.assertIsNone(chart['houses'])
        self.assertTrue(any('Placidus' in w for w in chart['warnings']))
        polar = {**MACEIO, 'name': 'Tromsø', 'latitude': 69.65, 'longitude': 18.96,
                 'timezone': 'Europe/Oslo'}
        natal = calculate_exact(datetime(2000, 1, 1, 12), polar, EPHE)
        self.assertIsNone(natal['houses'])
        self.assertTrue(export_revision(natal, APPOINTMENT, REVISION).startswith(b'%PDF-'))
        client, token = self.app_client()
        url = self.create_case(client, token, birth_date='2000-01-01', birth_time='12:00', manual='yes',
                               manual_confirmed='yes', manual_name='Tromsø', manual_region='Troms',
                               manual_country='Noruega', manual_latitude='69.65', manual_longitude='18.96',
                               manual_timezone='Europe/Oslo')
        self.assertIn('Casas Placidus indisponíveis', client.get(url).get_data(as_text=True))
        _, ident = self.review(client, token, url)
        exported = client.post(f'/revisoes/{ident}/exportar', data={'csrf': token})
        self.assertTrue(client.get(exported.location).data.startswith(b'%PDF-'))

    def test_ac_11(self):
        with self.assertRaises(EphemerisError):
            calculate_instant(datetime(1990, 7, 15, 13, tzinfo=timezone.utc), -9, -35, '/nonexistent')

    def test_ac_12(self):
        self.assertEqual(sign_for_longitude(29.999999), 'aries')
        self.assertEqual(sign_for_longitude(30), 'taurus')
        self.assertEqual(self.chart['schema_version'], 1)
        self.assertEqual(self.chart['engine']['source'], 'Swiss Ephemeris')
        self.assertEqual({x['name'] for x in self.chart['engine']['files']}, {'sepl_18.se1', 'semo_18.se1'})
        self.assertEqual(self.chart['birth']['timezone_rules']['version'], '2025.2')

    def test_ac_14(self):
        page = first_page(self.chart, **{'name': APPOINTMENT['name'], 'birth': APPOINTMENT['birth_label'], 'location': APPOINTMENT['location_label']})
        for name in ('Áries', 'Touro', 'Gêmeos', 'Câncer', 'Leão', 'Virgem', 'Libra', 'Escorpião', 'Sagitário', 'Capricórnio', 'Aquário', 'Peixes', 'Ascendente', 'Meio do Céu', '℞'):
            self.assertIn(name, page)
        for glyph in SIGN_GLYPHS:
            self.assertIn(glyph, page)
        for name, glyph in (('Sol', '☉'), ('Lua', '☽'), ('Vênus', '♀'), ('Marte', '♂')):
            self.assertIn(name, page)
            self.assertIn(glyph, page)

    def test_ac_15(self):
        signs = {key: item['sign'] for key, item in self.chart['points'].items() if item}
        score = element_score(signs)
        self.assertEqual(score['confirmed'], 22)
        self.assertEqual(score['totals'], {'Fogo': 5, 'Terra': 5, 'Ar': 6, 'Água': 6})
        for point, weight in WEIGHTS.items():
            values = dict.fromkeys(WEIGHTS, None)
            values[point] = 'aries'
            self.assertEqual(element_score(values)['totals']['Fogo'], weight)

    def test_ac_16(self):
        signs = dict.fromkeys(WEIGHTS, 'aries')
        signs['ascendant'] = signs['midheaven'] = None
        self.assertEqual(element_score(signs)['confirmed'], 18)
        signs['moon'] = None
        result = element_score(signs)
        self.assertEqual(result['confirmed'], 15)
        self.assertEqual(set(result['pending']), {'ascendant', 'midheaven', 'moon'})

    def test_ac_17(self):
        self.assertEqual(self.chart['points']['north_node']['sign'], 'aquarius')
        self.assertEqual(tikun_for_sign('aquarius')['nodes']['south_node']['sign'], 'leo')
        stable_start = datetime(1990, 7, 15, 10, 30)
        stable = calculate_range(stable_start, stable_start + timedelta(minutes=5), MACEIO, EPHE)
        self.assertEqual(stable['points']['north_node']['possible_signs'], ['aquarius'])
        self.assertIsNone(stable['points']['north_node']['sign'])
        stable_score = element_score({key: value['sign'] for key, value in stable['points'].items() if value})
        self.assertIn('north_node', stable_score['pending'])
        self.assertIsNone(tikun_for_sign(stable['points']['north_node']['sign']))
        start = datetime(2023, 7, 17, 16)
        chart = calculate_range(start, start + timedelta(hours=2), MACEIO, EPHE)
        self.assertEqual(set(chart['points']['north_node']['possible_signs']), {'aries', 'taurus'})
        self.assertIsNone(chart['points']['north_node']['sign'])
        self.assertIsNone(chart['points']['south_node']['sign'])
        self.assertIsNone(tikun_for_sign(chart['points']['north_node']['sign']))
        score = element_score({key: value['sign'] for key, value in chart['points'].items() if value})
        self.assertIn('north_node', score['pending'])
        html = first_page(chart, 'Pessoa', '17/07/2023', 'Maceió')
        self.assertIn('Pendente (amostras: Áries / Touro)', html)

    def test_ac_18(self):
        client, token = self.app_client()
        page = client.get(self.create_case(client, token)).get_data(as_text=True)
        for key in ('sun', 'moon', 'ascendant'):
            self.assertRegex(page, f'name="points" value="{key}" checked')
        self.assertIn('value="mercury"', page)
        self.assertIn('value="aspect_', page)

    def test_ac_19(self):
        client, token = self.app_client()
        url = self.create_case(client, token)
        _, ident = self.review(client, token, url, points=['mars'], comment_mars='Texto de Marte')
        html = client.get(f'/revisoes/{ident}/previa').get_data(as_text=True)
        self.assertIn('Texto de Marte', html)
        self.assertNotIn('Texto sobre o Sol.', html)
        self.assertIn('22 pontos no total', html)

    def test_ac_20(self):
        client, token = self.app_client()
        url = self.create_case(client, token)
        _, ident = self.review(client, token, url, question='Pergunta editada', tikun='Tikun editado', answer='Resposta editada')
        html = client.get(f'/revisoes/{ident}/previa').get_data(as_text=True)
        for text in ('Pergunta editada', 'Tikun editado', 'Resposta editada'):
            self.assertIn(text, html)

    def test_ac_20_offline_session(self):
        with patch('socket.socket.connect', side_effect=AssertionError('rede indisponível')):
            client, token = self.app_client()
            url = self.create_case(client, token)
            _, ident = self.review(client, token, url, answer='Texto escrito sem rede')
            self.assertIn('Texto escrito sem rede', client.get(f'/revisoes/{ident}/previa').get_data(as_text=True))
            exported = client.post(f'/revisoes/{ident}/exportar', data={'csrf': token})
            self.assertTrue(client.get(exported.location).data.startswith(b'%PDF-'))

    def test_ac_21(self):
        client, token = self.app_client()
        url = self.create_case(client, token)
        _, ident = self.review(client, token, url)
        html = client.get(f'/revisoes/{ident}/previa').get_data(as_text=True)
        labels = [
            'Mapa natal de Pessoa Exemplo',
            'Principais aspectos',
            'Tríade da Personalidade',
            'Os quatro elementos',
            '<h1>Tikun - Conserto da Alma</h1>',
            'Sua pergunta',
            '<h2>Leitura</h2>',
        ]
        positions = [html.index(label) for label in labels]
        self.assertEqual(positions, sorted(positions))

    def test_ac_22(self):
        pdf = export_revision(self.chart, APPOINTMENT, REVISION)
        with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
            f.write(pdf); f.flush()
            info = subprocess.check_output(['pdfinfo', f.name], text=True)
            text = subprocess.check_output(['pdftotext', '-layout', f.name, '-'], text=True)
        self.assertRegex(info, r'Pages:\s+[567]')
        self.assertIn('A4', info)
        for term in ('Minha leitura autoral.', '♉ Touro', '♀ Vênus'):
            self.assertIn(term, text)

    def test_ac_23(self):
        client, token = self.app_client()
        url = self.create_case(client, token)
        text = 'Texto longo com acentos. ' * 900
        response, ident = self.review(client, token, url, answer=text)
        self.assertIn('Ajuste o conteúdo', response.get_data(as_text=True))
        self.assertNotIn('>Exportar PDF</button>', response.get_data(as_text=True))
        self.assertEqual(client.post(f'/revisoes/{ident}/exportar', data={'csrf': token}).status_code, 400)
        self.assertIn(text, client.get(url).get_data(as_text=True))
        short, _ = self.review(client, token, url, version='1', answer='Texto menor')
        self.assertIn('>Exportar PDF</button>', short.get_data(as_text=True))
        over, ident = self.review(client, token, url, version='2', answer='Texto longo com acentos. ' * 800)
        self.assertIn('Ajuste o conteúdo', over.get_data(as_text=True))
        self.assertEqual(client.post(f'/revisoes/{ident}/exportar', data={'csrf': token}).status_code, 400)

    def test_ac_24(self):
        client, token = self.app_client()
        url = self.create_case(client, token)
        _, first = self.review(client, token, url)
        old = client.post(f'/revisoes/{first}/exportar', data={'csrf': token})
        old_pdf = client.get(old.location).data
        _, second = self.review(client, token, url, version='1', answer='Outra leitura')
        new = client.post(f'/revisoes/{second}/exportar', data={'csrf': token})
        self.assertEqual(client.get(old.location).data, old_pdf)
        self.assertNotEqual(old.location, new.location)
        self.assertIn('Revisão 1', client.get(url).get_data(as_text=True))

    def test_concurrent_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Storage(Path(tmp) / 'data.sqlite')
            chart = store.save_chart(store.create_appointment({'name': 'A'}), {'version': 1})
            def save(text):
                try:
                    return store.save_revision(chart, {'text': text}, 0)
                except RevisionConflict:
                    return 'conflict'
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(pool.map(save, ['A', 'B']))
            self.assertEqual(outcomes.count('conflict'), 1)

    def test_private_logs(self):
        client, token = self.app_client()
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        root = logging.getLogger()
        root.addHandler(handler)
        try:
            url = self.create_case(client, token, name='Nome Privado', question='Pergunta Privada')
            _, ident = self.review(client, token, url, answer='Resposta Privada')
            client.post(f'/revisoes/{ident}/exportar', data={'csrf': token})
        finally:
            root.removeHandler(handler)
        for private in ('Nome Privado', 'Pergunta Privada', 'Resposta Privada', '1990-07-15'):
            self.assertNotIn(private, stream.getvalue())

    def test_reopen_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'data.sqlite'
            store = Storage(path)
            chart = store.save_chart(store.create_appointment({'name': 'A'}), {'version': 1})
            first, _ = store.save_revision(chart, {'question': 'Por quê?', 'answer': 'Ação'}, 0)
            reopened = Storage(path).get_revision(first)['data']
            second, _ = store.save_revision(chart, reopened, 1)
            self.assertEqual(store.get_revision(second)['data'], reopened)

    def test_save_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'data.sqlite'
            store = Storage(path)
            chart = store.save_chart(store.create_appointment({'name': 'A'}), {'version': 1})
            with contextlib.closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TRIGGER fail_revision BEFORE INSERT ON revisions BEGIN SELECT RAISE(ABORT, 'falha'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                store.save_revision(chart, {'answer': 'não salvo'}, 0)
            self.assertIsNone(store.latest_revision(chart))
            with contextlib.closing(sqlite3.connect(path)) as db, db:
                db.execute('DROP TRIGGER fail_revision')
            _, number = store.save_revision(chart, {'answer': 'ok'}, 0)
            self.assertEqual(number, 1)
