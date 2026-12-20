"""Identidade visual, paletas curadas e assinatura (padrão ou white-label) do portal e dos PDFs."""

import base64
from dataclasses import dataclass
from html import escape
from io import BytesIO
from pathlib import Path
import re
import secrets
import shutil
from urllib.parse import urlparse


BRAND_NAME = 'AstroCabala'
ASTROLOGER_NAME = 'Gustavo Schmid de Jesus'
ASTROLOGER_ROLE = 'Astrólogo Cabalístico'
ASTROLOGER_EMAIL = 'gustavoastrocabala@gmail.com'
DEFAULT_COLOPHON_NOTE = (
    'Relatório elaborado individualmente como instrumento de estudo e autoconhecimento.'
)

DEFAULT_THEME_ID = 'cabala'
MAX_LOGO_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_LOGO_DIMENSION = 512
ALLOWED_PIL_FORMATS = {'PNG', 'JPEG', 'WEBP'}
ALLOWED_LOGO_FILES = {'logo.png', 'icon-192.png', 'icon-512.png'}
LOGO_TOKEN_RE = re.compile(r'^[A-Za-z0-9_-]{12,64}$')
INSTAGRAM_HANDLE_RE = re.compile(r'^[A-Za-z0-9._]{1,30}$')
EMAIL_BASIC_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


class BrandingValidationError(ValueError):
    """Erro de validação dos dados ou logo enviados na configuração de marca."""


@dataclass(frozen=True)
class BrandTheme:
    id: str
    label: str
    description: str
    deep: str
    accent: str
    accent_hover: str
    seal_gold: str
    seal_gold_light: str
    gold: str
    bg: str
    surface_wash: str
    accent_wash: str
    line: str
    line_subtle: str
    colophon_bg: str
    colophon_border: str


BRAND_THEMES = (
    BrandTheme(
        id='cabala',
        label='Verde Cabala & Ouro',
        description='Identidade clássica do portal: verde profundo com selo dourado.',
        deep='#183e33',
        accent='#245c4a',
        accent_hover='#1d4c3d',
        seal_gold='#c69a45',
        seal_gold_light='#e0ba68',
        gold='#b77b18',
        bg='#edf3ef',
        surface_wash='#e4ece7',
        accent_wash='#e6f0ec',
        line='#c7d5cf',
        line_subtle='#dde7e2',
        colophon_bg='#f4f7f5',
        colophon_border='#cbd7d0',
    ),
    BrandTheme(
        id='noite',
        label='Azul Meia-Noite & Dourado',
        description='Celeste noturno sóbrio com contraste clássico em ouro.',
        deep='#16243d',
        accent='#253d66',
        accent_hover='#1d3154',
        seal_gold='#c99d49',
        seal_gold_light='#e4c176',
        gold='#a9771d',
        bg='#eef1f6',
        surface_wash='#e4e9f2',
        accent_wash='#e7edf7',
        line='#c7d0df',
        line_subtle='#dce3ee',
        colophon_bg='#f4f6fa',
        colophon_border='#ccd4e2',
    ),
    BrandTheme(
        id='vinho',
        label='Vinho Bordô & Bronze',
        description='Tom acolhedor e autoral com acabamento em bronze quente.',
        deep='#421928',
        accent='#68293f',
        accent_hover='#532032',
        seal_gold='#c49154',
        seal_gold_light='#dfb47d',
        gold='#9e6b2d',
        bg='#f5eff1',
        surface_wash='#ede4e7',
        accent_wash='#f3e8ec',
        line='#d9c8ce',
        line_subtle='#e9dde1',
        colophon_bg='#f9f5f6',
        colophon_border='#dccdd2',
    ),
    BrandTheme(
        id='indigo',
        label='Índigo Astral & Prata',
        description='Atmosfera contemplativa com acento prateado suave.',
        deep='#241d42',
        accent='#3d316b',
        accent_hover='#302657',
        seal_gold='#a8b2c4',
        seal_gold_light='#cbd3e0',
        gold='#6c778f',
        bg='#f0eff6',
        surface_wash='#e7e5f1',
        accent_wash='#eae8f5',
        line='#ccc9de',
        line_subtle='#e0deec',
        colophon_bg='#f5f4fa',
        colophon_border='#d2cfe3',
    ),
    BrandTheme(
        id='terracota',
        label='Terracota & Areia',
        description='Paleta terrosa e orgânica inspirada em papel editorial.',
        deep='#4a261b',
        accent='#7a3e2b',
        accent_hover='#633122',
        seal_gold='#cca05e',
        seal_gold_light='#e3be84',
        gold='#9e6f29',
        bg='#f6f1ec',
        surface_wash='#eee6de',
        accent_wash='#f4eae2',
        line='#dbcac0',
        line_subtle='#eadfd7',
        colophon_bg='#faf6f2',
        colophon_border='#dfd0c6',
    ),
    BrandTheme(
        id='grafite',
        label='Grafite Editorial & Ouro',
        description='Minimalismo neutro de alto contraste com detalhe dourado.',
        deep='#1f2428',
        accent='#363e45',
        accent_hover='#2a3137',
        seal_gold='#c49a45',
        seal_gold_light='#dfc078',
        gold='#9f7822',
        bg='#f1f2f4',
        surface_wash='#e6e8ec',
        accent_wash='#eaedf0',
        line='#cbd0d6',
        line_subtle='#dfe3e7',
        colophon_bg='#f6f7f8',
        colophon_border='#d1d5db',
    ),
)

BRAND_THEMES_BY_ID = {theme.id: theme for theme in BRAND_THEMES}


def get_brand_theme(theme_id):
    return BRAND_THEMES_BY_ID.get((theme_id or '').strip(), BRAND_THEMES_BY_ID[DEFAULT_THEME_ID])


@dataclass(frozen=True)
class BrandProfile:
    is_custom: bool
    brand_name: str
    astrologer_name: str
    astrologer_role: str
    contact_email: str
    whatsapp_digits: str
    whatsapp_display: str
    whatsapp_url: str
    instagram_handle: str
    instagram_url: str
    website_display: str
    website_url: str
    theme: BrandTheme
    logo_token: str = ''
    logo_data_uri: str = ''

    @property
    def has_custom_logo(self):
        return bool(self.logo_token)

    @property
    def logo_url(self):
        if self.logo_token:
            return f'/marca/{self.logo_token}/logo.png'
        return '/static/logo-astrocabala.svg'

    @property
    def logo_light_url(self):
        if self.logo_token:
            return f'/marca/{self.logo_token}/logo.png'
        return '/static/logo-astrocabala-light.svg'

    @property
    def favicon_url(self):
        if self.logo_token:
            return f'/marca/{self.logo_token}/icon-192.png'
        return '/static/favicon.svg'

    @property
    def favicon_mime(self):
        return 'image/png' if self.logo_token else 'image/svg+xml'

    @property
    def apple_touch_icon_url(self):
        if self.logo_token:
            return f'/marca/{self.logo_token}/icon-192.png'
        return '/static/icons/apple-touch-icon.png'

    @property
    def icon_192_url(self):
        if self.logo_token:
            return f'/marca/{self.logo_token}/icon-192.png'
        return '/static/icons/icon-192.png'

    @property
    def icon_512_url(self):
        if self.logo_token:
            return f'/marca/{self.logo_token}/icon-512.png'
        return '/static/icons/icon-512.png'

    @property
    def has_extra_contacts(self):
        return bool(self.whatsapp_url or self.instagram_url or self.website_url)


DEFAULT_BRAND = BrandProfile(
    is_custom=False,
    brand_name=BRAND_NAME,
    astrologer_name=ASTROLOGER_NAME,
    astrologer_role=ASTROLOGER_ROLE,
    contact_email=ASTROLOGER_EMAIL,
    whatsapp_digits='',
    whatsapp_display='',
    whatsapp_url='',
    instagram_handle='',
    instagram_url='',
    website_display='',
    website_url='',
    theme=BRAND_THEMES_BY_ID[DEFAULT_THEME_ID],
    logo_token='',
    logo_data_uri='',
)


def format_whatsapp_display(digits):
    if not digits:
        return ''
    if digits.startswith('55') and len(digits) == 13:
        return f'+55 ({digits[2:4]}) {digits[4:9]}-{digits[9:]}'
    if digits.startswith('55') and len(digits) == 12:
        return f'+55 ({digits[2:4]}) {digits[4:8]}-{digits[8:]}'
    return f'+{digits}'


def normalize_whatsapp(raw):
    value = (raw or '').strip()
    if not value:
        return ''
    digits = re.sub(r'\D+', '', value)
    if digits.startswith('00'):
        digits = digits[2:]
    if len(digits) in (10, 11) and not digits.startswith('55'):
        digits = '55' + digits
    if not 10 <= len(digits) <= 15:
        raise BrandingValidationError(
            'Informe um número de WhatsApp válido com DDD (10 a 15 dígitos).'
        )
    return digits


def normalize_instagram(raw):
    value = (raw or '').strip()
    if not value:
        return ''
    if 'instagram.com/' in value.lower():
        parsed = urlparse(value if '://' in value else 'https://' + value)
        parts = [part for part in parsed.path.split('/') if part]
        value = parts[0] if parts else ''
    value = value.lstrip('@').strip().rstrip('/')
    if not INSTAGRAM_HANDLE_RE.match(value):
        raise BrandingValidationError(
            'Informe um usuário do Instagram válido (letras, números, ponto ou sublinhado).'
        )
    return value


def normalize_website(raw):
    value = (raw or '').strip()
    if not value:
        return ''
    if '://' not in value:
        value = 'https://' + value
    parsed = urlparse(value)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc or '.' not in parsed.netloc:
        raise BrandingValidationError(
            'Informe um endereço de site válido (ex.: https://seusite.com.br).'
        )
    if len(value) > 200:
        raise BrandingValidationError('O endereço do site é muito longo (máximo 200 caracteres).')
    return value


def website_display_label(url):
    if not url:
        return ''
    parsed = urlparse(url)
    host = parsed.netloc
    if host.startswith('www.'):
        host = host[4:]
    path = parsed.path.rstrip('/')
    return f'{host}{path}' if path else host


def validate_branding_form(form):
    """Valida e normaliza os campos textuais da tela Minha Marca."""
    brand_name = (form.get('brand_name') or '').strip()
    astrologer_name = (form.get('astrologer_name') or '').strip()
    astrologer_role = (form.get('astrologer_role') or '').strip()
    contact_email = (form.get('contact_email') or '').strip().lower()
    theme_id = (form.get('theme_id') or DEFAULT_THEME_ID).strip()

    if len(brand_name) > 60:
        raise BrandingValidationError('O nome da marca deve ter no máximo 60 caracteres.')
    if len(astrologer_name) > 100:
        raise BrandingValidationError('O nome do astrólogo deve ter no máximo 100 caracteres.')
    if len(astrologer_role) > 80:
        raise BrandingValidationError('O título/especialidade deve ter no máximo 80 caracteres.')
    if contact_email:
        if len(contact_email) > 254 or not EMAIL_BASIC_RE.match(contact_email):
            raise BrandingValidationError('Informe um e-mail de contato válido.')
    if theme_id not in BRAND_THEMES_BY_ID:
        raise BrandingValidationError('Paleta de cores inválida.')

    whatsapp = normalize_whatsapp(form.get('whatsapp'))
    instagram = normalize_instagram(form.get('instagram'))
    website = normalize_website(form.get('website'))

    return {
        'brand_name': brand_name,
        'astrologer_name': astrologer_name,
        'astrologer_role': astrologer_role,
        'contact_email': contact_email,
        'whatsapp': whatsapp,
        'instagram': instagram,
        'website': website,
        'theme_id': theme_id,
    }


def branding_root(data_dir):
    return Path(data_dir) / 'branding'


def logo_file_path(data_dir, token, filename='logo.png'):
    if not data_dir or not token or not LOGO_TOKEN_RE.match(token):
        return None
    if filename not in ALLOWED_LOGO_FILES:
        return None
    return branding_root(data_dir) / token / filename


def _hex_to_rgb(color):
    value = color.lstrip('#')
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _build_pwa_icon(logo_image, size, bg_hex):
    from PIL import Image

    canvas = Image.new('RGBA', (size, size), _hex_to_rgb(bg_hex) + (255,))
    inner_max = int(round(size * 0.72))
    fitted = logo_image.copy()
    fitted.thumbnail((inner_max, inner_max), Image.Resampling.LANCZOS)
    offset_x = (size - fitted.width) // 2
    offset_y = (size - fitted.height) // 2
    canvas.alpha_composite(fitted, (offset_x, offset_y))
    return canvas


def process_and_save_logo(raw_bytes, data_dir, theme_id=DEFAULT_THEME_ID):
    """Valida e re-codifica PNG/JPG/WebP em logo.png + ícones PWA 192/512."""
    from PIL import Image, UnidentifiedImageError

    if not raw_bytes:
        raise BrandingValidationError('Arquivo de logo vazio.')
    if len(raw_bytes) > MAX_LOGO_BYTES:
        raise BrandingValidationError('O logo deve ter no máximo 2 MB.')

    try:
        with Image.open(BytesIO(raw_bytes)) as probe:
            img_format = (probe.format or '').upper()
            if img_format not in ALLOWED_PIL_FORMATS:
                raise BrandingValidationError(
                    'Formato de imagem não suportado. Envie PNG, JPG ou WebP.'
                )
            probe.verify()
        with Image.open(BytesIO(raw_bytes)) as opened:
            image = opened.convert('RGBA')
    except BrandingValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise BrandingValidationError(
            'Não foi possível ler a imagem. Envie um arquivo PNG, JPG ou WebP válido.'
        ) from exc

    image.thumbnail((MAX_LOGO_DIMENSION, MAX_LOGO_DIMENSION), Image.Resampling.LANCZOS)
    theme = get_brand_theme(theme_id)
    token = secrets.token_urlsafe(18)
    target_dir = branding_root(data_dir) / token
    target_dir.mkdir(parents=True, exist_ok=True)

    image.save(target_dir / 'logo.png', format='PNG', optimize=True)
    _build_pwa_icon(image, 192, theme.deep).save(
        target_dir / 'icon-192.png',
        format='PNG',
        optimize=True,
    )
    _build_pwa_icon(image, 512, theme.deep).save(
        target_dir / 'icon-512.png',
        format='PNG',
        optimize=True,
    )
    return token, 'logo.png'


def regenerate_pwa_icons(data_dir, old_token, theme_id):
    """Gera novo token com ícones PWA na nova cor da paleta preservando o logo atual."""
    from PIL import Image

    existing_path = logo_file_path(data_dir, old_token, 'logo.png')
    if existing_path is None or not existing_path.is_file():
        return '', ''
    with Image.open(existing_path) as opened:
        image = opened.convert('RGBA')

    theme = get_brand_theme(theme_id)
    new_token = secrets.token_urlsafe(18)
    target_dir = branding_root(data_dir) / new_token
    target_dir.mkdir(parents=True, exist_ok=True)

    image.save(target_dir / 'logo.png', format='PNG', optimize=True)
    _build_pwa_icon(image, 192, theme.deep).save(
        target_dir / 'icon-192.png',
        format='PNG',
        optimize=True,
    )
    _build_pwa_icon(image, 512, theme.deep).save(
        target_dir / 'icon-512.png',
        format='PNG',
        optimize=True,
    )
    return new_token, 'logo.png'


def remove_logo_files(data_dir, token):
    if not data_dir or not token or not LOGO_TOKEN_RE.match(token):
        return
    target_dir = branding_root(data_dir) / token
    if target_dir.is_dir():
        shutil.rmtree(target_dir, ignore_errors=True)


def _logo_data_uri_from_disk(data_dir, token):
    path = logo_file_path(data_dir, token, 'logo.png')
    if path is None or not path.is_file():
        return ''
    encoded = base64.b64encode(path.read_bytes()).decode('ascii')
    return f'data:image/png;base64,{encoded}'


def resolve_branding(user=None, branding_row=None, data_dir=None, include_logo_data_uri=False):
    """Resolve o BrandProfile efetivo com fallback seguro para o padrão AstroCabala."""
    if not user or not user.get('white_label_enabled') or not branding_row:
        return DEFAULT_BRAND

    theme = get_brand_theme(branding_row.get('theme_id'))
    brand_name = (branding_row.get('brand_name') or '').strip() or BRAND_NAME
    astrologer_name = (
        (branding_row.get('astrologer_name') or '').strip()
        or (user.get('name') or '').strip()
        or ASTROLOGER_NAME
    )
    astrologer_role = (branding_row.get('astrologer_role') or '').strip() or ASTROLOGER_ROLE
    contact_email = (
        (branding_row.get('contact_email') or '').strip()
        or (user.get('email') or '').strip()
        or ASTROLOGER_EMAIL
    )
    whatsapp_digits = (branding_row.get('whatsapp') or '').strip()
    whatsapp_url = f'https://wa.me/{whatsapp_digits}' if whatsapp_digits else ''
    instagram_handle = (branding_row.get('instagram') or '').strip()
    instagram_url = f'https://instagram.com/{instagram_handle}' if instagram_handle else ''
    website_url = (branding_row.get('website') or '').strip()

    logo_token = (branding_row.get('logo_token') or '').strip()
    if logo_token and data_dir:
        existing_logo = logo_file_path(data_dir, logo_token, 'logo.png')
        if existing_logo is None or not existing_logo.is_file():
            logo_token = ''

    logo_data_uri = (
        _logo_data_uri_from_disk(data_dir, logo_token)
        if include_logo_data_uri and logo_token and data_dir
        else ''
    )

    return BrandProfile(
        is_custom=True,
        brand_name=brand_name,
        astrologer_name=astrologer_name,
        astrologer_role=astrologer_role,
        contact_email=contact_email,
        whatsapp_digits=whatsapp_digits,
        whatsapp_display=format_whatsapp_display(whatsapp_digits),
        whatsapp_url=whatsapp_url,
        instagram_handle=instagram_handle,
        instagram_url=instagram_url,
        website_display=website_display_label(website_url),
        website_url=website_url,
        theme=theme,
        logo_token=logo_token,
        logo_data_uri=logo_data_uri,
    )


def _css_string(value):
    text = str(value or '').replace('\\', '\\\\').replace('"', '\\"')
    return text.replace('\r', ' ').replace('\n', ' ')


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


def _pdf_logo_html(brand, *, on_dark, size_mm):
    if brand.logo_data_uri:
        return (
            f'<img class="brand-logo-img" src="{brand.logo_data_uri}" '
            f'alt="{escape(brand.brand_name)}" '
            f'style="height:{size_mm};max-width:26mm;width:auto;object-fit:contain;">'
        )
    if on_dark:
        return astrocabala_logo_svg(
            primary='#f4f7f5',
            accent=brand.theme.seal_gold_light,
            size_mm=size_mm,
        )
    return astrocabala_logo_svg(
        primary=brand.theme.deep,
        accent=brand.theme.seal_gold,
        size_mm=size_mm,
    )


def report_banner_html(compact=False, brand=None):
    """Faixa institucional de abertura com logo, nome da marca, astrólogo e e-mail."""
    active_brand = brand or DEFAULT_BRAND
    logo_size = '8.2mm' if compact else '9.5mm'
    logo = _pdf_logo_html(active_brand, on_dark=True, size_mm=logo_size)
    banner_class = 'brand-banner brand-banner-compact' if compact else 'brand-banner'
    return (
        f'<div class="{banner_class}">'
        '<div class="brand-banner-left">'
        f'{logo}'
        f'<span class="brand-banner-name">{escape(active_brand.brand_name)}</span>'
        '</div>'
        '<div class="brand-banner-right">'
        f'<span class="brand-banner-astrologer">{escape(active_brand.astrologer_name)}</span>'
        f'<span class="brand-banner-email">{escape(active_brand.contact_email)}</span>'
        '</div>'
        '</div>'
    )


def report_colophon_html(note=DEFAULT_COLOPHON_NOTE, compact=False, brand=None):
    """Bloco de colofão autoral exibido no encerramento do relatório."""
    active_brand = brand or DEFAULT_BRAND
    logo_size = '10.5mm' if compact else '14mm'
    logo = _pdf_logo_html(active_brand, on_dark=False, size_mm=logo_size)
    colophon_class = 'brand-colophon brand-colophon-compact' if compact else 'brand-colophon'

    contact_items = []
    if active_brand.whatsapp_url:
        contact_items.append(
            f'<a href="{escape(active_brand.whatsapp_url)}">'
            f'WhatsApp: {escape(active_brand.whatsapp_display)}'
            '</a>'
        )
    if active_brand.instagram_url:
        contact_items.append(
            f'<a href="{escape(active_brand.instagram_url)}">'
            f'@{escape(active_brand.instagram_handle)}'
            '</a>'
        )
    if active_brand.website_url:
        contact_items.append(
            f'<a href="{escape(active_brand.website_url)}">'
            f'{escape(active_brand.website_display)}'
            '</a>'
        )
    contacts_html = (
        f'<p class="brand-colophon-contacts">{" · ".join(contact_items)}</p>'
        if contact_items
        else ''
    )

    return (
        f'<aside class="{colophon_class}">'
        f'{logo}'
        '<div class="brand-colophon-body">'
        f'<p class="brand-colophon-brand">{escape(active_brand.brand_name)}</p>'
        f'<p class="brand-colophon-name">{escape(active_brand.astrologer_name)}</p>'
        f'<p class="brand-colophon-meta">'
        f'{escape(active_brand.astrologer_role)} · {escape(active_brand.contact_email)}'
        '</p>'
        f'{contacts_html}'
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
    brand=None,
):
    """CSS de paginação (@page), faixa de abertura e colofão autoral para PDFs WeasyPrint."""
    active_brand = brand or DEFAULT_BRAND
    theme = active_brand.theme
    page_size = 'A4 landscape' if orientation == 'landscape' else 'A4'
    top_header_gap = '3mm' if orientation == 'landscape' else '4.5mm'
    banner_pad_y = '3.4mm' if orientation == 'landscape' else '4.5mm'
    banner_margin_bottom = '2.8mm' if orientation == 'landscape' else '4mm'

    css_brand = _css_string(active_brand.brand_name)
    css_astrologer = _css_string(active_brand.astrologer_name)
    css_email = _css_string(active_brand.contact_email)

    return f"""
  @page {{
    size: {page_size};
    margin: {top_margin_mm}mm {margin_x_mm}mm {bottom_margin_mm}mm {margin_x_mm}mm;
    @top-left {{
      content: "{css_brand}";
      font: 700 7.6pt/1 Georgia, serif;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: {theme.deep};
      border-bottom: 0.5pt solid {theme.line_subtle};
      padding-bottom: 1.6mm;
      margin-bottom: {top_header_gap};
      vertical-align: bottom;
      width: 100%;
    }}
    @top-right {{
      content: "{css_astrologer}";
      font: 7.6pt/1 Arial, sans-serif;
      color: #465e58;
      border-bottom: 0.5pt solid {theme.line_subtle};
      padding-bottom: 1.6mm;
      margin-bottom: {top_header_gap};
      vertical-align: bottom;
      white-space: nowrap;
    }}
    @bottom-left {{
      content: "{css_email}";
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
  .brand-logo-img {{
    display: block;
    border-radius: 1.2mm;
    flex: 0 0 auto;
  }}
  .brand-banner {{
    margin: 0 -{margin_x_mm}mm {banner_margin_bottom} -{margin_x_mm}mm;
    padding: {banner_pad_y} {margin_x_mm}mm;
    background: {theme.deep};
    color: #f4f7f5;
    border-bottom: 1.5pt solid {theme.seal_gold};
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
    color: {theme.seal_gold_light};
  }}
  .brand-colophon {{
    margin-top: 10mm;
    padding: 4.8mm 5.4mm;
    background: {theme.colophon_bg};
    border: 1px solid {theme.colophon_border};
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
    color: {theme.deep};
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
    margin: 0 0 1mm !important;
  }}
  .brand-colophon-compact .brand-colophon-meta {{
    font-size: 7.7pt;
    margin-bottom: 0.6mm !important;
  }}
  .brand-colophon-contacts {{
    font: 8pt/1.35 Arial, sans-serif;
    color: {theme.accent};
    margin: 0 0 1.4mm !important;
  }}
  .brand-colophon-contacts a {{
    color: {theme.accent};
    text-decoration: none;
  }}
  .brand-colophon-compact .brand-colophon-contacts {{
    font-size: 7.4pt;
    margin-bottom: 0.8mm !important;
  }}
  .brand-colophon-note {{
    font: italic 8pt/1.35 Georgia, serif;
    color: #465e58;
    border-top: 0.6pt solid {theme.line_subtle};
    padding-top: 1.4mm;
    margin: 0 !important;
  }}
  .brand-colophon-compact .brand-colophon-note {{
    font-size: 7.4pt;
    padding-top: 0.8mm;
  }}
"""
