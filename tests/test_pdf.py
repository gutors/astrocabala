import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime

from portal.pdf import PageLimitError, export_revision, render_revision
from portal.service import calculate_exact


class PDFTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.environ.get('SWISS_EPHEMERIS_PATH')
        if not path:
            raise unittest.SkipTest('arquivos Swiss não configurados')
        location = {'name': 'Maceió', 'region': 'AL', 'country': 'Brasil', 'latitude': -9.665,
                    'longitude': -35.735, 'timezone': 'America/Maceio', 'source': 'IBGE', 'source_version': 'teste'}
        cls.chart = calculate_exact(datetime(1990, 7, 15, 10, 30), location, path)
        cls.appointment = {'name': 'Ana', 'birth_label': '15 de julho de 1990, 10h30', 'location_label': 'Maceió, AL'}
        cls.revision = {'comments': [{'title': 'Sol', 'text': 'Texto pessoal.'}], 'tikun': 'Uma leitura.',
                        'question': 'Minha questão?', 'answer': 'Minha resposta.'}

    def test_short_revision_has_five_to_seven_pages_and_pdf(self):
        html, document = render_revision(self.chart, self.appointment, self.revision)
        self.assertIn('Minha resposta.', html)
        self.assertIn(len(document.pages), (5, 6, 7))
        self.assertTrue(export_revision(self.chart, self.appointment, self.revision).startswith(b'%PDF-'))

    def test_element_panels_have_colored_backgrounds_in_rendered_pdf(self):
        if not shutil.which('pdftoppm'):
            self.skipTest('pdftoppm não instalado')
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            pdf = os.path.join(directory, 'report.pdf')
            with open(pdf, 'wb') as output:
                output.write(export_revision(self.chart, self.appointment, self.revision))
            subprocess.check_call(['pdftoppm', '-f', '3', '-l', '3', '-singlefile', '-png',
                                   pdf, os.path.join(directory, 'page')])
            with Image.open(os.path.join(directory, 'page.png')) as page:
                colors = dict((color, count) for count, color in page.convert('RGB').getcolors(page.width * page.height))
            for color in ((251, 232, 230), (237, 247, 240), (253, 245, 218), (237, 245, 252)):
                self.assertGreater(colors.get(color, 0), 1000, color)

    def test_long_revision_cannot_export(self):
        revision = {**self.revision, 'answer': ('Uma frase comprida com acentos e palavras para paginação. ' * 500)}
        with self.assertRaises(PageLimitError):
            export_revision(self.chart, self.appointment, revision)

    def test_unconfirmed_historical_time_cannot_export(self):
        chart = {**self.chart, 'birth': {**self.chart['birth'], 'historical_review_required': True}}
        with self.assertRaises(ValueError):
            export_revision(chart, self.appointment, self.revision)

    def test_pdf_retains_distinct_zodiac_and_planet_symbols(self):
        if not shutil.which('pdftotext'):
            self.skipTest('pdftotext não instalado')
        with tempfile.NamedTemporaryFile(suffix='.pdf') as output:
            output.write(export_revision(self.chart, self.appointment, self.revision))
            output.flush()
            text = subprocess.check_output(['pdftotext', '-layout', output.name, '-'], text=True)
        for item in ('♈ Áries', '♉ Touro', '♊ Gêmeos', '♀ Vênus', '♂ Marte'):
            self.assertIn(item, text)

    def test_pdf_includes_astrocabala_branding_and_astrologer_signature(self):
        html, document = render_revision(self.chart, self.appointment, self.revision)
        self.assertIn('brand-banner', html)
        self.assertIn('brand-colophon', html)
        self.assertIn('AstroCabala', html)
        self.assertIn('Gustavo Schmid de Jesus', html)
        self.assertIn('gustavoastrocabala@gmail.com', html)
        if shutil.which('pdftotext'):
            with tempfile.NamedTemporaryFile(suffix='.pdf') as output:
                output.write(document.write_pdf())
                output.flush()
                text = subprocess.check_output(['pdftotext', '-layout', output.name, '-'], text=True)
            self.assertIn('ASTROCABALA', text)
            self.assertIn('Gustavo Schmid de Jesus', text)
            self.assertIn('gustavoastrocabala@gmail.com', text)

    def test_pdf_renders_up_to_three_questions(self):
        revision = {
            **self.revision,
            'questions': [
                {'question': 'Primeira pergunta?', 'answer': 'Primeira resposta.'},
                {'question': 'Segunda pergunta?', 'answer': 'Segunda resposta.'},
                {'question': 'Terceira pergunta?', 'answer': 'Terceira resposta.'},
            ],
        }
        html, document = render_revision(self.chart, self.appointment, revision)
        self.assertIn('Suas perguntas', html)
        self.assertIn('Pergunta 1', html)
        self.assertIn('Pergunta 2', html)
        self.assertIn('Pergunta 3', html)
        self.assertIn('Segunda resposta.', html)
        self.assertIn('Terceira resposta.', html)
        self.assertTrue(document.write_pdf().startswith(b'%PDF-'))
