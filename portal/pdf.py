"""Paginação e exportação local da revisão atual."""

from html import escape

from weasyprint import HTML, default_url_fetcher

from portal.branding import report_colophon_html
from portal.domain import normalize_questions
from portal.report import comments_page, elements_page, first_page, tikun_page, transits_page

MIN_REPORT_PAGES = 5
MAX_REPORT_PAGES = 7


class PageLimitError(ValueError):
    pass


def _safe_fetch(url, *args, **kwargs):
    if not url.startswith('data:'):
        raise ValueError('Recurso externo proibido durante a renderização')
    return default_url_fetcher(url, *args, **kwargs)


def _text(value):
    return escape(str(value or '')).replace('\n', '<br>')


REPORT_STYLES = """<style>
  .report-page { break-before: page; }
  .report-page h1 { font: 22pt/1.08 Georgia, serif; margin: 0 0 3mm; border-bottom: 1px solid #c4d0c8; padding-bottom: 2mm; }
  .report-page h2 { font: 14pt/1.18 Georgia, serif; margin: 4mm 0 2mm; color: #172e2b; }
  .report-page h3 { font: 11pt/1.2 Georgia, serif; margin: 0 0 1.6mm; color: #172e2b; }
  .report-page section { margin: 0 0 5mm; }
  .report-page p { margin: 2mm 0 3.5mm; overflow-wrap: anywhere; }
  .page-head { display: flex; justify-content: space-between; align-items: baseline; gap: 4mm; border-bottom: 1px solid #c4d0c8; padding-bottom: 2mm; margin-bottom: 3mm; }
  .page-head h1 { border: 0; padding: 0; margin: 0; font-size: 20pt; white-space: nowrap; }
  .page-meta { font-size: 9pt; color: #465e58; margin: 0; white-space: nowrap; }
  .el-intro { font-size: 9pt; color: #364d47; margin: 0 0 3mm; }
  .el-note { font-size: 8.6pt; color: #725204; background: #fdf5da; padding: 1.8mm 2.8mm; border-left: 2pt solid #725204; margin: 0 0 3mm; }
  .el-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 3.2mm; margin-bottom: 4mm; }
  .el-card { border-top: 2.2pt solid var(--ink); padding: 2.4mm 3mm; break-inside: avoid; }
  .el-card-head { display: flex; justify-content: space-between; align-items: center; gap: 2mm; margin-bottom: 1.5mm; }
  .el-card-head h3 { color: var(--ink); font: 700 11pt/1.15 Arial, sans-serif; margin: 0; display: inline-flex; align-items: center; gap: 1.5mm; }
  .el-icon { flex: 0 0 auto; display: inline-block; vertical-align: middle; }
  .el-badge { font-size: 7.6pt; font-weight: 700; padding: .5mm 2mm; border-radius: 999px; white-space: nowrap; }
  .el-badge-low { background: #fff; color: #ae352d; border: 1px solid #e3a7a1; }
  .el-badge-balanced { background: #fff; color: #1b6644; border: 1px solid #a9d4b8; }
  .el-badge-high { background: #ae352d; color: #fff; }
  .el-score-row { display: flex; align-items: center; gap: 2.5mm; margin-bottom: 1.8mm; font-size: 8.6pt; color: #172e2b; }
  .el-bar { flex: 1; height: 2.2mm; background: rgba(255, 255, 255, .75); border-radius: 999px; overflow: hidden; }
  .el-bar-fill { height: 100%; background: var(--ink); }
  .el-signs { display: flex; flex-wrap: wrap; gap: 2.5mm; list-style: none; padding: 0; margin: 0 0 1.6mm; }
  .el-signs li { display: inline-flex; align-items: center; gap: .8mm; font-size: 8.3pt; color: #172e2b; }
  .el-sign-sym { position: relative; display: inline-flex; align-items: center; justify-content: center; width: 4mm; color: var(--ink); font-size: 10pt; }
  .el-sign-sym .symbol-text { opacity: 0; }
  .el-sign-sym svg { position: absolute; left: 0; }
  .el-essence { font-size: 8.3pt; color: #364d47; margin: 0 0 1.4mm !important; }
  .el-contrib { font-size: 8pt; color: #465e58; margin: 0 !important; }
  .el-recs { border-top: 1px solid #c4d0c8; padding-top: 3mm; }
  .el-recs h2 { margin: 0 0 3mm; font: 14.5pt/1.15 Georgia, serif; color: #172e2b; }
  .el-rec-card { border-left: 3pt solid var(--ink); border-radius: 0 2mm 2mm 0; padding: 3mm 3.6mm; margin-bottom: 3.2mm; break-inside: avoid; }
  .el-rec-head { display: flex; align-items: center; gap: 1.8mm; padding-bottom: 1.8mm; margin-bottom: 2.2mm; border-bottom: 1px solid rgba(23, 46, 43, .14); }
  .el-rec-head h3 { margin: 0; color: var(--ink); font: 700 11pt/1.2 Georgia, serif; }
  .el-rec-summary { font-size: 9.2pt; line-height: 1.42; color: #172e2b; margin: 0 0 2.4mm !important; }
  .el-rec-sub { margin: 2mm 0 1.4mm; font: 700 8.2pt/1.2 Arial, sans-serif; text-transform: uppercase; letter-spacing: .05em; color: var(--ink); }
  .el-rec-list { margin: 0; padding-left: 4.5mm; list-style: disc; }
  .el-rec-list li { display: list-item; font-size: 9pt; line-height: 1.38; color: #1f3733; margin-bottom: 1.2mm; min-height: 0; }
  .el-rec-list li::marker { color: var(--ink); }
  .el-rec-note { background: #f2f6f3; border-left: 2.5pt solid #1b6644; border-radius: 0 2mm 2mm 0; padding: 2.6mm 3.4mm; margin-bottom: 2.8mm; }
  .el-rec-note p { font-size: 9.2pt; line-height: 1.42; color: #172e2b; margin: 0 0 1.6mm !important; }
  .el-rec-note p:last-child { margin-bottom: 0 !important; }
  .tikun-intro { font-size: 8.6pt; color: #2b443e; background: #f2f6f3; border-left: 2.2pt solid #1b6644; padding: 2.2mm 3mm; margin: 0 0 2.6mm; }
  .tikun-inline-sym, .tikun-node-sym { font-family: 'Astroglyphs 2K', 'Segoe UI Symbol', 'Noto Sans Symbols2', 'Apple Symbols', sans-serif; font-size: 10.5pt; color: var(--ink, #172e2b); }
  .tikun-axis-title { margin: 0 0 2.2mm !important; font: 13.5pt/1.15 Georgia, serif; color: #172e2b; }
  .tikun-nodes { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 3mm; margin-bottom: 2.8mm; }
  .tikun-node-card { border-top: 2.4pt solid var(--ink); border-radius: 0 0 1.8mm 1.8mm; padding: 2.2mm 3mm; break-inside: avoid; }
  .tikun-node-tag { display: inline-flex; align-items: center; gap: 1.2mm; font-size: 7.5pt; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--ink); margin-bottom: .8mm; }
  .tikun-node-sign { display: flex; align-items: center; gap: 1.4mm; margin-bottom: .8mm; }
  .tikun-node-sign svg { width: 4.2mm; height: 4.2mm; flex: 0 0 auto; }
  .tikun-node-sign strong { font-size: 10.5pt; color: #172e2b; }
  .tikun-node-card p { font-size: 7.9pt; color: #364d47; margin: 0 !important; }
  .tikun-section { border-left: 3pt solid var(--ink); border-radius: 0 2mm 2mm 0; padding: 2.4mm 3.2mm; margin: 0 0 2.8mm !important; break-inside: avoid; }
  .tikun-section h3 { display: flex; align-items: center; gap: 1.4mm; color: var(--ink); font: 700 10.5pt/1.2 Georgia, serif; margin: 0 0 1.2mm !important; padding-bottom: 1.2mm; border-bottom: 1px solid rgba(23, 46, 43, .14); }
  .tikun-section-lead { font-size: 8.2pt; font-style: italic; color: #364d47; margin: 0 0 2mm !important; }
  .tikun-subgrid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 3mm; }
  .tikun-subblock { background: rgba(255, 255, 255, .68); border-radius: 1.4mm; padding: 2mm 2.4mm; }
  .tikun-subblock h4 { margin: 0 0 1.2mm; font: 700 8.2pt/1.2 Arial, sans-serif; text-transform: uppercase; letter-spacing: .04em; color: var(--ink); }
  .tikun-subblock p { font-size: 8.1pt; line-height: 1.34; margin: 0 0 1.2mm !important; color: #172e2b; }
  .tikun-subblock p:last-child { margin-bottom: 0 !important; }
  .tikun-north p { font-size: 8.3pt; line-height: 1.36; margin: 0 0 1.4mm !important; color: #172e2b; }
  .tikun-actions { font-size: 8.3pt; margin: 1.4mm 0; color: #172e2b; }
  .tikun-actions ul { margin: .8mm 0 1.4mm; padding-left: 4.5mm; list-style: disc; }
  .tikun-actions li { display: list-item; font-size: 8.2pt; line-height: 1.34; margin-bottom: .7mm; min-height: 0; }
  .tikun-actions li::marker { color: var(--ink); }
  .tikun-healing { background: rgba(255, 255, 255, .82); border-left: 2pt solid var(--ink); padding: 1.5mm 2.4mm; margin-top: 1.6mm !important; margin-bottom: 0 !important; }
  .tikun-authorial { border-top: 1px solid #c4d0c8; padding-top: 2.2mm; margin-top: 2.2mm !important; }
  .tikun-authorial p { font-size: 8.8pt; margin: 1.4mm 0 !important; }
  .tikun-authorial ul { margin: 1mm 0 2mm; padding-left: 4.5mm; list-style: disc; }
  .tikun-authorial li { display: list-item; font-size: 8.8pt; margin-bottom: .8mm; min-height: 0; }
  .comments-intro { font-size: 9.1pt; color: #364d47; margin: 0 0 3.6mm !important; }
  .comment-card { background: #fbfcfb; border: 1px solid #d4dfd8; border-left: 3pt solid #1b6644; border-radius: 0 2mm 2mm 0; padding: 3mm 3.8mm; margin: 0 0 3.8mm !important; break-inside: avoid; }
  .comment-head { display: flex; align-items: center; gap: 2mm; padding-bottom: 1.6mm; margin-bottom: 2mm; border-bottom: 1px solid #e2eae5; }
  .comment-head h2 { margin: 0 !important; font: 13.5pt/1.15 Georgia, serif; color: #172e2b; display: inline-flex; align-items: center; gap: 1.2mm; flex-wrap: wrap; }
  .comment-sign-sym { position: relative; display: inline-flex; align-items: center; justify-content: center; width: 4.5mm; height: 4.5mm; color: var(--ink); font-size: 11.5pt; }
  .comment-sign-sym .symbol-text { opacity: 0; }
  .comment-sign-sym svg { position: absolute; left: 0; top: 0; width: 4.5mm; height: 4.5mm; }
  .comment-sym { font-family: 'Astroglyphs 2K', 'Segoe UI Symbol', 'Noto Sans Symbols2', 'Apple Symbols', sans-serif; font-size: 14pt; color: #1b6644; line-height: 1; }
  .comment-sym .rx { margin-left: .3mm; font-family: Arial, sans-serif; font-size: 8.5pt; font-weight: 700; color: #ae352d; }
  .comment-axis { font: 700 9.5pt/1 Arial, sans-serif; color: #1b6644; padding: .5mm 1.5mm; background: #edf7f0; border-radius: 1mm; }
  .comment-desc { font-size: 8.4pt; font-style: italic; color: #465e58; background: #f2f6f3; padding: 1.8mm 2.6mm; border-radius: 1.2mm; margin: 0 0 2.2mm !important; }
  .comment-body p { font-size: 9.4pt; line-height: 1.44; color: #172e2b; margin: 0 0 2mm !important; }
  .comment-body p:last-child { margin-bottom: 0 !important; }
  .comment-empty { color: #5b706a; font-style: italic; }
  .qa-section { border-top: 1px solid #d4dfd8; padding-top: 3mm; margin-top: 3.5mm; break-inside: avoid; }
  .qa-section:first-of-type { border-top: 0; padding-top: 0; margin-top: 0; }
  .qa-section h2 { margin: 0 0 1.6mm; }
  .qa-section h3 { margin: 2.4mm 0 1.2mm; color: #245c4a; }
  .transits-intro p { font-size: 9.2pt; line-height: 1.44; color: #172e2b; margin: 0 0 2.6mm !important; }
  .transits-houses-box { background: #f2f6f3; border: 1px solid #d4dfd8; border-radius: 1.8mm; padding: 2.4mm 3.2mm; margin: 0 0 3.2mm !important; }
  .transits-houses-box h3 { margin: 0 0 1.2mm !important; font: 700 8.6pt/1.2 Arial, sans-serif; color: #183e33; }
  .transits-houses-list { font-size: 8.3pt; line-height: 1.45; color: #172e2b; }
  .transits-table { width: 100%; border-collapse: collapse; margin: 0 0 3.5mm; font-size: 8.4pt; }
  .transits-table th, .transits-table td { text-align: left; padding: 1.8mm 2.2mm; border-bottom: 1px solid #d8e3dd; }
  .transits-table th { background: #f4f8f5; color: #183e33; font-weight: 700; }
  .transit-pdf-card { border-top: 1px solid #d8e3dd; padding: 2.4mm 0; margin: 0 0 1.8mm !important; break-inside: avoid; }
  .transit-pdf-card h3 { margin: 0 0 1mm !important; font: 11.5pt/1.2 Georgia, serif; color: #183e33; }
  .transit-pdf-meta { font-size: 8pt; color: #465e58; margin: 0 0 1.4mm !important; }
  .transit-pdf-body p { font-size: 9pt; line-height: 1.42; color: #172e2b; margin: 0 0 1.4mm !important; }
  .transit-pdf-body p:last-child { margin-bottom: 0 !important; }
</style>"""


def _questions_page_html(revision, *, brand=None):
    items = normalize_questions(revision)
    if len(items) == 1:
        item = items[0]
        return (
            '<article class="report-page">'
            f'<h1>Sua pergunta</h1><p>{_text(item.get("question"))}</p>'
            f'<h2>Leitura</h2><p>{_text(item.get("answer"))}</p>'
            + report_colophon_html(brand=brand)
            + '</article>'
        )
    sections = []
    for index, item in enumerate(items, start=1):
        sections.append(
            '<section class="qa-section">'
            f'<h2>Pergunta {index}</h2>'
            f'<p>{_text(item.get("question"))}</p>'
            '<h3>Leitura</h3>'
            f'<p>{_text(item.get("answer"))}</p>'
            '</section>'
        )
    return (
        '<article class="report-page">'
        '<h1>Suas perguntas</h1>'
        + ''.join(sections)
        + report_colophon_html(brand=brand)
        + '</article>'
    )


def render_revision(chart, appointment, revision, *, brand=None):
    if not chart.get('birth'):
        raise ValueError('O mapa precisa conter os dados de fuso e nascimento')
    page = first_page(
        chart,
        appointment['name'],
        appointment['birth_label'],
        appointment['location_label'],
        brand=brand,
    )
    comments = comments_page(chart, revision.get('comments', []))
    elements = elements_page(chart, revision.get('elements'))
    tikun = tikun_page(chart, revision.get('tikun'))
    transits = transits_page(revision.get('transits'))
    chapters = (
        comments
        + elements
        + tikun
        + transits
        + _questions_page_html(revision, brand=brand)
    )
    html = page.replace('<header>', REPORT_STYLES + '<header>', 1).replace('</html>', chapters + '</html>')
    document = HTML(string=html, url_fetcher=_safe_fetch).render()
    return html, document


def export_revision(chart, appointment, revision, *, brand=None):
    if chart.get('birth', {}).get('historical_review_required'):
        raise ValueError('Confirme o horário histórico antes de exportar')
    _, document = render_revision(chart, appointment, revision, brand=brand)
    count = len(document.pages)
    has_transits = bool((revision.get('transits') or {}).get('items'))
    max_pages = MAX_REPORT_PAGES + 1 if has_transits else MAX_REPORT_PAGES
    if not MIN_REPORT_PAGES <= count <= max_pages:
        raise PageLimitError(
            f'O relatório tem {count} páginas; ajuste o conteúdo para {MIN_REPORT_PAGES} a {max_pages} páginas'
        )
    return document.write_pdf()
