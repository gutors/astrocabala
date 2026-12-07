"""Identidade visual e assinatura padrão da AstroCabala para todos os relatórios PDF."""

from html import escape


BRAND_NAME = 'AstroCabala'
ASTROLOGER_NAME = 'Gustavo Schmid de Jesus'
ASTROLOGER_ROLE = 'Astrólogo Cabalístico'
ASTROLOGER_EMAIL = 'gustavoastrocabala@gmail.com'
DEFAULT_COLOPHON_NOTE = (
    'Relatório elaborado individualmente como instrumento de estudo e autoconhecimento.'
)


def astrocabala_logo_svg(primary='#183e33', accent='#b5842a', size_mm='10mm'):
    """Logo vetorial oficial da AstroCabala (monograma AC livre com Lua Crescente e Estrela de Davi)."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" '
        f'width="{size_mm}" height="{size_mm}" aria-hidden="true">'
        f'<path d="M 7.5 49 L 21 14 L 34.5 49" fill="none" stroke="{primary}" '
        f'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<line x1="4.5" y1="49" x2="11" y2="49" stroke="{primary}" '
        f'stroke-width="1.45" stroke-linecap="round"/>'
        f'<line x1="31" y1="49" x2="37.5" y2="49" stroke="{primary}" '
        f'stroke-width="1.45" stroke-linecap="round"/>'
        f'<line x1="12.5" y1="36.5" x2="29.5" y2="36.5" stroke="{primary}" stroke-width="1.6"/>'
        f'<circle cx="21" cy="14" r="2.4" fill="{accent}"/>'
        f'<path d="M 56.5 18 A 19 19 0 1 0 56.5 46 A 14.8 14.8 0 1 1 56.5 18 Z" '
        f'fill="{primary}" fill-opacity="0.16" stroke="{primary}" '
        f'stroke-width="2.0" stroke-linejoin="round"/>'
        f'<polygon points="50,23.5 56.8,35.8 43.2,35.8" fill="none" stroke="{accent}" '
        f'stroke-width="1.45" stroke-linejoin="round"/>'
        f'<polygon points="50,40.5 56.8,28.2 43.2,28.2" fill="none" stroke="{accent}" '
        f'stroke-width="1.45" stroke-linejoin="round"/>'
        f'<circle cx="50" cy="32" r="1.6" fill="{accent}"/>'
        f'</svg>'
    )


def report_banner_html(compact=False):
    """Faixa institucional verde-profundo com logo, nome da marca, astrólogo e e-mail."""
    logo_size = '8.2mm' if compact else '9.5mm'
    logo = astrocabala_logo_svg(primary='#f4f7f5', accent='#e0ba68', size_mm=logo_size)
    banner_class = 'brand-banner brand-banner-compact' if compact else 'brand-banner'
    return (
        f'<div class="{banner_class}">'
        '<div class="brand-banner-left">'
        f'{logo}'
        f'<span class="brand-banner-name">{escape(BRAND_NAME)}</span>'
        '</div>'
        '<div class="brand-banner-right">'
        f'<span class="brand-banner-astrologer">{escape(ASTROLOGER_NAME)}</span>'
        f'<span class="brand-banner-email">{escape(ASTROLOGER_EMAIL)}</span>'
        '</div>'
        '</div>'
    )


def report_colophon_html(note=DEFAULT_COLOPHON_NOTE, compact=False):
    """Bloco de colofão autoral exibido no encerramento do relatório."""
    logo_size = '10.5mm' if compact else '14mm'
    logo = astrocabala_logo_svg(primary='#183e33', accent='#b5842a', size_mm=logo_size)
    colophon_class = 'brand-colophon brand-colophon-compact' if compact else 'brand-colophon'
    return (
        f'<aside class="{colophon_class}">'
        f'{logo}'
        '<div class="brand-colophon-body">'
        f'<p class="brand-colophon-brand">{escape(BRAND_NAME)}</p>'
        f'<p class="brand-colophon-name">{escape(ASTROLOGER_NAME)}</p>'
        f'<p class="brand-colophon-meta">'
        f'{escape(ASTROLOGER_ROLE)} · {escape(ASTROLOGER_EMAIL)}'
        '</p>'
        f'<p class="brand-colophon-note">{escape(note)}</p>'
        '</div>'
        '</aside>'
    )


def report_branding_css(
    *,
    orientation='portrait',
    margin_x_mm=15,
    top_margin_mm=19,
    bottom_margin_mm=16,
    first_bottom_margin_mm=15,
):
    """CSS de paginação (@page), faixa de abertura e colofão autoral para PDFs WeasyPrint."""
    page_size = 'A4 landscape' if orientation == 'landscape' else 'A4'
    top_header_gap = '3mm' if orientation == 'landscape' else '4.5mm'
    banner_pad_y = '3.4mm' if orientation == 'landscape' else '4.5mm'
    banner_margin_bottom = '2.8mm' if orientation == 'landscape' else '4mm'

    return f"""
  @page {{
    size: {page_size};
    margin: {top_margin_mm}mm {margin_x_mm}mm {bottom_margin_mm}mm {margin_x_mm}mm;
    @top-left {{
      content: "{BRAND_NAME}";
      font: 700 7.6pt/1 Georgia, serif;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: #183e33;
      border-bottom: 0.5pt solid #d4dfd8;
      padding-bottom: 1.6mm;
      margin-bottom: {top_header_gap};
      vertical-align: bottom;
      width: 100%;
    }}
    @top-right {{
      content: "{ASTROLOGER_NAME}";
      font: 7.6pt/1 Arial, sans-serif;
      color: #465e58;
      border-bottom: 0.5pt solid #d4dfd8;
      padding-bottom: 1.6mm;
      margin-bottom: {top_header_gap};
      vertical-align: bottom;
      white-space: nowrap;
    }}
    @bottom-left {{
      content: "{ASTROLOGER_EMAIL}";
      font: 7.6pt/1 Arial, sans-serif;
      color: #465e58;
      vertical-align: top;
    }}
    @bottom-right {{
      content: counter(page) " / " counter(pages);
      font: 7.6pt/1 Arial, sans-serif;
      color: #465e58;
      vertical-align: top;
    }}
  }}
  @page :first {{
    margin: 0mm {margin_x_mm}mm {first_bottom_margin_mm}mm {margin_x_mm}mm;
    @top-left {{
      content: none;
      border: 0;
    }}
    @top-right {{
      content: none;
      border: 0;
    }}
  }}
  .brand-banner {{
    margin: 0 -{margin_x_mm}mm {banner_margin_bottom} -{margin_x_mm}mm;
    padding: {banner_pad_y} {margin_x_mm}mm;
    background: #183e33;
    color: #f4f7f5;
    border-bottom: 1.5pt solid #c69a45;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6mm;
  }}
  .brand-banner-left {{
    display: flex;
    align-items: center;
    gap: 3mm;
  }}
  .brand-banner-name {{
    font: 700 12.5pt/1 Georgia, serif;
    letter-spacing: 0.13em;
    text-transform: uppercase;
    color: #ffffff;
  }}
  .brand-banner-compact .brand-banner-name {{
    font-size: 11.2pt;
  }}
  .brand-banner-right {{
    text-align: right;
    line-height: 1.3;
  }}
  .brand-banner-astrologer {{
    display: block;
    font: 600 8.8pt/1.2 Arial, sans-serif;
    color: #ffffff;
  }}
  .brand-banner-email {{
    display: block;
    font: 400 7.8pt/1.2 Arial, sans-serif;
    color: #e8cf90;
  }}
  .brand-colophon {{
    margin-top: 10mm;
    padding: 4.8mm 5.4mm;
    background: #f4f7f5;
    border: 1px solid #cbd7d0;
    border-radius: 2mm;
    display: flex;
    align-items: center;
    gap: 4.5mm;
    break-inside: avoid;
  }}
  .brand-colophon-compact {{
    margin-top: 3.2mm;
    padding: 2.6mm 3.8mm;
    gap: 3.2mm;
  }}
  .brand-colophon-body {{
    flex: 1 1 auto;
  }}
  .brand-colophon-brand {{
    font: 700 10.2pt/1.15 Georgia, serif;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: #183e33;
    margin: 0 0 0.8mm !important;
  }}
  .brand-colophon-compact .brand-colophon-brand {{
    font-size: 8.8pt;
    margin-bottom: 0.4mm !important;
  }}
  .brand-colophon-name {{
    font: 700 9.8pt/1.25 Georgia, serif;
    color: #172e2b;
    margin: 0 0 0.5mm !important;
  }}
  .brand-colophon-compact .brand-colophon-name {{
    font-size: 8.8pt;
    margin-bottom: 0.3mm !important;
  }}
  .brand-colophon-meta {{
    font: 8.3pt/1.35 Arial, sans-serif;
    color: #465e58;
    margin: 0 0 1.4mm !important;
  }}
  .brand-colophon-compact .brand-colophon-meta {{
    font-size: 7.7pt;
    margin-bottom: 0.8mm !important;
  }}
  .brand-colophon-note {{
    font: italic 8pt/1.35 Georgia, serif;
    color: #465e58;
    border-top: 0.6pt solid #d4dfd8;
    padding-top: 1.4mm;
    margin: 0 !important;
  }}
  .brand-colophon-compact .brand-colophon-note {{
    font-size: 7.4pt;
    padding-top: 0.8mm;
  }}
"""
