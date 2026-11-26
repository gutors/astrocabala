"""Paginação e exportação local da revisão atual."""

from html import escape

from weasyprint import HTML, default_url_fetcher

from portal.report import first_page


class PageLimitError(ValueError):
    pass


def _safe_fetch(url, *args, **kwargs):
    if not url.startswith('data:'):
        raise ValueError('Recurso externo proibido durante a renderização')
    return default_url_fetcher(url, *args, **kwargs)


def _text(value):
    return escape(str(value or '')).replace('\n', '<br>')


def render_revision(chart, appointment, revision):
    if chart.get('birth', {}).get('historical_review_required'):
        raise ValueError('Confirme o horário histórico antes de exportar')
    if not chart.get('birth'):
        raise ValueError('O mapa precisa conter os dados de fuso e nascimento')
    page = first_page(chart, appointment['name'], appointment['birth_label'], appointment['location_label'])
    comments = ''.join(f'<section><h2>{_text(block["title"])}</h2><p>{_text(block.get("text"))}</p></section>'
                       for block in revision.get('comments', []))
    chapters = (f'<article class="report-page"><h1>Pontos comentados</h1>{comments}</article>'
                f'<article class="report-page"><h1>Tikun</h1><p>{_text(revision.get("tikun"))}</p></article>'
                f'<article class="report-page"><h1>Sua pergunta</h1><p>{_text(revision.get("question"))}</p>'
                f'<h2>Leitura</h2><p>{_text(revision.get("answer"))}</p></article>')
    style = '<style>.report-page { break-before: page; } .report-page section { margin: 0 0 7mm; } .report-page p { margin: 3mm 0 7mm; overflow-wrap: anywhere; }</style>'
    html = page.replace('<header>', style + '<header>', 1).replace('</html>', chapters + '</html>')
    document = HTML(string=html, url_fetcher=_safe_fetch).render()
    return html, document


def export_revision(chart, appointment, revision):
    _, document = render_revision(chart, appointment, revision)
    count = len(document.pages)
    if not 4 <= count <= 5:
        raise PageLimitError(f'O relatório tem {count} páginas; ajuste o conteúdo para 4 ou 5 páginas')
    return document.write_pdf()
