"""Interface local do piloto; não iniciar com endereço público."""

import copy
from datetime import datetime, timedelta
import ipaddress
import math
import os
from pathlib import Path
import re
import secrets
import json
import unicodedata

from flask import Flask, Response, abort, g, jsonify, redirect, render_template, request, send_file, session, url_for
from io import BytesIO
from werkzeug.middleware.proxy_fix import ProxyFix

from portal.auth import (
    SESSION_LOCAL_LOGGED_OUT_KEY,
    SESSION_USER_KEY,
    AuthConfig,
    create_auth_blueprint,
)
from portal.crm_sync import sync_admin_order_to_crm
from portal.delivery_hub import (
    DELIVERY_CHANNEL_LABELS,
    DELIVERY_STATUS_LABELS,
    build_hub_public_items,
    build_whatsapp_message,
    build_whatsapp_url,
    extract_first_name,
    is_share_allowed_by_hub,
    selected_item_labels,
    validate_delivery_request,
)
from portal.email_service import (
    EMAIL_RE,
    ORDER_STATUS_LABELS,
    SERVICE_TYPE_LABELS,
    create_email_provider,
    format_brl_cents,
)

from portal.astrocartography import (
    ALL_BODIES,
    ANGLE_LABELS,
    BODY_LABELS,
    BODY_SYMBOLS,
    DEFAULT_BODIES,
    DEFAULT_RADIUS_KM,
    DEFAULT_REGION,
    MAX_INFLUENCE_DISTANCE_KM,
    MAX_RELOCATED_CITIES,
    METHOD_DESCRIPTIONS,
    REGIONS,
    calculate_astrocartography,
    calculate_relocated_chart,
    find_nearby_cities,
    find_radar_cities,
    inspect_city_lines,
    inspect_latitude_crossings,
    inspect_point_lines,
    inspect_point_zeniths,
    normalize_longitude,
    resolve_relocated_locations,
    validate_radius_km,
    validate_region,
    validate_regions,
)
from portal.astrocartography_interpretations import (
    describe_crossing,
    describe_crossing_client,
    describe_line,
    describe_zenith,
    intensity_label,
)
from portal.astrocartography_methodology import (
    ANGLE_CLIENT_LABELS,
    ANGLE_CLIENT_SHORT,
    ANGULAR_LINES_GUIDE,
    ASTROLOGER_GUIDE,
    CLIENT_ASTRO_GLOSSARY,
    ENERGY_PROFILES,
    GOALS,
    GOALS_BY_ID,
    HORIZONS,
    RELOCATION_MECHANISM_GUIDE,
    build_natal_context,
    human_line_label,
    normalize_curated_cities,
    profile_for_line,
    serialize_goals_for_client,
)
from ephemvis.wheel import PLANET_GLYPHS, font_face_css
from portal.astrocartography_pdf import (
    build_city_regional_crops,
    export_astrocartography_pdf,
    render_astrocartography_pdf,
)
from portal.astrocartography_svg import ANGLE_STYLES, BODY_COLORS, load_map_data
from portal.branding import (
    BRAND_THEMES,
    BrandingValidationError,
    DEFAULT_BRAND,
    logo_file_path,
    process_and_save_logo,
    regenerate_pwa_icons,
    remove_logo_files,
    resolve_branding,
    validate_branding_form,
)
from portal.glyphs import planet_icon
from portal.civil_time import pinned_zone, utc_candidates
from portal.domain import (
    MAX_AUTHORIAL_QUESTIONS,
    default_aspect_comment,
    default_elements_notes,
    default_point_comment,
    element_analysis,
    normalize_questions,
    sign_for_longitude,
    tikun_for_sign,
)
from portal.locations import get_location, list_cities_in_bbox, search, search_countries
from portal.pdf import (
    MAX_REPORT_PAGES,
    MIN_REPORT_PAGES,
    PageLimitError,
    export_revision,
    render_revision,
)
from portal.relocated_transits import (
    evaluate_city_relocated_transits,
    evaluate_relocated_transits,
    format_month_year,
    has_client_visible_transits,
    normalize_relocated_transits,
    parse_transit_date,
    preserve_relocated_transits,
    today_iso,
    validate_relocated_transits_payload,
)
from portal.report import LEVEL_LABELS, POINT_LABELS
from portal.service import calculate_exact, calculate_range
from portal.storage import (
    MAX_CLIENT_SAVED_PLACES,
    USER_ROLES,
    RevisionConflict,
    SavedPlaceDuplicateError,
    SavedPlaceLimitError,
    Storage,
)
from portal.natal import EphemerisError
from portal.audio import (
    AudioValidationError,
    TRANSCRIBE_RATE_LIMIT,
    TRANSCRIBE_RATE_WINDOW_SECONDS,
    TranscriptionConfigError,
    TranscriptionUpstreamError,
    format_duration_label,
    get_gemini_api_key,
    remove_audio_file,
    resolve_audio_path,
    save_audio_file,
    transcode_to_mp3,
    transcribe_audio,
    validate_audio_scope_and_key,
    validate_audio_upload,
)
from portal.transits import (
    build_ephemeris_track,
    build_six_month_timeline,
    calculate_transits,
    merge_curated_transits,
)
from portal.wheel import wheel_svg


def _pdf_filename(name, suffix, fallback_id):
    normalized = unicodedata.normalize('NFKD', str(name or ''))
    ascii_only = ''.join(ch for ch in normalized if not unicodedata.combining(ch))
    tokens = re.findall(r'[a-z0-9]+', ascii_only.lower())
    filtered = [token for token in tokens if token not in ('de', 'da', 'do', 'das', 'dos')]
    parts = filtered if filtered else tokens
    if not parts:
        return f'{suffix}-{fallback_id}.pdf'
    return f'{"-".join(parts)}-{suffix}.pdf'


def available_blocks(chart):
    names = {key: label for key, _, label in POINT_LABELS}
    result = [(key, label) for key, _, label in POINT_LABELS if chart['points'].get(key)]
    aspects = {'conjunction': 'conjunção', 'sextile': 'sextil', 'square': 'quadratura', 'trine': 'trígono', 'opposition': 'oposição'}
    for index, aspect in enumerate(chart['aspects']):
        if {aspect['first'], aspect['second']} == {'north_node', 'south_node'}:
            continue
        label = f"{names[aspect['first']]} · {aspects[aspect['type']]} · {names[aspect['second']]}"
        result.append((f'aspect_{index}', label))
    return result


def _house_for_longitude(longitude, cusps):
    if not cusps or len(cusps) != 12:
        return None
    lon = longitude % 360
    for index in range(12):
        start = cusps[index] % 360
        end = cusps[(index + 1) % 12] % 360
        if start < end:
            if start <= lon < end:
                return index + 1
        elif lon >= start or lon < end:
            return index + 1
    return 1


def _build_mandala_context(chart, sign_names):
    points = chart.get('points') or {}
    cusps = chart.get('houses') or []
    uncertain = bool(chart.get('uncertainty'))

    def format_longitude(longitude):
        longitude %= 360
        minutes = min(1799, int((longitude % 30) * 60 + 0.5))
        return f"{sign_names[sign_for_longitude(longitude)]} {minutes // 60}°{minutes % 60:02d}′"

    point_meta = {}
    mandala_positions = []
    for key, glyph_key, label in POINT_LABELS:
        value = points.get(key)
        if not value:
            continue
        is_axis = glyph_key is None
        symbol = PLANET_GLYPHS[glyph_key] if glyph_key else ('AC' if key == 'ascendant' else 'MC')
        if value['longitude'] is None:
            sign_text = (
                format_longitude(value['range']['minimum'])
                + ' – '
                + format_longitude(value['range']['maximum'])
            )
            house = None
            is_retro = False
        else:
            sign_text = format_longitude(value['longitude'])
            if key == 'ascendant':
                house = 1 if cusps else None
            elif key == 'midheaven':
                house = 10 if cusps else None
            else:
                house = _house_for_longitude(value['longitude'], cusps)
            is_retro = bool(value.get('retrograde'))
        item = {
            'key': key,
            'symbol': symbol,
            'is_axis': is_axis,
            'label': label,
            'sign_text': sign_text,
            'house': house,
            'retrograde': is_retro,
        }
        mandala_positions.append(item)
        point_meta[key] = item

    aspect_meta = {
        'conjunction': ('☌', 'Conjunção', 'neutral'),
        'opposition': ('☍', 'Oposição', 'tense'),
        'square': ('□', 'Quadratura', 'tense'),
        'trine': ('△', 'Trígono', 'harmonic'),
        'sextile': ('⚹', 'Sêxtil', 'harmonic'),
    }
    mandala_aspects = []
    for aspect in chart.get('aspects') or []:
        first = point_meta.get(aspect['first'])
        second = point_meta.get(aspect['second'])
        if not first or not second:
            continue
        glyph, type_label, nature = aspect_meta.get(aspect['type'], ('•', aspect['type'], 'neutral'))
        mandala_aspects.append({
            'first_key': first['key'],
            'second_key': second['key'],
            'first_symbol': first['symbol'],
            'second_symbol': second['symbol'],
            'first_label': first['label'],
            'second_label': second['label'],
            'first_retro': first['retrograde'],
            'second_retro': second['retrograde'],
            'type': aspect['type'],
            'glyph': glyph,
            'type_label': type_label,
            'nature': nature,
            'orb': round(float(aspect['orb']), 1),
        })

    north = points.get('north_node')
    south = points.get('south_node')
    if north and south and north.get('sign') and south.get('sign'):
        tikun_label = f"{sign_names[north['sign']]} / {sign_names[south['sign']]}"
    else:
        tikun_label = 'Pendente'

    settings_label = (
        'Zodíaco tropical · Nodo Norte verdadeiro'
        if chart.get('uncertainty') == 'unknown'
        else 'Zodíaco tropical · Casas Placidus · Nodo Norte verdadeiro'
    )

    return {
        'svg': wheel_svg(chart),
        'font_css': font_face_css(),
        'positions': mandala_positions,
        'aspects': mandala_aspects,
        'tikun_label': tikun_label,
        'settings_label': settings_label,
        'uncertain': uncertain,
    }


def _build_edit_context(
    store,
    chart_id,
    *,
    error=None,
    ephemeris_path=None,
    birth_edit_feedback=None,
):
    saved = store.get_chart(chart_id)
    appointment = store.get_appointment(saved['appointment_id'])
    chart = saved['data']
    dictionary = json.loads((Path(__file__).resolve().parent.parent / 'signs_dictionary.json').read_text(encoding='utf-8'))
    sign_names = {item['id']: item['sign_name_pt'] for item in dictionary['signs']}

    def position_text(longitude):
        longitude %= 360
        minutes = int((longitude % 30) * 60)
        return f"{sign_names[sign_for_longitude(longitude)]} {minutes // 60}°{minutes % 60:02d}′"

    positions = []
    for key, glyph_key, label in POINT_LABELS:
        value = chart['points'].get(key)
        if not value:
            continue
        symbol = PLANET_GLYPHS[glyph_key] if glyph_key else ('AC' if key == 'ascendant' else 'MC')
        if value['longitude'] is None:
            sign = sign_names[value['sign']] if value['sign'] else ' / '.join(sign_names[item] for item in value['possible_signs'])
            if key in ('north_node', 'south_node') and chart.get('uncertainty'):
                sign = 'Pendente (amostras: ' + sign + ')'
            span = position_text(value['range']['minimum']) + ' a ' + position_text(value['range']['maximum'])
            positions.append((symbol, label, sign, None, False, span))
        else:
            positions.append((
                symbol,
                label,
                sign_names[value['sign']],
                int((value['longitude'] % 30) * 60),
                bool(value['retrograde']),
                None,
            ))

    house_ranges = [position_text(item['minimum']) + ' a ' + position_text(item['maximum'])
                    for item in chart.get('house_ranges') or []]
    scores = element_analysis(chart['points'])
    point_names = {key: label for key, _, label in POINT_LABELS}
    pending_labels = [point_names[key] for key in scores['pending']]
    latest = store.latest_revision(chart_id)
    data = dict(latest['data']) if latest else None
    gender = appointment.get('gender', 'female')
    default_elements = default_elements_notes(chart['points'])
    default_comments = {
        key: default_point_comment(key, chart['points'][key]['sign'], gender=gender)
        for key in ('ascendant', 'sun', 'moon')
        if chart['points'].get(key) and chart['points'][key].get('sign')
    }
    default_extra_comments = {
        key: default_point_comment(key, chart['points'][key]['sign'], gender=gender)
        for key, _, _ in POINT_LABELS
        if key not in ('ascendant', 'sun', 'moon')
        and chart['points'].get(key)
        and chart['points'][key].get('sign')
    }
    default_aspect_comments = {}
    for index, aspect in enumerate(chart.get('aspects', [])):
        if {aspect['first'], aspect['second']} == {'north_node', 'south_node'}:
            continue
        text = default_aspect_comment(
            aspect['first'],
            aspect['second'],
            aspect['type'],
            gender=gender,
        )
        if text:
            default_aspect_comments[f'aspect_{index}'] = text
    if data is None:
        data = {
            'elements': default_elements,
            'comments': [
                {'title': label, 'text': default_comments.get(key, '')}
                for key, _, label in POINT_LABELS
                if key in ('ascendant', 'sun', 'moon') and chart['points'].get(key)
            ],
            'tikun': '',
            'question': appointment['question'],
            'answer': '',
            'questions': [
                {'question': appointment['question'], 'answer': ''},
            ],
        }
    elif 'elements' not in data:
        data['elements'] = default_elements
    questions = normalize_questions(data)
    transits_editor = None
    if ephemeris_path is not None and Path(ephemeris_path).exists():
        try:
            latest_transit_draft = store.latest_transit_draft(chart_id)
            draft_payload = latest_transit_draft['data'] if latest_transit_draft else {}
            saved_rev_transits = data.get('transits') or {}
            ref_date = (
                saved_rev_transits.get('reference_date_iso')
                or draft_payload.get('reference_date')
                or None
            )
            computed = calculate_transits(
                chart,
                target_date=ref_date,
                ephemeris_path=ephemeris_path,
                include_fast=False,
            )
            merge_curated_transits(computed, draft_payload)
            if saved_rev_transits.get('items'):
                rev_ids = {item.get('id') for item in saved_rev_transits['items'] if item.get('id')}
                rev_notes = {
                    item.get('id'): item.get('note', '')
                    for item in saved_rev_transits['items']
                    if item.get('id')
                }
                for item in computed['aspects']:
                    item['include_pdf'] = item['id'] in rev_ids
                    if item['id'] in rev_notes and rev_notes[item['id']]:
                        item['astrologer_note'] = rev_notes[item['id']]
                if saved_rev_transits.get('general_message'):
                    computed['general_message'] = saved_rev_transits['general_message']
            transits_editor = computed
        except Exception:
            transits_editor = None
    return {
        'chart': chart,
        'chart_id': chart_id,
        'appointment': appointment,
        'revision': data,
        'questions': questions,
        'max_questions': MAX_AUTHORIAL_QUESTIONS,
        'default_elements': default_elements,
        'default_comments': default_comments,
        'default_extra_comments': default_extra_comments,
        'default_aspect_comments': default_aspect_comments,
        'version': latest['number'] if latest else 0,
        'points': available_blocks(chart),
        'positions': positions,
        'house_ranges': house_ranges,
        'scores': scores,
        'level_labels': LEVEL_LABELS,
        'pending_labels': pending_labels,
        'exports': store.list_exports(saved['appointment_id']),
        'service_orders': store.list_service_orders(saved['appointment_id']),
        'email_deliveries': store.list_email_deliveries(saved['appointment_id']),
        'service_type_labels': SERVICE_TYPE_LABELS,
        'order_status_labels': ORDER_STATUS_LABELS,
        'format_brl_cents': format_brl_cents,
        'astro_share': store.get_astrocartography_share_for_chart(chart_id),
        'transit_share': store.get_transit_share_for_chart(chart_id),
        'mandala': _build_mandala_context(chart, sign_names),
        'transits_editor': transits_editor,
        'error': error,
        'birth_edit_feedback': birth_edit_feedback,
    }


def _load_sign_names():
    dictionary = json.loads(
        (Path(__file__).resolve().parent.parent / 'signs_dictionary.json').read_text(
            encoding='utf-8'
        )
    )
    return {item['id']: item['sign_name_pt'] for item in dictionary['signs']}


def _build_birth_edit_payload(chart_id, appointment, chart):
    """Monta os valores atuais de nascimento para pré-preencher o drawer de edição."""
    birth = chart.get('birth') or {}
    uncertainty = chart.get('uncertainty')
    if uncertainty == 'unknown':
        time_certainty = 'unknown'
    elif uncertainty:
        time_certainty = 'approximate'
    else:
        time_certainty = 'exact'

    local_raw = birth.get('local') or ''
    local_end_raw = birth.get('local_end') or ''
    birth_date = ''
    birth_time = ''
    end_date = ''
    end_time = ''

    if local_raw:
        start_dt = datetime.fromisoformat(local_raw)
        birth_date = start_dt.date().isoformat()
        if time_certainty != 'unknown':
            birth_time = start_dt.strftime('%H:%M')

    if local_end_raw and time_certainty == 'approximate':
        end_dt = datetime.fromisoformat(local_end_raw)
        if end_dt.date().isoformat() != birth_date:
            end_date = end_dt.date().isoformat()
        end_time = end_dt.strftime('%H:%M')

    location = dict(birth.get('location') or {})
    location_label = appointment.get('location_label') or ', '.join(
        filter(
            None,
            (
                location.get('name'),
                location.get('region'),
                location.get('country'),
            ),
        )
    )
    review = birth.get('historical_review') or {}
    offset_minutes = ''
    historical_source = ''
    covers_window = False
    historical_review_kind = review.get('kind') or ''
    if historical_review_kind == 'correction':
        offset_seconds = review.get('offset_seconds')
        if isinstance(offset_seconds, int) and not isinstance(offset_seconds, bool):
            offset_minutes = str(offset_seconds // 60)
        historical_source = review.get('source') or ''
        covers_window = bool(review.get('covers_window'))

    selected_utc = chart.get('utc') or ''
    selected_end_utc = ''
    utc_window = chart.get('utc_window') or {}
    if not selected_utc and utc_window.get('start'):
        selected_utc = utc_window['start']
    if utc_window.get('end_exclusive') and time_certainty == 'approximate':
        end_excl = datetime.fromisoformat(utc_window['end_exclusive'])
        selected_end_utc = (end_excl - timedelta(microseconds=1)).isoformat()

    return {
        'chart_id': chart_id,
        'name': appointment.get('name', ''),
        'gender': appointment.get('gender', 'female'),
        'client_email': appointment.get('client_email', ''),
        'client_whatsapp': appointment.get('client_whatsapp', ''),
        'birth_label': appointment.get('birth_label', ''),
        'location_label': location_label,
        'time_certainty': time_certainty,
        'birth_date': birth_date,
        'birth_time': birth_time,
        'end_date': end_date,
        'end_time': end_time,
        'location': location,
        'historical_review': historical_review_kind,
        'offset_minutes': offset_minutes,
        'historical_source': historical_source,
        'covers_window': covers_window,
        'selected_utc': selected_utc,
        'selected_end_utc': selected_end_utc,
    }


def _format_sign_pt(sign, sign_names):
    if not sign:
        return 'Pendente'
    return sign_names.get(sign, sign)


def _summarize_chart_changes(old_chart, new_chart, sign_names):
    """Resume em uma linha curta o antes → depois dos pontos principais após recálculo."""
    priority_keys = (
        'ascendant',
        'sun',
        'moon',
        'midheaven',
        'north_node',
        'mercury',
        'venus',
        'mars',
        'jupiter',
        'saturn',
        'uranus',
        'neptune',
        'pluto',
    )
    labels = {key: label for key, _, label in POINT_LABELS}
    changes = []
    for key in priority_keys:
        old_sign = (old_chart.get('points', {}).get(key) or {}).get('sign')
        new_sign = (new_chart.get('points', {}).get(key) or {}).get('sign')
        if old_sign != new_sign:
            changes.append(
                f"{labels.get(key, key)}: "
                f"{_format_sign_pt(old_sign, sign_names)} → {_format_sign_pt(new_sign, sign_names)}"
            )

    if changes:
        shown = changes[:4]
        extra = len(changes) - len(shown)
        suffix = f" (+{extra} outros)" if extra > 0 else ""
        return "Mapa recalculado · " + " · ".join(shown) + suffix

    if old_chart.get('uncertainty') != new_chart.get('uncertainty'):
        return "Mapa recalculado · Precisão do horário atualizada."

    return "Mapa recalculado · Dados atualizados (os signos principais permaneceram os mesmos)."


def _reconcile_revision_after_edit(
    latest_revision,
    old_chart,
    new_chart,
    old_gender,
    new_gender,
    sign_names,
):
    """Atualiza textos ainda no padrão automático e preserva textos escritos à mão."""
    if latest_revision is None:
        return None, [], False

    reconciled = copy.deepcopy(latest_revision['data'])
    label_to_key = {label: key for key, _, label in POINT_LABELS}
    stale_points = []
    changed_anything = False

    comments = reconciled.get('comments')
    if isinstance(comments, list):
        for entry in comments:
            title = entry.get('title')
            key = label_to_key.get(title)
            if not key:
                continue
            old_sign = (old_chart.get('points', {}).get(key) or {}).get('sign')
            new_sign = (new_chart.get('points', {}).get(key) or {}).get('sign')
            old_default = (
                default_point_comment(key, old_sign, gender=old_gender)
                if old_sign
                else ''
            )
            new_default = (
                default_point_comment(key, new_sign, gender=new_gender)
                if new_sign
                else ''
            )
            current_text = (entry.get('text') or '').strip()
            if not current_text or current_text == old_default.strip():
                if entry.get('text', '') != new_default:
                    entry['text'] = new_default
                    changed_anything = True
            elif old_sign != new_sign:
                stale_points.append({
                    'key': key,
                    'label': title,
                    'old_sign': _format_sign_pt(old_sign, sign_names),
                    'new_sign': _format_sign_pt(new_sign, sign_names),
                })

    old_default_elements = default_elements_notes(old_chart['points'])
    new_default_elements = default_elements_notes(new_chart['points'])
    current_elements = (reconciled.get('elements') or '').strip()
    stale_elements = False
    if not current_elements or current_elements == old_default_elements.strip():
        if reconciled.get('elements', '') != new_default_elements:
            reconciled['elements'] = new_default_elements
            changed_anything = True
    else:
        old_totals = element_analysis(old_chart['points'])['totals']
        new_totals = element_analysis(new_chart['points'])['totals']
        if old_totals != new_totals:
            stale_elements = True

    if not changed_anything:
        return None, stale_points, stale_elements
    return reconciled, stale_points, stale_elements


def _safe_return_to(raw_url, chart_id, chart):
    """Garante redirecionamento seguro após editar dados do mapa."""
    default_url = f'/mapas/{chart_id}'
    candidate = (raw_url or '').strip()
    if not candidate or not candidate.startswith('/') or candidate.startswith('//'):
        return default_url
    if '\r' in candidate or '\n' in candidate:
        return default_url
    if candidate.startswith(f'/mapas/{chart_id}/astrocartografia') and chart.get('uncertainty'):
        return default_url
    allowed_prefixes = (
        f'/mapas/{chart_id}',
        '/',
    )
    if candidate == '/' or candidate.startswith(f'/mapas/{chart_id}'):
        return candidate
    return default_url


def split_corrections(form, start, end):
    split = datetime.fromisoformat(form['split_local'])
    return {'kind': 'corrections', 'segments': [
        {'start': start, 'end': split, 'offset_seconds': int(form['offset_minutes']) * 60,
         'source': form.get('historical_source', '').strip()},
        {'start': split, 'end': end, 'offset_seconds': int(form['second_offset_minutes']) * 60,
         'source': form.get('second_source', '').strip()}]}


def _cities_lod_for_zoom(zoom):
    if zoom <= 3:
        return 1_000_000, 60
    if zoom <= 5:
        return 300_000, 80
    if zoom <= 7:
        return 100_000, 100
    if zoom <= 9:
        return 25_000, 120
    return 5_000, 150


def _parse_curated_cities_from_form(form, relocated_ids):
    """Lê os metadados de curadoria (objetivo, horizonte e nota) de cada cidade selecionada."""
    raw_items = []
    for loc_id in relocated_ids:
        raw_items.append({
            'location_id': loc_id,
            'goal': form.get(f'curated_goal_{loc_id}', 'carreira'),
            'horizon': form.get(f'curated_horizon_{loc_id}', 'moradia'),
            'note': form.get(f'curated_note_{loc_id}', ''),
        })
    return normalize_curated_cities(raw_items, relocated_ids=relocated_ids)


def _client_draft_bodies(draft_data):
    """Usa as mesmas regras de corpos celestes do Estúdio (padrão sem Nodo Sul)."""
    raw = draft_data.get('bodies') if isinstance(draft_data, dict) else None
    return list(dict.fromkeys(raw or DEFAULT_BODIES))


def _build_curated_cards(curated_entries, relocated_locations, astro_data):
    """Monta cartões ricos das cidades curadas para Estúdio, Visão do Cliente e PDF."""
    loc_by_id = {loc['id']: loc for loc in (relocated_locations or [])}
    cards = []
    for entry in curated_entries:
        loc = loc_by_id.get(entry['location_id'])
        if not loc:
            continue
        goal_info = GOALS_BY_ID.get(entry['goal'], GOALS[0])
        horizon_info = HORIZONS.get(entry['horizon'], HORIZONS['moradia'])
        nearest_raw = inspect_city_lines(astro_data, loc, limit=4)
        nearest_lines = []
        for item in nearest_raw:
            desc = describe_line(
                item['body'],
                item['angle'],
                item['distance_km'],
                goal_id=goal_info['id'],
            )
            nearest_lines.append({
                **item,
                'human_label': human_line_label(
                    item['body'],
                    item['angle'],
                    goal_id=goal_info['id'],
                ),
                'profile': desc['profile'],
                'profile_label': desc['profile_label'],
                'intensity': desc['intensity'],
                'summary': desc['summary'],
            })
        primary_profile = (
            ENERGY_PROFILES[nearest_lines[0]['profile']]
            if nearest_lines
            else ENERGY_PROFILES['fluxo']
        )
        cards.append({
            'location_id': loc['id'],
            'location': loc,
            'city_label': ', '.join(
                filter(None, (loc.get('name'), loc.get('region'), loc.get('country')))
            ),
            'goal': goal_info['id'],
            'goal_label': goal_info['label'],
            'goal_short_label': goal_info['short_label'],
            'horizon': horizon_info['id'],
            'horizon_label': horizon_info['label'],
            'horizon_short_label': horizon_info['short_label'],
            'note': entry.get('note', ''),
            'primary_profile': primary_profile,
            'nearest_lines': nearest_lines,
        })
    return cards


def _build_interactive_map_data(
    astro_data,
    *,
    chart_id,
    birth_loc,
    relocated_locations,
    region,
    radius_km,
    country,
    curated_cards=None,
    natal_context=None,
    mode='astrologer',
    client_token=None,
):
    lines_payload = []
    for line in astro_data.get('lines', []):
        body = line['body']
        angle = line['angle']
        style = ANGLE_STYLES.get(angle, {'dash': '', 'width': '1.4'})
        profile = profile_for_line(body, angle)
        lines_payload.append({
            'body': body,
            'body_label': BODY_LABELS.get(body, body),
            'angle': angle,
            'angle_label': ANGLE_LABELS.get(angle, angle),
            'scenario_short': ANGLE_CLIENT_SHORT.get(angle, ANGLE_LABELS.get(angle, angle)),
            'label': f"{BODY_LABELS.get(body, body)} · {angle}",
            'human_label': human_line_label(body, angle),
            'profile': profile['id'],
            'profile_label': profile['label'],
            'color': BODY_COLORS.get(body, '#245c4a'),
            'dash': style['dash'],
            'width': float(style['width']),
            'points': line.get('points', []),
        })

    birth_point = None
    if birth_loc and birth_loc.get('latitude') is not None and birth_loc.get('longitude') is not None:
        birth_point = {
            'name': birth_loc.get('name', 'Nascimento'),
            'region': birth_loc.get('region') or '',
            'country': birth_loc.get('country') or '',
            'latitude': float(birth_loc['latitude']),
            'longitude': float(birth_loc['longitude']),
        }

    curated_by_id = {card['location_id']: card for card in (curated_cards or [])}
    relocated_points = []
    for loc in (relocated_locations or []):
        card = curated_by_id.get(loc['id'])
        relocated_points.append({
            'id': loc['id'],
            'name': loc['name'],
            'region': loc.get('region') or '',
            'country': loc.get('country') or '',
            'latitude': float(loc['latitude']),
            'longitude': float(loc['longitude']),
            'goal': card['goal'] if card else None,
            'goal_short_label': card['goal_short_label'] if card else '',
            'horizon_short_label': card['horizon_short_label'] if card else '',
            'note': card['note'] if card else '',
            'nearest_line_keys': [
                f"{line['body']}:{line['angle']}"
                for line in (card['nearest_lines'][:3] if card else [])
            ],
        })

    zeniths_payload = [
        {
            'body': item['body'],
            'body_label': BODY_LABELS.get(item['body'], item['body']),
            'label': item['label'],
            'color': BODY_COLORS.get(item['body'], '#245c4a'),
            'latitude': float(item['latitude']),
            'longitude': float(item['longitude']),
        }
        for item in astro_data.get('zeniths', [])
    ]

    payload = {
        'mode': mode,
        'method': astro_data['conventions']['method'],
        'conventions': astro_data['conventions'],
        'region': region,
        'regions': REGIONS,
        'radius_km': radius_km,
        'country': country or '',
        'bodies': astro_data['bodies'],
        'all_bodies': list(ALL_BODIES),
        'body_labels': BODY_LABELS,
        'angle_labels': ANGLE_LABELS,
        'angle_client_labels': ANGLE_CLIENT_LABELS,
        'body_colors': BODY_COLORS,
        'body_glyph_svgs': {
            body: planet_icon(body, 'currentColor')
            for body in ALL_BODIES
        },
        'birth_point': birth_point,
        'relocated_points': relocated_points,
        'max_relocated_cities': MAX_RELOCATED_CITIES,
        'lines': lines_payload,
        'zeniths': zeniths_payload,
        'goals': serialize_goals_for_client(),
        'energy_profiles': ENERGY_PROFILES,
    }
    if mode == 'client' and client_token:
        payload['client_token'] = client_token
        payload['max_saved_places'] = MAX_CLIENT_SAVED_PLACES
        payload['api_urls'] = {
            'inspect': f'/api/cliente/astrocartografia/{client_token}/inspecionar',
            'radar': f'/api/cliente/astrocartografia/{client_token}/radar',
            'cities': f'/api/cliente/astrocartografia/{client_token}/cidades',
            'search': f'/api/cliente/astrocartografia/{client_token}/buscar',
            'countries': f'/api/cliente/astrocartografia/{client_token}/paises',
            'geometry': f'/api/cliente/astrocartografia/{client_token}/geometria',
            'saved_places': f'/api/cliente/astrocartografia/{client_token}/locais-salvos',
        }
    else:
        payload['chart_id'] = chart_id
        payload['natal_context'] = natal_context or {}
        payload['api_urls'] = {
            'inspect': f'/api/mapas/{chart_id}/astrocartografia/inspecionar',
            'radar': f'/api/mapas/{chart_id}/astrocartografia/radar',
            'cities': '/api/astrocartografia/cidades',
            'search': '/localidades',
            'geometry': '/api/mapas/geometria/world',
        }
    return payload


def _env_flag(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


def _parse_allowed_hosts(raw_hosts):
    if not raw_hosts:
        return set()
    return {
        host.strip().lower()
        for host in raw_hosts.split(',')
        if host.strip()
    }


def _is_local_or_lan_ip(addr):
    if not addr:
        return False
    try:
        ip = ipaddress.ip_address(addr.strip('[]'))
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private or ip.is_link_local


def _is_local_or_lan_host(host):
    if host in ('127.0.0.1', 'localhost', '[::1]') or host.endswith('.local'):
        return True
    return _is_local_or_lan_ip(host)


LOCAL_DEV_USER_EMAIL = 'local@localhost'

CLIENT_SAVED_PLACES_POST_RE = re.compile(
    r'^/api/cliente/astrocartografia/[^/]+/locais-salvos$'
)
CLIENT_SAVED_PLACES_DELETE_RE = re.compile(
    r'^/api/cliente/astrocartografia/[^/]+/locais-salvos/\d+$'
)


def _is_client_saved_places_write(path, method):
    if method == 'POST' and CLIENT_SAVED_PLACES_POST_RE.match(path):
        return True
    if method == 'DELETE' and CLIENT_SAVED_PLACES_DELETE_RE.match(path):
        return True
    return False


PUBLIC_GET_PREFIXES = (
    '/cliente/entrega/',
    '/cliente/astrocartografia/',
    '/api/cliente/astrocartografia/',
    '/cliente/transitos/',
    '/api/cliente/transitos/',
    '/marca/',
    '/static/',
    '/auth/',
    '/apple-touch-icon',
)

PUBLIC_GET_PATHS = (
    '/health',
    '/login',
    '/favicon.ico',
    '/robots.txt',
    '/manifest.webmanifest',
    '/sw.js',
)

# Parâmetro de rota -> tipo de recurso cujo dono precisa ser o usuário logado.
OWNERSHIP_VIEW_ARGS = {
    'chart_id': 'chart',
    'revision_id': 'revision',
    'draft_id': 'astro_draft',
}

OWNERSHIP_EXPORT_ENDPOINTS = {
    'download': 'export',
    'download_astrocartography': 'astro_export',
}


def create_app(data_dir=None, auth_config=None, cf_verifier=None, email_provider=None):
    resolved_data_dir = (
        data_dir
        or os.environ.get('PORTAL_DATA_DIR')
        or Path(__file__).resolve().parent.parent / 'data'
    )
    root = Path(resolved_data_dir)
    root.mkdir(parents=True, exist_ok=True)
    store = Storage(root / 'atendimentos.sqlite')
    resolved_email_provider = email_provider or create_email_provider()
    app = Flask(__name__)

    allowed_hosts = _parse_allowed_hosts(os.environ.get('PORTAL_ALLOWED_HOSTS'))
    trust_proxy = _env_flag('PORTAL_TRUST_PROXY', default=False)
    secret_key = os.environ.get('PORTAL_SECRET_KEY')
    auth_config = auth_config or AuthConfig.from_env()

    if allowed_hosts and not secret_key:
        raise RuntimeError('PORTAL_SECRET_KEY é obrigatório quando PORTAL_ALLOWED_HOSTS está definido.')

    # Sem domínio público e sem provedor de login configurado: modo local do piloto,
    # restrito a 127.0.0.1, com um usuário local automático.
    local_dev_mode = not allowed_hosts and not auth_config.any_provider_enabled
    allow_lan = local_dev_mode and _env_flag('PORTAL_LAN_ACCESS', default=False)

    bootstrap_owner_id = None
    for email in auth_config.admin_emails:
        admin_id = store.ensure_admin(email)
        if bootstrap_owner_id is None:
            bootstrap_owner_id = admin_id
    if local_dev_mode:
        app.config['TEMPLATES_AUTO_RELOAD'] = True
        app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
        local_user = store.get_user_by_email(LOCAL_DEV_USER_EMAIL)
        local_user_id = local_user['id'] if local_user else store.create_user(
            LOCAL_DEV_USER_EMAIL,
            'Astrólogo local',
            'admin',
        )
        if bootstrap_owner_id is None:
            bootstrap_owner_id = local_user_id
    if bootstrap_owner_id is not None:
        store.claim_orphan_appointments(bootstrap_owner_id)

    if trust_proxy:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=1,
            x_proto=1,
            x_host=1,
            x_prefix=1,
        )

    app.secret_key = secret_key if secret_key else secrets.token_bytes(32)
    app.config.update(
        MAX_CONTENT_LENGTH=12 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=trust_proxy,
        # Lax é necessário para o retorno do Google (navegação vinda de outro site).
        SESSION_COOKIE_SAMESITE='Lax',
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )

    @app.errorhandler(413)
    def handle_payload_too_large(_error):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'O áudio ultrapassa o limite máximo de 10 MB.'}), 413
        return 'Arquivo muito grande.', 413

    app.register_blueprint(
        create_auth_blueprint(
            store,
            auth_config,
            cf_verifier,
            local_dev_email=LOCAL_DEV_USER_EMAIL if local_dev_mode else None,
        )
    )

    def _current_user():
        if local_dev_mode:
            if session.get(SESSION_LOCAL_LOGGED_OUT_KEY):
                return None
            return store.get_user_by_email(LOCAL_DEV_USER_EMAIL)
        user_id = session.get(SESSION_USER_KEY)
        if not user_id:
            return None
        user = store.get_user(user_id)
        if user is None or not user['active']:
            session.pop(SESSION_USER_KEY, None)
            return None
        return user

    def _require_owner_access(user):
        view_args = request.view_args or {}
        checks = [
            (kind, view_args[arg])
            for arg, kind in OWNERSHIP_VIEW_ARGS.items()
            if arg in view_args
        ]
        export_kind = OWNERSHIP_EXPORT_ENDPOINTS.get(request.endpoint)
        if export_kind and 'export_id' in view_args:
            checks.append((export_kind, view_args['export_id']))
        for kind, resource_id in checks:
            try:
                owner_id = store.owner_of(kind, resource_id)
            except KeyError:
                abort(404)
            if owner_id != user['id'] and user['role'] != 'admin':
                abort(404)

    @app.before_request
    def access_guard():
        g.user = None
        if request.method == 'GET' and request.path == '/health':
            return None

        request_host = request.host.split(':')[0].lower()
        is_client_saved_write = _is_client_saved_places_write(request.path, request.method)
        is_public_route = is_client_saved_write or (
            request.method in ('GET', 'HEAD')
            and (
                request.path in PUBLIC_GET_PATHS
                or request.path.startswith(PUBLIC_GET_PREFIXES)
            )
        )

        if allowed_hosts:
            if request_host not in allowed_hosts:
                abort(403)
        elif not is_public_route:
            if allow_lan:
                if not _is_local_or_lan_ip(request.remote_addr) or not _is_local_or_lan_host(request_host):
                    abort(403)
            elif request.remote_addr not in ('127.0.0.1', '::1') or request_host not in ('127.0.0.1', 'localhost', '[::1]'):
                abort(403)

        if is_public_route:
            return None

        if local_dev_mode and request.method == 'POST' and request.path == '/auth/local':
            if not session.get('csrf') or request.form.get('csrf') != session['csrf']:
                abort(403)
            return None

        if request.path.startswith('/api/'):
            g.user = _current_user()
            if g.user is None:
                return jsonify({'error': 'Sessão expirada. Entre novamente.'}), 401
            if (
                request.method == 'POST'
                and not is_client_saved_write
                and (not session.get('csrf') or request.form.get('csrf') != session['csrf'])
            ):
                abort(403)
        else:
            if (
                request.method == 'POST'
                and not is_client_saved_write
                and (not session.get('csrf') or request.form.get('csrf') != session['csrf'])
            ):
                abort(403)
            g.user = _current_user()
            if g.user is None:
                next_path = request.full_path if request.query_string else request.path
                return redirect(url_for('auth.login', next=next_path))

        if request.path.startswith('/admin') and g.user['role'] != 'admin':
            abort(403)

        _require_owner_access(g.user)
        return None

    def _resolve_user_branding(user, *, include_logo_data_uri=False):
        if not user or not user.get('white_label_enabled'):
            return DEFAULT_BRAND
        row = store.get_user_branding(user['id'])
        return resolve_branding(
            user=user,
            branding_row=row,
            data_dir=root,
            include_logo_data_uri=include_logo_data_uri,
        )

    def _resolve_appointment_branding(appointment_id, *, include_logo_data_uri=False):
        try:
            owner_id = store.owner_of('appointment', appointment_id)
        except KeyError:
            return DEFAULT_BRAND
        if owner_id is None:
            return DEFAULT_BRAND
        owner = store.get_user(owner_id)
        return _resolve_user_branding(
            owner,
            include_logo_data_uri=include_logo_data_uri,
        )

    @app.context_processor
    def inject_token():
        user = g.get('user')
        return {
            'csrf': session.setdefault('csrf', secrets.token_urlsafe(32)),
            'current_user': user,
            'brand': _resolve_user_branding(user),
            'local_dev_mode': local_dev_mode,
        }

    def _build_pwa_manifest(*, start_url='/', name=None, description=None, brand=None):
        active_brand = brand or DEFAULT_BRAND
        brand_name = active_brand.brand_name
        if active_brand.has_custom_logo:
            icons = [
                {
                    'src': active_brand.icon_192_url,
                    'sizes': '192x192',
                    'type': 'image/png',
                    'purpose': 'any',
                },
                {
                    'src': active_brand.icon_512_url,
                    'sizes': '512x512',
                    'type': 'image/png',
                    'purpose': 'any maskable',
                },
            ]
        else:
            icons = [
                {
                    'src': url_for('static', filename='icons/icon-192.png'),
                    'sizes': '192x192',
                    'type': 'image/png',
                    'purpose': 'any',
                },
                {
                    'src': url_for('static', filename='icons/icon-512.png'),
                    'sizes': '512x512',
                    'type': 'image/png',
                    'purpose': 'any',
                },
                {
                    'src': url_for('static', filename='icons/icon-512-maskable.png'),
                    'sizes': '512x512',
                    'type': 'image/png',
                    'purpose': 'maskable',
                },
            ]
        return {
            'id': start_url,
            'name': name or brand_name,
            'short_name': brand_name[:24],
            'description': (
                description
                or f'{brand_name} · Portal de autoconhecimento, mapa natal e astrocartografia.'
            ),
            'lang': 'pt-BR',
            'start_url': start_url,
            'scope': '/',
            'display': 'standalone',
            'background_color': active_brand.theme.bg,
            'theme_color': active_brand.theme.deep,
            'icons': icons,
        }

    @app.get('/health')
    def health():
        return jsonify({'status': 'ok'})

    @app.get('/marca/<token>/<filename>')
    def brand_asset(token, filename):
        asset_path = logo_file_path(root, token, filename)
        if asset_path is None or not asset_path.is_file():
            abort(404)
        response = send_file(asset_path, mimetype='image/png')
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        return response

    @app.get('/manifest.webmanifest')
    def pwa_manifest():
        user = _current_user()
        brand = _resolve_user_branding(user)
        payload = json.dumps(
            _build_pwa_manifest(brand=brand),
            ensure_ascii=False,
        )
        return Response(
            payload,
            mimetype='application/manifest+json',
            headers={'Cache-Control': 'private, max-age=300'},
        )

    @app.get('/sw.js')
    def pwa_service_worker():
        sw_path = Path(__file__).resolve().parent / 'static' / 'sw.js'
        response = send_file(
            sw_path,
            mimetype='application/javascript',
        )
        response.headers['Cache-Control'] = 'no-cache'
        response.headers['Service-Worker-Allowed'] = '/'
        return response

    @app.get('/apple-touch-icon.png')
    def apple_touch_icon():
        icon_path = Path(__file__).resolve().parent / 'static' / 'icons' / 'apple-touch-icon.png'
        response = send_file(
            icon_path,
            mimetype='image/png',
        )
        response.headers['Cache-Control'] = 'public, max-age=86400'
        return response

    def _pop_birth_edit_feedback(chart_id=None):
        feedback = session.get('birth_edit_feedback')
        if not isinstance(feedback, dict):
            return None
        if chart_id is not None and feedback.get('chart_id') != chart_id:
            return None
        return session.pop('birth_edit_feedback', None)

    @app.get('/')
    def index():
        return render_template(
            'index.html',
            appointments=store.list_appointments(owner_user_id=g.user['id']),
            error=request.args.get('error'),
            birth_edit_feedback=_pop_birth_edit_feedback(),
        )

    @app.get('/api/atendimentos')
    def api_appointments():
        appointments = store.list_appointments(owner_user_id=g.user['id'])
        items = []
        for item in appointments:
            chart_id = item.get('latest_chart_id')
            if not chart_id:
                continue
            data = item.get('data') or {}
            items.append({
                'appointment_id': item['id'],
                'chart_id': chart_id,
                'name': data.get('name', ''),
                'birth_label': data.get('birth_label', ''),
                'location_label': data.get('location_label', ''),
            })
        return jsonify({'items': items})

    @app.get('/admin/atendimentos')
    def admin_appointments():
        appointments = store.list_all_appointments_with_owner()
        current_user_id = g.user['id']
        own_count = 0
        unassigned_count = 0
        astrologers_by_id = {}

        for item in appointments:
            owner = item['owner']
            if owner is None:
                unassigned_count += 1
                continue
            owner_id = owner['id']
            if owner_id == current_user_id:
                own_count += 1
                continue
            if owner_id not in astrologers_by_id:
                astrologers_by_id[owner_id] = {
                    'id': owner_id,
                    'label': owner['name'] or owner['email'],
                    'email': owner['email'],
                    'count': 0,
                }
            astrologers_by_id[owner_id]['count'] += 1

        other_astrologers = sorted(
            astrologers_by_id.values(),
            key=lambda entry: entry['label'].casefold(),
        )

        return render_template(
            'admin_appointments.html',
            appointments=appointments,
            own_count=own_count,
            other_astrologers=other_astrologers,
            unassigned_count=unassigned_count,
        )

    @app.get('/admin/usuarios')
    def admin_users():
        return render_template(
            'admin_users.html',
            users=store.list_users(),
            roles=USER_ROLES,
            admin_emails=auth_config.admin_emails,
            error=request.args.get('error'),
        )

    @app.post('/admin/usuarios')
    def admin_create_user():
        role = request.form.get('role', 'astrologer')
        white_label_enabled = (
            True
            if role == 'admin'
            else request.form.get('white_label_enabled') == '1'
        )
        try:
            store.create_user(
                request.form.get('email', ''),
                request.form.get('name', ''),
                role,
                white_label_enabled=white_label_enabled,
            )
        except ValueError as exc:
            return redirect(url_for('admin_users', error=str(exc)))
        return redirect(url_for('admin_users'))

    @app.post('/admin/usuarios/<int:user_id>/status')
    def admin_set_user_status(user_id):
        target = store.get_user(user_id)
        if target is None:
            abort(404)
        activate = request.form.get('active') == '1'
        if not activate and (target['id'] == g.user['id'] or target['email'] in auth_config.admin_emails):
            return redirect(url_for(
                'admin_users',
                error='Este usuário não pode ser desativado por aqui.',
            ))
        store.set_user_active(user_id, activate)
        return redirect(url_for('admin_users'))

    @app.post('/admin/usuarios/<int:user_id>/editar')
    def admin_update_user(user_id):
        target = store.get_user(user_id)
        if target is None:
            abort(404)
        is_server_admin = target['email'] in auth_config.admin_emails
        is_self = target['id'] == g.user['id']

        name = request.form.get('name', target['name'])
        if is_server_admin:
            email = target['email']
            role = 'admin'
            active = True
            white_label_enabled = True
        elif is_self:
            email = request.form.get('email', target['email'])
            role = target['role']
            active = True
            white_label_enabled = (
                True
                if role == 'admin'
                else request.form.get('white_label_enabled') == '1'
            )
        else:
            email = request.form.get('email', target['email'])
            role = request.form.get('role', target['role'])
            active = request.form.get('active', '1' if target['active'] else '0') == '1'
            white_label_enabled = request.form.get('white_label_enabled') == '1'

        try:
            store.update_user(
                user_id,
                email=email,
                name=name,
                role=role,
                active=active,
                white_label_enabled=white_label_enabled,
            )
        except ValueError as exc:
            return redirect(url_for('admin_users', error=str(exc)))
        return redirect(url_for('admin_users'))

    @app.post('/admin/usuarios/<int:user_id>/remover')
    def admin_delete_user(user_id):
        target = store.get_user(user_id)
        if target is None:
            abort(404)
        if target['id'] == g.user['id'] or target['email'] in auth_config.admin_emails:
            return redirect(url_for(
                'admin_users',
                error='Este usuário não pode ser removido por aqui.',
            ))
        old_branding = store.get_user_branding(user_id)
        if old_branding and old_branding.get('logo_token'):
            remove_logo_files(root, old_branding['logo_token'])
        store.delete_user(user_id)
        return redirect(url_for('admin_users'))

    @app.get('/configuracoes/marca')
    def brand_settings():
        if not g.user.get('white_label_enabled'):
            abort(403)
        saved_branding = store.get_user_branding(g.user['id']) or {}
        effective_brand = _resolve_user_branding(g.user)
        return render_template(
            'brand_settings.html',
            saved_branding=saved_branding,
            effective_brand=effective_brand,
            themes=BRAND_THEMES,
            default_brand=DEFAULT_BRAND,
            error=request.args.get('error'),
            saved=request.args.get('salvo') == '1',
            restored=request.args.get('restaurado') == '1',
        )

    @app.post('/configuracoes/marca')
    def save_brand_settings():
        if not g.user.get('white_label_enabled'):
            abort(403)
        existing = store.get_user_branding(g.user['id']) or {}
        old_token = existing.get('logo_token', '')
        old_filename = existing.get('logo_filename', '')
        old_theme_id = existing.get('theme_id', 'cabala')

        try:
            validated = validate_branding_form(request.form)
            remove_logo = request.form.get('remove_logo') == '1'
            logo_file = request.files.get('logo')
            has_new_upload = bool(logo_file and (logo_file.filename or '').strip())

            next_token = old_token
            next_filename = old_filename
            token_to_cleanup = ''

            if remove_logo:
                next_token = ''
                next_filename = ''
                token_to_cleanup = old_token
            elif has_new_upload:
                raw_bytes = logo_file.read()
                next_token, next_filename = process_and_save_logo(
                    raw_bytes,
                    root,
                    theme_id=validated['theme_id'],
                )
                token_to_cleanup = old_token
            elif old_token and validated['theme_id'] != old_theme_id:
                next_token, next_filename = regenerate_pwa_icons(
                    root,
                    old_token,
                    validated['theme_id'],
                )
                token_to_cleanup = old_token

            validated['logo_token'] = next_token
            validated['logo_filename'] = next_filename
            store.upsert_user_branding(g.user['id'], validated)
            if token_to_cleanup and token_to_cleanup != next_token:
                remove_logo_files(root, token_to_cleanup)
        except BrandingValidationError as exc:
            return redirect(url_for('brand_settings', error=str(exc)))
        return redirect(url_for('brand_settings', salvo='1'))

    @app.post('/configuracoes/marca/restaurar')
    def restore_brand_settings():
        if not g.user.get('white_label_enabled'):
            abort(403)
        old_token = store.delete_user_branding(g.user['id'])
        if old_token:
            remove_logo_files(root, old_token)
        return redirect(url_for('brand_settings', restaurado='1'))

    @app.get('/localidades')
    def locations():
        return jsonify(search(root / 'catalog.sqlite', request.args.get('q', '')))

    @app.get('/localidades/verificar-horario')
    def check_local_time():
        zone_name = request.args.get('timezone', '').strip()
        location_id = request.args.get('location_id', '').strip()
        if not zone_name and location_id:
            try:
                loc = get_location(root / 'catalog.sqlite', location_id)
                zone_name = str(loc.get('timezone') or '').strip()
            except (KeyError, ValueError):
                zone_name = ''

        def describe_options(date_str, time_str):
            if not zone_name or not date_str or not time_str:
                return []
            try:
                local_dt = datetime.fromisoformat(f'{date_str}T{time_str}')
                candidates = utc_candidates(local_dt, zone_name)
                if len(candidates) <= 1:
                    return []
                zone = pinned_zone(zone_name)
                result = []
                for idx, utc_dt in enumerate(candidates, start=1):
                    offset = utc_dt.astimezone(zone).utcoffset()
                    total_minutes = int(offset.total_seconds() // 60) if offset is not None else 0
                    sign = '+' if total_minutes >= 0 else '-'
                    abs_min = abs(total_minutes)
                    hours = abs_min // 60
                    minutes = abs_min % 60
                    offset_label = f'UTC{sign}{hours}' if minutes == 0 else f'UTC{sign}{hours}:{minutes:02d}'
                    result.append({
                        'iso': utc_dt.isoformat(),
                        'offset_label': offset_label,
                        'label': f'{idx}ª passagem ({offset_label})',
                    })
                return result
            except (ValueError, KeyError, OSError):
                return []

        birth_date = request.args.get('birth_date', '').strip()
        birth_time = request.args.get('birth_time', '').strip()
        end_date = request.args.get('end_date', '').strip() or birth_date
        end_time = request.args.get('end_time', '').strip()
        return jsonify({
            'start_options': describe_options(birth_date, birth_time),
            'end_options': describe_options(end_date, end_time),
        })

    @app.post('/calcular')
    def calculate():
        try:
            name = request.form.get('name', '').strip()
            if not name:
                raise ValueError('Informe o nome de preferência')
            mode = request.form.get('time_certainty', 'exact')
            if mode not in ('exact', 'approximate', 'unknown'):
                raise ValueError('Escolha o grau de certeza do horário')
            local = datetime.fromisoformat(request.form['birth_date'] + 'T' + ('00:00' if mode == 'unknown' else request.form['birth_time']))
            if request.form.get('manual') == 'yes':
                if request.form.get('manual_confirmed') != 'yes':
                    raise ValueError('Confirme as coordenadas e o fuso da localidade manual')
                location = {'name': request.form.get('manual_name', '').strip(), 'region': request.form.get('manual_region', '').strip(),
                            'country': request.form.get('manual_country', '').strip(), 'latitude': float(request.form['manual_latitude']),
                            'longitude': float(request.form['manual_longitude']), 'timezone': request.form.get('manual_timezone', '').strip(),
                            'source': 'manual', 'source_version': 'confirmado pelo astrólogo'}
            else:
                location = get_location(root / 'catalog.sqlite', request.form['location_id'])
            selected = request.form.get('selected_utc', '').strip()
            selected_utc = datetime.fromisoformat(selected) if selected else None
            choice = request.form.get('historical_review', '')
            review = None
            if choice == 'iana':
                review = {'kind': 'iana'}
            elif choice == 'correction':
                review = {'kind': 'correction', 'offset_seconds': int(request.form['offset_minutes']) * 60,
                          'source': request.form.get('historical_source', '').strip(),
                          'covers_window': request.form.get('covers_window') == 'yes'}
            doubt = request.form.get('timezone_doubt') == 'yes'
            if mode == 'exact':
                if choice == 'corrections':
                    raise ValueError('Duas regras se aplicam a faixas, não a um horário exato')
                chart = calculate_exact(local, location, root / 'ephe', selected_utc=selected_utc, historical_review=review,
                                        known_timezone_disagreement=doubt)
                birth_label = local.strftime('%d/%m/%Y, %Hh%M')
            else:
                end = (local + timedelta(days=1) if mode == 'unknown' else
                       datetime.fromisoformat((request.form.get('end_date') or request.form['birth_date']) + 'T' + request.form['end_time']))
                if choice == 'corrections':
                    review = split_corrections(request.form, local, end)
                selected_end = request.form.get('selected_end_utc', '').strip()
                chart = calculate_range(local, end, location, root / 'ephe', unknown=mode == 'unknown', selected_start=selected_utc,
                                        selected_end=datetime.fromisoformat(selected_end) if selected_end else None,
                                        historical_review=review, known_timezone_disagreement=doubt)
                birth_label = local.strftime('%d/%m/%Y') + (' · hora desconhecida' if mode == 'unknown' else
                              f" · {local.strftime('%Hh%M')} a {end.strftime('%d/%m/%Y %Hh%M')} (aproximado)")
            gender = request.form.get('gender', 'female')
            if gender not in ('female', 'male'):
                gender = 'female'
            appointment = {
                'name': name,
                'gender': gender,
                'birth_label': birth_label,
                'location_label': ', '.join(filter(None, (location['name'], location['region'], location['country']))),
                'question': request.form.get('question', ''),
                'client_email': (request.form.get('client_email') or '').strip().lower(),
                'client_whatsapp': (request.form.get('client_whatsapp') or '').strip(),
            }
            appointment_id = store.create_appointment(appointment, owner_user_id=g.user['id'])
            chart_id = store.save_chart(appointment_id, chart)
            return redirect(url_for('edit', chart_id=chart_id))
        except (ValueError, KeyError, OSError, EphemerisError) as exc:
            return render_template(
                'index.html',
                appointments=store.list_appointments(owner_user_id=g.user['id']),
                error=str(exc),
            ), 400

    @app.get('/mapas/<int:chart_id>')
    def edit(chart_id):
        try:
            context = _build_edit_context(
                store,
                chart_id,
                error=request.args.get('error'),
                ephemeris_path=root / 'ephe',
                birth_edit_feedback=_pop_birth_edit_feedback(chart_id),
            )
        except KeyError:
            abort(404)
        context['email_provider_configured'] = resolved_email_provider.is_configured
        context['email_feedback'] = request.args.get('email_feedback', '')
        context['email_error'] = request.args.get('email_error', '')
        return render_template('edit.html', **context)

    def _parse_amount_cents(raw_value):
        cleaned = (raw_value or '').strip().replace('R$', '').replace(' ', '')
        if not cleaned:
            return 0
        if ',' in cleaned and '.' in cleaned:
            cleaned = cleaned.replace('.', '').replace(',', '.')
        elif ',' in cleaned:
            cleaned = cleaned.replace(',', '.')
        try:
            value = float(cleaned)
        except ValueError:
            raise ValueError('Informe um valor numérico válido (ex.: 449,00).')
        if value < 0:
            raise ValueError('O valor do serviço não pode ser negativo.')
        return int(round(value * 100))

    def _sync_admin_client_if_eligible(appointment_id, appointment):
        if g.user.get('role') != 'admin':
            return
        if not appointment.get('marketing_opt_in'):
            return
        client_email = (appointment.get('client_email') or '').strip().lower()
        if not client_email or not resolved_email_provider.is_configured:
            return
        orders = store.list_service_orders(appointment_id)
        produtos = [
            order['service_type']
            for order in orders
            if order['status'] in ('paid', 'delivered')
        ]
        ultima_compra = next(
            (
                (order.get('paid_at') or order.get('created_at') or '')[:10]
                for order in orders
                if order['status'] in ('paid', 'delivered')
            ),
            None,
        )
        resolved_email_provider.sync_admin_client(
            email=client_email,
            name=appointment.get('name', ''),
            owner_role=g.user.get('role', 'astrologer'),
            produtos_comprados=produtos,
            ultima_compra=ultima_compra,
            origem='portal',
        )

    def _sync_admin_order_to_crm_if_eligible(appointment, order):
        if g.user.get('role') != 'admin' or not order:
            return
        client_email = (appointment.get('client_email') or '').strip().lower()
        if not client_email:
            return
        try:
            sync_admin_order_to_crm(
                owner_role=g.user.get('role', 'astrologer'),
                order_id=str(order['id']),
                order_status=order.get('status', 'pending'),
                client_email=client_email,
                client_name=appointment.get('name', ''),
                service_type=order.get('service_type', 'outro'),
                amount_cents=order.get('amount_cents', 0),
            )
        except Exception:
            pass

    @app.post('/mapas/<int:chart_id>/contato')
    def update_client_contact(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        client_email = (request.form.get('client_email') or '').strip().lower()
        client_whatsapp = (request.form.get('client_whatsapp') or '').strip()
        if client_email and not EMAIL_RE.match(client_email):
            return redirect(
                url_for(
                    'edit',
                    chart_id=chart_id,
                    email_error='Informe um e-mail válido para o cliente.',
                )
                + '#sec-entrega-email'
            )
        marketing_opt_in = (
            request.form.get('marketing_opt_in') == 'yes'
            if g.user.get('role') == 'admin'
            else None
        )
        updated = store.update_appointment_contact(
            saved['appointment_id'],
            client_email=client_email,
            client_whatsapp=client_whatsapp,
            marketing_opt_in=marketing_opt_in,
        )
        _sync_admin_client_if_eligible(saved['appointment_id'], updated)
        return redirect(
            url_for(
                'edit',
                chart_id=chart_id,
                email_feedback='Contato do cliente salvo com sucesso.',
            )
            + '#sec-entrega-email'
        )

    @app.post('/mapas/<int:chart_id>/servicos')
    def create_service_order_route(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)

        service_type = (request.form.get('service_type') or 'mapa_natal').strip()
        status = (request.form.get('status') or 'pending').strip()
        payment_method = (request.form.get('payment_method') or 'pix').strip()
        notes = (request.form.get('notes') or '').strip()
        send_confirmation = request.form.get('send_confirmation_email') == 'yes'

        try:
            amount_cents = _parse_amount_cents(request.form.get('amount_brl', ''))
            order = store.create_service_order(
                saved['appointment_id'],
                owner_user_id=g.user['id'],
                service_type=service_type,
                amount_cents=amount_cents,
                status=status,
                payment_method=payment_method,
                notes=notes,
            )
        except ValueError as exc:
            return redirect(
                url_for('edit', chart_id=chart_id, email_error=str(exc))
                + '#sec-entrega-email'
            )

        _sync_admin_client_if_eligible(saved['appointment_id'], appointment)
        _sync_admin_order_to_crm_if_eligible(appointment, order)

        if send_confirmation:
            client_email = (appointment.get('client_email') or '').strip().lower()
            if not client_email:
                return redirect(
                    url_for(
                        'edit',
                        chart_id=chart_id,
                        email_error='Serviço salvo, mas cadastre o e-mail do cliente antes de enviar a confirmação.',
                    )
                    + '#sec-entrega-email'
                )
            brand = _resolve_appointment_branding(saved['appointment_id'])
            service_label = SERVICE_TYPE_LABELS.get(order['service_type'], order['service_type'])
            status_label = ORDER_STATUS_LABELS.get(order['status'], order['status'])
            amount_formatted = format_brl_cents(order['amount_cents']) if order['amount_cents'] > 0 else ''
            subject = f'Confirmação do seu estudo · {service_label}'
            html_body = render_template(
                'emails/order_confirmed.html',
                brand=brand,
                subject=subject,
                client_name=appointment.get('name', ''),
                service_label=service_label,
                status_label=status_label,
                amount_formatted=amount_formatted,
                order_notes=order['notes'],
            )
            alt_body = (
                f"Olá, {appointment.get('name', '')}.\n\n"
                f"Registramos o seu estudo: {service_label} ({status_label}).\n"
                + (f"Valor: {amount_formatted}\n" if amount_formatted else '')
                + f"\n{brand.astrologer_name} · {brand.brand_name}"
            )
            result = resolved_email_provider.send_transactional(
                to_email=client_email,
                to_name=appointment.get('name', ''),
                subject=subject,
                html_body=html_body,
                alt_body=alt_body,
                sender_name=brand.brand_name,
                reply_to=brand.contact_email,
            )
            store.record_email_delivery(
                appointment_id=saved['appointment_id'],
                owner_user_id=g.user['id'],
                recipient_email=client_email,
                template_key='order_confirmed',
                subject=subject,
                provider=result.provider,
                status='sent' if result.ok else 'failed',
                provider_message_id=result.message_id,
                error_message=result.error,
            )
            if not result.ok:
                return redirect(
                    url_for(
                        'edit',
                        chart_id=chart_id,
                        email_error=f'Serviço salvo, mas o e-mail falhou: {result.error}',
                    )
                    + '#sec-entrega-email'
                )
            return redirect(
                url_for(
                    'edit',
                    chart_id=chart_id,
                    email_feedback='Serviço registrado e e-mail de confirmação enviado.',
                )
                + '#sec-entrega-email'
            )

        return redirect(
            url_for(
                'edit',
                chart_id=chart_id,
                email_feedback='Serviço registrado com sucesso.',
            )
            + '#sec-entrega-email'
        )

    @app.post('/mapas/<int:chart_id>/servicos/<int:order_id>/status')
    def update_service_order_route(chart_id, order_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)

        action = (request.form.get('action') or 'status').strip()
        if action == 'delete':
            store.delete_service_order(order_id, saved['appointment_id'])
            return redirect(
                url_for(
                    'edit',
                    chart_id=chart_id,
                    email_feedback='Serviço removido.',
                )
                + '#sec-entrega-email'
            )

        new_status = (request.form.get('status') or '').strip()
        try:
            store.update_service_order_status(
                order_id,
                saved['appointment_id'],
                new_status,
            )
        except (KeyError, ValueError) as exc:
            return redirect(
                url_for('edit', chart_id=chart_id, email_error=str(exc))
                + '#sec-entrega-email'
            )

        _sync_admin_client_if_eligible(saved['appointment_id'], appointment)
        updated_order = next(
            (
                item
                for item in store.list_service_orders(saved['appointment_id'])
                if item['id'] == order_id
            ),
            None,
        )
        _sync_admin_order_to_crm_if_eligible(appointment, updated_order)
        return redirect(
            url_for(
                'edit',
                chart_id=chart_id,
                email_feedback='Status do serviço atualizado.',
            )
            + '#sec-entrega-email'
        )

    @app.post('/mapas/<int:chart_id>/enviar-links')
    def send_client_links_email(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)

        client_email = (
            request.form.get('client_email')
            or appointment.get('client_email')
            or ''
        ).strip().lower()
        if not client_email or not EMAIL_RE.match(client_email):
            return redirect(
                url_for(
                    'edit',
                    chart_id=chart_id,
                    email_error='Cadastre um e-mail válido do cliente antes de enviar os links.',
                )
                + '#sec-entrega-email'
            )

        astro_share = store.get_astrocartography_share_for_chart(chart_id)
        transit_share = store.get_transit_share_for_chart(chart_id)
        if not astro_share and not transit_share:
            return redirect(
                url_for(
                    'edit',
                    chart_id=chart_id,
                    email_error='Gere primeiro o link de Astrocartografia ou de Trânsitos antes de enviar por e-mail.',
                )
                + '#sec-entrega-email'
            )

        base_url = request.url_root.rstrip('/')
        astro_url = (
            f"{base_url}/cliente/astrocartografia/{astro_share['token']}"
            if astro_share
            else ''
        )
        transits_url = (
            f"{base_url}/cliente/transitos/{transit_share['token']}"
            if transit_share
            else ''
        )
        personal_note = (request.form.get('personal_note') or '').strip()[:1200]

        brand = _resolve_appointment_branding(saved['appointment_id'])
        subject = f'Seu estudo está pronto · {brand.brand_name}'
        html_body = render_template(
            'emails/delivery_links.html',
            brand=brand,
            subject=subject,
            client_name=appointment.get('name', ''),
            astro_url=astro_url,
            transits_url=transits_url,
            personal_note=personal_note,
        )
        alt_lines = [
            f"Olá, {appointment.get('name', '')},",
            '',
            f'Seu estudo preparado por {brand.astrologer_name} está pronto:',
        ]
        if astro_url:
            alt_lines.append(f'Astrocartografia interativa: {astro_url}')
        if transits_url:
            alt_lines.append(f'Painel de Trânsitos: {transits_url}')
        if personal_note:
            alt_lines.extend(['', 'Mensagem do astrólogo:', personal_note])
        alt_lines.extend(['', f'{brand.astrologer_name} · {brand.brand_name}'])
        alt_body = '\n'.join(alt_lines)

        result = resolved_email_provider.send_transactional(
            to_email=client_email,
            to_name=appointment.get('name', ''),
            subject=subject,
            html_body=html_body,
            alt_body=alt_body,
            sender_name=brand.brand_name,
            reply_to=brand.contact_email,
        )
        store.record_email_delivery(
            appointment_id=saved['appointment_id'],
            owner_user_id=g.user['id'],
            recipient_email=client_email,
            template_key='delivery_links',
            subject=subject,
            provider=result.provider,
            status='sent' if result.ok else 'failed',
            provider_message_id=result.message_id,
            error_message=result.error,
        )
        if not result.ok:
            return redirect(
                url_for(
                    'edit',
                    chart_id=chart_id,
                    email_error=f'Não foi possível enviar o e-mail: {result.error}',
                )
                + '#sec-entrega-email'
            )
        return redirect(
            url_for(
                'edit',
                chart_id=chart_id,
                email_feedback=f'Links enviados por e-mail para {client_email}.',
            )
            + '#sec-entrega-email'
        )

    @app.get('/api/mapas/<int:chart_id>/dados')
    def api_get_birth_data(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        return jsonify(_build_birth_edit_payload(chart_id, appointment, saved['data']))

    @app.post('/mapas/<int:chart_id>/editar-dados')
    def edit_birth_data(chart_id):
        is_ajax = (
            request.headers.get('X-Requested-With') == 'XMLHttpRequest'
            or 'application/json' in (request.headers.get('Accept') or '')
        )
        try:
            saved = store.get_chart(chart_id)
            old_appointment = store.get_appointment(saved['appointment_id'])
            old_chart = saved['data']
        except KeyError:
            abort(404)

        try:
            name = request.form.get('name', '').strip()
            if not name:
                raise ValueError('Informe o nome de preferência')

            gender = request.form.get('gender', old_appointment.get('gender', 'female'))
            if gender not in ('female', 'male'):
                gender = 'female'

            mode = request.form.get('time_certainty', 'exact')
            if mode not in ('exact', 'approximate', 'unknown'):
                raise ValueError('Escolha o grau de certeza do horário')

            birth_date_raw = request.form.get('birth_date', '').strip()
            birth_time_raw = '00:00' if mode == 'unknown' else request.form.get('birth_time', '').strip()
            if not birth_date_raw or (mode != 'unknown' and not birth_time_raw):
                raise ValueError('Informe a data e a hora de nascimento')
            local = datetime.fromisoformat(birth_date_raw + 'T' + birth_time_raw)

            if request.form.get('keep_existing_location') == 'yes':
                location = dict((old_chart.get('birth') or {}).get('location') or {})
                if not location:
                    raise ValueError('Selecione uma cidade na lista ou informe o local manualmente')
            elif request.form.get('manual') == 'yes':
                if request.form.get('manual_confirmed') != 'yes':
                    raise ValueError('Confirme as coordenadas e o fuso da localidade manual')
                location = {
                    'name': request.form.get('manual_name', '').strip(),
                    'region': request.form.get('manual_region', '').strip(),
                    'country': request.form.get('manual_country', '').strip(),
                    'latitude': float(request.form['manual_latitude']),
                    'longitude': float(request.form['manual_longitude']),
                    'timezone': request.form.get('manual_timezone', '').strip(),
                    'source': 'manual',
                    'source_version': 'confirmado pelo astrólogo',
                }
            else:
                location_id = request.form.get('location_id', '').strip()
                if not location_id:
                    raise ValueError('Selecione uma cidade na lista ou informe o local manualmente')
                location = get_location(root / 'catalog.sqlite', location_id)

            selected = request.form.get('selected_utc', '').strip()
            selected_utc = datetime.fromisoformat(selected) if selected else None

            choice = request.form.get('historical_review', '').strip()
            review = None
            if choice == 'iana':
                review = {'kind': 'iana'}
            elif choice == 'correction':
                offset_raw = request.form.get('offset_minutes', '').strip()
                if not offset_raw:
                    raise ValueError('Informe a diferença de fuso histórico (UTC)')
                review = {
                    'kind': 'correction',
                    'offset_seconds': int(offset_raw) * 60,
                    'source': request.form.get('historical_source', '').strip() or 'Ajuste informado pelo astrólogo',
                    'covers_window': request.form.get('covers_window') == 'yes',
                }

            doubt = request.form.get('timezone_doubt') == 'yes'
            old_payload = _build_birth_edit_payload(chart_id, old_appointment, old_chart)

            end = None
            end_date_raw = ''
            end_time_raw = ''
            selected_end = ''
            if mode != 'exact':
                if mode == 'unknown':
                    end = local + timedelta(days=1)
                else:
                    end_date_raw = request.form.get('end_date', '').strip()
                    end_time_raw = request.form.get('end_time', '').strip()
                    if not end_time_raw:
                        raise ValueError('Informe o fim da faixa horária')
                    end = datetime.fromisoformat((end_date_raw or birth_date_raw) + 'T' + end_time_raw)
                selected_end = request.form.get('selected_end_utc', '').strip()

            old_loc = old_payload['location']
            location_changed = any(
                old_loc.get(field) != location.get(field)
                for field in ('name', 'region', 'country', 'latitude', 'longitude', 'timezone')
            )
            historical_changed = (
                old_payload['historical_review'] != choice
                or old_payload['offset_minutes'] != request.form.get('offset_minutes', '').strip()
                or old_payload['historical_source'] != request.form.get('historical_source', '').strip()
            )
            astro_changed = (
                old_payload['time_certainty'] != mode
                or old_payload['birth_date'] != birth_date_raw
                or old_payload['birth_time'] != ('' if mode == 'unknown' else birth_time_raw)
                or old_payload['end_date'] != (end_date_raw if end_date_raw != birth_date_raw else '')
                or old_payload['end_time'] != (end_time_raw if mode == 'approximate' else '')
                or location_changed
                or historical_changed
                or (bool(selected) and selected != old_payload['selected_utc'])
                or (bool(selected_end) and selected_end != old_payload['selected_end_utc'])
            )

            if astro_changed:
                if mode == 'exact':
                    if choice == 'corrections':
                        raise ValueError('Duas regras se aplicam a faixas, não a um horário exato')
                    new_chart = calculate_exact(
                        local,
                        location,
                        root / 'ephe',
                        selected_utc=selected_utc,
                        historical_review=review,
                        known_timezone_disagreement=doubt,
                    )
                    birth_label = local.strftime('%d/%m/%Y, %Hh%M')
                else:
                    if choice == 'corrections':
                        review = split_corrections(request.form, local, end)
                    new_chart = calculate_range(
                        local,
                        end,
                        location,
                        root / 'ephe',
                        unknown=mode == 'unknown',
                        selected_start=selected_utc,
                        selected_end=datetime.fromisoformat(selected_end) if selected_end else None,
                        historical_review=review,
                        known_timezone_disagreement=doubt,
                    )
                    birth_label = local.strftime('%d/%m/%Y') + (
                        ' · hora desconhecida'
                        if mode == 'unknown'
                        else f" · {local.strftime('%Hh%M')} a {end.strftime('%d/%m/%Y %Hh%M')} (aproximado)"
                    )
            else:
                new_chart = old_chart
                birth_label = old_appointment.get('birth_label', '')

            updated_appointment = dict(old_appointment)
            updated_appointment['name'] = name
            updated_appointment['gender'] = gender
            if 'client_email' in request.form:
                updated_appointment['client_email'] = (
                    request.form.get('client_email') or ''
                ).strip().lower()
            if 'client_whatsapp' in request.form:
                updated_appointment['client_whatsapp'] = (
                    request.form.get('client_whatsapp') or ''
                ).strip()
            updated_appointment['birth_label'] = birth_label
            updated_appointment['location_label'] = ', '.join(
                filter(None, (location.get('name'), location.get('region'), location.get('country')))
            )

            sign_names = _load_sign_names()
            old_gender = old_appointment.get('gender', 'female')
            latest_revision = store.latest_revision(chart_id)
            reconciled_revision, stale_points, stale_elements = _reconcile_revision_after_edit(
                latest_revision,
                old_chart,
                new_chart,
                old_gender,
                gender,
                sign_names,
            )

            store.update_appointment_and_chart(
                chart_id,
                updated_appointment,
                chart_data=new_chart if astro_changed else None,
                reconciled_revision=reconciled_revision,
            )

            if astro_changed:
                summary = _summarize_chart_changes(old_chart, new_chart, sign_names)
            else:
                summary = 'Dados cadastrais atualizados (sem alteração no mapa astral).'

            session['birth_edit_feedback'] = {
                'chart_id': chart_id,
                'name': name,
                'summary': summary,
                'astro_changed': astro_changed,
                'stale_points': stale_points,
                'stale_elements': stale_elements,
            }

            target_url = _safe_return_to(request.form.get('return_to'), chart_id, new_chart)
            if is_ajax:
                return jsonify({'ok': True, 'redirect': target_url})
            return redirect(target_url)
        except (ValueError, KeyError, OSError, EphemerisError) as exc:
            if is_ajax:
                return jsonify({'error': str(exc)}), 400
            return redirect(url_for('edit', chart_id=chart_id, error=str(exc)))

    @app.post('/mapas/<int:chart_id>/conferir-fuso')
    def confirm_timezone(chart_id):
        try:
            saved = store.get_chart(chart_id)
            chart = saved['data']
            choice = request.form.get('choice')
            if choice == 'iana':
                review = {'kind': 'iana'}
            elif choice == 'correction':
                review = {'kind': 'correction', 'offset_seconds': int(request.form['offset_minutes']) * 60,
                          'source': request.form.get('historical_source', '').strip()}
            elif choice == 'corrections' and chart.get('uncertainty'):
                review = split_corrections(request.form, datetime.fromisoformat(chart['birth']['local']),
                                           datetime.fromisoformat(chart['birth']['local_end']))
            else:
                raise ValueError('Escolha uma forma de conferir o fuso')
            if chart.get('uncertainty'):
                review['covers_window'] = request.form.get('covers_window') == 'yes'
                start = datetime.fromisoformat(chart['birth']['local'])
                end = datetime.fromisoformat(chart['birth']['local_end'])
                selected_start = datetime.fromisoformat(chart['utc_window']['start'])
                selected_end = datetime.fromisoformat(chart['utc_window']['end_exclusive']) - timedelta(microseconds=1)
                updated = calculate_range(start, end, chart['birth']['location'], root / 'ephe', unknown=chart['uncertainty'] == 'unknown',
                                          selected_start=selected_start, selected_end=selected_end, historical_review=review)
            else:
                updated = calculate_exact(datetime.fromisoformat(chart['birth']['local']), chart['birth']['location'], root / 'ephe',
                                          selected_utc=datetime.fromisoformat(chart['utc']), historical_review=review)
            return redirect(url_for('edit', chart_id=store.save_recalculated_chart(chart_id, updated)))
        except (KeyError, ValueError, OSError, EphemerisError) as exc:
            return redirect(url_for('edit', chart_id=chart_id, error=str(exc)))

    @app.post('/mapas/<int:chart_id>/revisar')
    def review(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
            available = dict(available_blocks(saved['data']))
            selected = request.form.getlist('points')
            if any(key not in available for key in selected):
                abort(400)
            qa_items = [
                {
                    'question': request.form.get('question', ''),
                    'answer': request.form.get('answer', ''),
                },
            ]
            for idx in range(2, MAX_AUTHORIAL_QUESTIONS + 1):
                q_val = request.form.get(f'question_{idx}', '')
                a_val = request.form.get(f'answer_{idx}', '')
                if q_val.strip() or a_val.strip():
                    qa_items.append({
                        'question': q_val,
                        'answer': a_val,
                    })
            selected_transit_ids = [
                tid.strip()
                for tid in request.form.getlist('transit_pdf_ids')
                if tid.strip()
            ]
            transits_payload = None
            if selected_transit_ids:
                ref_date = request.form.get('transit_reference_date', '').strip() or None
                computed_transits = calculate_transits(
                    saved['data'],
                    target_date=ref_date,
                    ephemeris_path=root / 'ephe',
                    include_fast=False,
                )
                by_id = {item['id']: item for item in computed_transits['aspects']}
                chosen_items = []
                for tid in selected_transit_ids:
                    item = by_id.get(tid)
                    if not item:
                        continue
                    note = request.form.get(f'transit_note_{tid}', '').strip()
                    chosen_items.append({
                        'id': item['id'],
                        'transit_glyph': item['transit_glyph'],
                        'transit_name': item['transit_name'],
                        'aspect_glyph': item['aspect_glyph'],
                        'aspect_name': item['aspect_name'],
                        'natal_name': item['natal_name'],
                        'transit_house_num': item['transit_house_num'],
                        'transit_house_short': item['transit_house_short'],
                        'natal_house_num': item['natal_house_num'],
                        'natal_house_short': item['natal_house_short'],
                        'window_label': item['window_label'],
                        'peak_date_label': item['peak_date_label'],
                        'headline': item['headline'],
                        'reading': item['reading'],
                        'note': note or item['reading'],
                    })
                if chosen_items:
                    transits_payload = {
                        'reference_date_iso': computed_transits['reference_date_iso'],
                        'reference_date_label': computed_transits['reference_date_label'],
                        'general_message': request.form.get('transit_general_message', '').strip(),
                        'outer_houses': computed_transits['outer_houses'],
                        'items': chosen_items,
                    }
            data = {
                'elements': request.form.get('elements', ''),
                'comments': [{'title': available[key], 'text': request.form.get('comment_' + key, '')} for key in selected],
                'tikun': request.form.get('tikun', ''),
                'question': qa_items[0]['question'],
                'answer': qa_items[0]['answer'],
                'questions': qa_items,
            }
            if transits_payload:
                data['transits'] = transits_payload
            revision_id, _ = store.save_revision(chart_id, data, int(request.form['version']))
            brand = _resolve_appointment_branding(
                saved['appointment_id'],
                include_logo_data_uri=True,
            )
            _, document = render_revision(saved['data'], appointment, data, brand=brand)
            max_pages = MAX_REPORT_PAGES + 1 if transits_payload else MAX_REPORT_PAGES
            return render_template(
                'review.html',
                chart_id=chart_id,
                revision_id=revision_id,
                pages=len(document.pages),
                min_pages=MIN_REPORT_PAGES,
                max_pages=max_pages,
                pending=saved['data']['birth']['historical_review_required'],
            )
        except (KeyError, ValueError, RevisionConflict) as exc:
            return redirect(url_for('edit', chart_id=chart_id, error=str(exc)))

    @app.get('/revisoes/<int:revision_id>/previa')
    def preview(revision_id):
        try:
            revision = store.get_revision(revision_id)
            saved = store.get_chart(revision['chart_id'])
            brand = _resolve_appointment_branding(
                saved['appointment_id'],
                include_logo_data_uri=True,
            )
            html, _ = render_revision(
                saved['data'],
                store.get_appointment(saved['appointment_id']),
                revision['data'],
                brand=brand,
            )
            return html
        except KeyError:
            abort(404)

    @app.get('/revisoes/<int:revision_id>/previa-pdf')
    def preview_pdf(revision_id):
        try:
            revision = store.get_revision(revision_id)
            saved = store.get_chart(revision['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
            brand = _resolve_appointment_branding(
                saved['appointment_id'],
                include_logo_data_uri=True,
            )
            _, document = render_revision(
                saved['data'],
                appointment,
                revision['data'],
                brand=brand,
            )
            filename = _pdf_filename(appointment.get('name'), 'mapaastral', revision_id)
            return Response(
                document.write_pdf(),
                mimetype='application/pdf',
                headers={'Content-Disposition': f'inline; filename="{filename}"'},
            )
        except KeyError:
            abort(404)

    @app.post('/revisoes/<int:revision_id>/exportar')
    def export(revision_id):
        try:
            revision = store.get_revision(revision_id)
            saved = store.get_chart(revision['chart_id'])
            brand = _resolve_appointment_branding(
                saved['appointment_id'],
                include_logo_data_uri=True,
            )
            pdf = export_revision(
                saved['data'],
                store.get_appointment(saved['appointment_id']),
                revision['data'],
                brand=brand,
            )
            export_id = store.save_export(revision_id, '1', pdf)
            return redirect(url_for('download', export_id=export_id))
        except (KeyError, PageLimitError, ValueError) as exc:
            return str(exc), 400

    @app.get('/pdfs/<int:export_id>')
    def download(export_id):
        try:
            exported = store.get_export(export_id)
            pdf = exported['pdf']
            revision = store.get_revision(exported['revision_id'])
            saved = store.get_chart(revision['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
            filename = _pdf_filename(appointment.get('name'), 'mapaastral', export_id)
        except KeyError:
            abort(404)
        return send_file(BytesIO(pdf), mimetype='application/pdf', as_attachment=True, download_name=filename)

    @app.get('/mapas/<int:chart_id>/astrocartografia')
    def astrocartography(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            context = _build_edit_context(
                store,
                chart_id,
                error='A astrocartografia exige horário exato de nascimento.',
            )
            return render_template('edit.html', **context), 400

        draft_id_param = request.args.get('draft_id', '').strip()
        active_draft = None
        if draft_id_param:
            try:
                active_draft = store.get_astrocartography_draft(int(draft_id_param))
            except (ValueError, KeyError):
                abort(404)
            if active_draft['chart_id'] != chart_id:
                abort(404)
        else:
            active_draft = store.latest_astrocartography_draft(chart_id)

        draft_data = active_draft['data'] if active_draft else {}
        has_query_override = request.args.get('filter_applied') == '1' or any(
            key in request.args
            for key in (
                'method',
                'region',
                'regions',
                'country',
                'radius_km',
                'bodies',
                'relocated_location_ids',
                'add_relocated_id',
                'remove_relocated_id',
            )
        )
        use_draft_defaults = active_draft is not None and not has_query_override

        method = draft_data.get('method', 'in_mundo') if use_draft_defaults else request.args.get('method', 'in_mundo')
        if use_draft_defaults:
            if 'regions' in draft_data:
                raw_regions = list(draft_data.get('regions') or [])
            else:
                raw_regions = [draft_data.get('region', DEFAULT_REGION)]
        elif 'regions' in request.args:
            raw_regions = [item.strip() for item in request.args.getlist('regions') if item.strip()]
        else:
            raw_regions = [request.args.get('region', DEFAULT_REGION)]
        country = (
            (draft_data.get('country') or None)
            if use_draft_defaults
            else (request.args.get('country', '').strip() or None)
        )
        raw_radius = (
            str(draft_data.get('radius_km', DEFAULT_RADIUS_KM))
            if use_draft_defaults
            else request.args.get('radius_km', str(DEFAULT_RADIUS_KM)).strip()
        )
        inspect_location_id = request.args.get('inspect_location_id', '').strip() or None
        raw_bodies = request.args.getlist('bodies')
        if use_draft_defaults:
            selected_bodies = list(dict.fromkeys(draft_data.get('bodies') or DEFAULT_BODIES))
        elif request.args.get('filter_applied') == '1' or 'bodies' in request.args:
            selected_bodies = list(dict.fromkeys(item for item in raw_bodies if item))
        else:
            selected_bodies = list(DEFAULT_BODIES)

        if use_draft_defaults:
            relocated_ids = list(draft_data.get('relocated_location_ids') or [])
        else:
            relocated_ids = [item.strip() for item in request.args.getlist('relocated_location_ids') if item.strip()]
        add_relocated_id = request.args.get('add_relocated_id', '').strip()
        if add_relocated_id and add_relocated_id not in relocated_ids:
            relocated_ids.append(add_relocated_id)
        remove_relocated_id = request.args.get('remove_relocated_id', '').strip()
        if remove_relocated_id:
            relocated_ids = [item for item in relocated_ids if item != remove_relocated_id]
        include_city_crops = (
            bool(draft_data['include_city_crops'])
            if active_draft and 'include_city_crops' in draft_data
            else True
        )
        notes = draft_data.get('notes', '') if active_draft else ''

        try:
            selected_regions = validate_regions(raw_regions, allow_empty=use_draft_defaults)
            region = selected_regions[0] if selected_regions else DEFAULT_REGION
            try:
                radius_km = int(raw_radius)
            except ValueError as exc:
                raise ValueError('O raio em km deve ser um número inteiro') from exc
            validate_radius_km(radius_km)

            relocated_locations = resolve_relocated_locations(root / 'catalog.sqlite', relocated_ids)
            relocated_ids = [loc['id'] for loc in relocated_locations]
            city_regional_crops = build_city_regional_crops(relocated_locations)

            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=selected_bodies,
            )
            natal_context = build_natal_context(chart)
            curated_entries = normalize_curated_cities(
                draft_data.get('curated_cities'),
                relocated_ids=relocated_ids,
            )
            curated_cards = _build_curated_cards(curated_entries, relocated_locations, astro_data)
            curated_by_id = {entry['location_id']: entry for entry in curated_entries}

            load_map_data(root / 'maps', scale='110m')
            birth_loc = chart.get('birth', {}).get('location')
            interactive_map_data = _build_interactive_map_data(
                astro_data,
                chart_id=chart_id,
                birth_loc=birth_loc,
                relocated_locations=relocated_locations,
                region=region,
                radius_km=radius_km,
                country=country,
                curated_cards=curated_cards,
                natal_context=natal_context,
                mode='astrologer',
            )
            nearby_cities = find_nearby_cities(
                astro_data,
                root / 'catalog.sqlite',
                radius_km=radius_km,
                country=country,
                bbox=None if country else REGIONS[region]['bbox'],
            )
            inspected_city = None
            if inspect_location_id:
                try:
                    inspected_loc = get_location(root / 'catalog.sqlite', inspect_location_id)
                except KeyError as exc:
                    raise ValueError(f'Localidade não encontrada: {inspect_location_id}') from exc
                inspected_city = {
                    'location': inspected_loc,
                    'lines': inspect_city_lines(astro_data, inspected_loc, limit=10),
                }
            relocated_charts = [
                calculate_relocated_chart(chart, loc, root / 'ephe', astro_data)
                for loc in relocated_locations
            ]
            for item in relocated_charts:
                for line in item.get('nearest_lines') or []:
                    line['intensity'] = intensity_label(line['distance_km'])
            relocated_transits_by_id = {}
            if relocated_locations:
                rt_summary = evaluate_relocated_transits(
                    chart,
                    relocated_locations,
                    root / 'ephe',
                    curated_by_id=curated_by_id,
                    transit_state=(active_draft['data'].get('relocated_transits') if active_draft else None),
                    astro_data=astro_data,
                    include_svg=False,
                    relocated_charts_by_id={item['location']['id']: item for item in relocated_charts},
                )
                relocated_transits_by_id = {
                    city['location_id']: city
                    for city in rt_summary['cities']
                }
        except (ValueError, EphemerisError, FileNotFoundError) as exc:
            return str(exc), 400

        dictionary = json.loads(
            (Path(__file__).resolve().parent.parent / 'signs_dictionary.json').read_text(encoding='utf-8')
        )
        sign_names = {item['id']: item['sign_name_pt'] for item in dictionary['signs']}
        mandala = _build_mandala_context(chart, sign_names)

        share = store.get_astrocartography_share_for_chart(chart_id)
        client_share_url = (
            url_for('client_astrocartography', token=share['token'], _external=True)
            if share
            else None
        )

        return render_template(
            'astrocartography.html',
            chart=chart,
            chart_id=chart_id,
            appointment=appointment,
            mandala=mandala,
            method=method,
            method_descriptions=METHOD_DESCRIPTIONS,
            all_bodies=ALL_BODIES,
            body_labels=BODY_LABELS,
            body_symbols=BODY_SYMBOLS,
            selected_bodies=selected_bodies,
            region=region,
            selected_regions=selected_regions,
            regions=REGIONS,
            include_city_crops=include_city_crops,
            city_regional_crops=city_regional_crops,
            radius_km=radius_km,
            country=country or '',
            inspect_location_id=inspect_location_id or '',
            inspected_city=inspected_city,
            nearby_cities=nearby_cities,
            relocated_ids=relocated_ids,
            relocated_charts=relocated_charts,
            relocated_transits_by_id=relocated_transits_by_id,
            max_relocated_cities=MAX_RELOCATED_CITIES,
            conventions=astro_data['conventions'],
            interactive_map_data=interactive_map_data,
            draft_id=active_draft['id'] if active_draft else None,
            notes=notes,
            goals=GOALS,
            horizons=HORIZONS,
            energy_profiles=ENERGY_PROFILES,
            natal_context=natal_context,
            astrologer_guide=ASTROLOGER_GUIDE,
            client_glossary=CLIENT_ASTRO_GLOSSARY,
            curated_by_id=curated_by_id,
            curated_cards=curated_cards,
            client_share_url=client_share_url,
            share_notice=request.args.get('share_notice'),
            astro_exports=store.list_astrocartography_exports(saved['appointment_id']),
            historical_review_required=bool(chart.get('birth', {}).get('historical_review_required')),
            audio_notes_map=_audio_map_for_scope(chart_id, 'astrocartography'),
            birth_edit_feedback=_pop_birth_edit_feedback(chart_id),
            error=request.args.get('error'),
        )

    def _build_relocated_date_presets():
        base = parse_transit_date(today_iso(), default_today=True)
        return [
            {'iso': (base - timedelta(days=180)).isoformat(), 'offset': -180, 'label': '-6 meses'},
            {'iso': base.isoformat(), 'offset': 0, 'label': 'Hoje'},
            {'iso': (base + timedelta(days=180)).isoformat(), 'offset': 180, 'label': '+6 meses'},
            {'iso': (base + timedelta(days=365)).isoformat(), 'offset': 365, 'label': '+1 ano'},
            {'iso': (base + timedelta(days=730)).isoformat(), 'offset': 730, 'label': '+2 anos'},
        ]

    @app.get('/mapas/<int:chart_id>/astrocartografia/transitos')
    def astrocartography_transits(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return 'A astrocartografia e os trânsitos relocados exigem horário exato de nascimento.', 400

        latest_draft = store.latest_astrocartography_draft(chart_id)
        draft_data = latest_draft['data'] if latest_draft else {}
        method = draft_data.get('method', 'in_mundo')
        bodies = list(dict.fromkeys(draft_data.get('bodies') or DEFAULT_BODIES))
        relocated_ids = list(dict.fromkeys(draft_data.get('relocated_location_ids') or []))

        share = store.get_astrocartography_share_for_chart(chart_id)
        client_share_url = (
            url_for('client_astrocartography', token=share['token'], _external=True)
            if share
            else None
        )

        if not relocated_ids:
            return render_template(
                'astrocartography_transits.html',
                chart=chart,
                chart_id=chart_id,
                appointment=appointment,
                draft_id=latest_draft['id'] if latest_draft else None,
                client_share_url=client_share_url,
                max_relocated_cities=MAX_RELOCATED_CITIES,
                has_cities=False,
                initial_data=None,
                date_presets=[],
                bootstrap_payload={},
            )

        try:
            relocated_locations = resolve_relocated_locations(root / 'catalog.sqlite', relocated_ids)
            curated_entries = normalize_curated_cities(
                draft_data.get('curated_cities'),
                relocated_ids=[loc['id'] for loc in relocated_locations],
            )
            curated_by_id = {entry['location_id']: entry for entry in curated_entries}
            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=bodies,
            )
            initial_data = evaluate_relocated_transits(
                chart,
                relocated_locations,
                root / 'ephe',
                curated_by_id=curated_by_id,
                transit_state=draft_data.get('relocated_transits'),
                astro_data=astro_data,
                include_svg=True,
            )
            ephemeris_track = build_ephemeris_track(
                ephemeris_path=root / 'ephe',
            )
        except (ValueError, EphemerisError, FileNotFoundError) as exc:
            return str(exc), 400

        requested_city = request.args.get('cidade', '').strip()
        valid_city_ids = [loc['id'] for loc in relocated_locations]
        selected_city_id = requested_city if requested_city in valid_city_ids else valid_city_ids[0]

        csrf_token = session.setdefault('csrf', secrets.token_urlsafe(24))
        bootstrap_payload = {
            'chart_id': chart_id,
            'csrf': csrf_token,
            'api_url': url_for('api_astrocartography_transits', chart_id=chart_id),
            'save_url': f'/mapas/{chart_id}/astrocartografia/transitos/salvar',
            'client_share_url': client_share_url or '',
            'selected_city_id': selected_city_id,
            'ephemeris_track': ephemeris_track,
            'data': initial_data,
        }

        return render_template(
            'astrocartography_transits.html',
            chart=chart,
            chart_id=chart_id,
            appointment=appointment,
            draft_id=latest_draft['id'] if latest_draft else None,
            client_share_url=client_share_url,
            max_relocated_cities=MAX_RELOCATED_CITIES,
            has_cities=True,
            initial_data=initial_data,
            date_presets=_build_relocated_date_presets(),
            audio_notes_map=_audio_map_for_scope(chart_id, 'astrocartography_transits'),
            birth_edit_feedback=_pop_birth_edit_feedback(chart_id),
            bootstrap_payload=bootstrap_payload,
        )

    @app.get('/api/mapas/<int:chart_id>/astrocartografia/transitos')
    def api_astrocartography_transits(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return jsonify({'error': 'A astrocartografia e os trânsitos relocados exigem horário exato de nascimento.'}), 400

        raw_date = request.args.get('date', '').strip()
        raw_include_fast = request.args.get('include_fast', '1').strip().lower()
        include_fast = raw_include_fast not in ('0', 'false', 'no', 'off')
        target_location_id = request.args.get('location_id', '').strip() or None

        try:
            target_date = parse_transit_date(raw_date, default_today=False).isoformat()
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400

        latest_draft = store.latest_astrocartography_draft(chart_id)
        draft_data = latest_draft['data'] if latest_draft else {}
        method = draft_data.get('method', 'in_mundo')
        bodies = list(dict.fromkeys(draft_data.get('bodies') or DEFAULT_BODIES))
        relocated_ids = list(dict.fromkeys(draft_data.get('relocated_location_ids') or []))

        if target_location_id:
            if target_location_id not in relocated_ids:
                return jsonify({'error': f'Cidade não encontrada na curadoria: {target_location_id}'}), 400
            eval_ids = [target_location_id]
        else:
            eval_ids = relocated_ids

        try:
            relocated_locations = resolve_relocated_locations(root / 'catalog.sqlite', eval_ids)
            curated_entries = normalize_curated_cities(
                draft_data.get('curated_cities'),
                relocated_ids=relocated_ids,
            )
            curated_by_id = {entry['location_id']: entry for entry in curated_entries}
            base_state = normalize_relocated_transits(
                draft_data.get('relocated_transits'),
                relocated_ids=relocated_ids,
                default_date=target_date,
            )
            query_cities = {}
            for loc_id in eval_ids:
                existing_cfg = dict(base_state['cities'].get(loc_id, {}))
                existing_cfg['use_custom_date'] = False
                existing_cfg['custom_date'] = target_date
                query_cities[loc_id] = existing_cfg

            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=bodies,
            )
            result = evaluate_relocated_transits(
                chart,
                relocated_locations,
                root / 'ephe',
                curated_by_id=curated_by_id,
                transit_state={
                    'global_date': target_date,
                    'include_fast': include_fast,
                    'cities': query_cities,
                },
                astro_data=astro_data,
                include_svg=True,
            )
            return jsonify(result)
        except (ValueError, EphemerisError, FileNotFoundError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.post('/mapas/<int:chart_id>/astrocartografia/transitos/salvar')
    def save_astrocartography_transits(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        is_ajax = (
            request.headers.get('X-Requested-With') == 'XMLHttpRequest'
            or 'application/json' in (request.headers.get('Accept') or '')
        )
        if chart.get('uncertainty'):
            msg = 'A astrocartografia e os trânsitos relocados exigem horário exato de nascimento.'
            return (jsonify({'error': msg}), 400) if is_ajax else (msg, 400)

        raw_payload = request.form.get('payload', '').strip()
        if not raw_payload:
            msg = 'Payload JSON de trânsitos relocados é obrigatório.'
            return (jsonify({'error': msg}), 400) if is_ajax else (msg, 400)

        try:
            parsed_payload = json.loads(raw_payload)
        except ValueError:
            msg = 'Payload JSON inválido.'
            return (jsonify({'error': msg}), 400) if is_ajax else (msg, 400)

        latest_draft = store.latest_astrocartography_draft(chart_id)
        base = dict(latest_draft['data']) if latest_draft else {
            'method': 'in_mundo',
            'region': DEFAULT_REGION,
            'regions': [],
            'bodies': list(DEFAULT_BODIES),
            'radius_km': DEFAULT_RADIUS_KM,
            'country': '',
            'relocated_location_ids': [],
            'curated_cities': [],
            'notes': '',
        }
        relocated_ids = list(dict.fromkeys(base.get('relocated_location_ids') or []))

        try:
            validated = validate_relocated_transits_payload(
                parsed_payload,
                relocated_ids=relocated_ids,
            )
            draft_payload = {
                **base,
                'relocated_transits': validated,
            }
            draft_id = store.save_astrocartography_draft(chart_id, draft_payload)
            if store.get_astrocartography_share_for_chart(chart_id):
                store.upsert_astrocartography_share(chart_id, draft_id)
        except ValueError as exc:
            msg = str(exc)
            return (jsonify({'error': msg}), 400) if is_ajax else (msg, 400)

        active_client_count = sum(
            1 for cfg in validated['cities'].values() if cfg.get('include_in_client')
        )
        if is_ajax:
            return jsonify({
                'ok': True,
                'draft_id': draft_id,
                'active_client_count': active_client_count,
            })
        return redirect(url_for('astrocartography_transits', chart_id=chart_id))

    @app.post('/mapas/<int:chart_id>/astrocartografia/rascunho')
    def save_astrocartography_draft(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return 'A astrocartografia exige horário exato de nascimento.', 400

        method = request.form.get('method', 'in_mundo')
        raw_regions = [item.strip() for item in request.form.getlist('regions') if item.strip()]
        if not raw_regions and request.form.get('regions_submitted') != '1':
            raw_regions = [request.form.get('region', DEFAULT_REGION)]
        bodies = list(dict.fromkeys(item for item in request.form.getlist('bodies') if item))
        country = request.form.get('country', '').strip()
        notes = request.form.get('notes', '')
        raw_radius = request.form.get('radius_km', str(DEFAULT_RADIUS_KM)).strip()
        relocated_ids = [item.strip() for item in request.form.getlist('relocated_location_ids') if item.strip()]
        include_city_crops = request.form.get('include_city_crops') == '1'
        generate_share = request.form.get('generate_share') == '1'

        try:
            selected_regions = validate_regions(raw_regions, allow_empty=True)
            region = selected_regions[0] if selected_regions else DEFAULT_REGION
            try:
                radius_km = int(raw_radius)
            except ValueError as exc:
                raise ValueError('O raio em km deve ser um número inteiro') from exc
            validate_radius_km(radius_km)
            calculate_astrocartography(chart, root / 'ephe', method=method, bodies=bodies)
            relocated_locations = resolve_relocated_locations(root / 'catalog.sqlite', relocated_ids)
            resolved_ids = [loc['id'] for loc in relocated_locations]
            curated_cities = _parse_curated_cities_from_form(request.form, resolved_ids)
            latest_draft = store.latest_astrocartography_draft(chart_id)
            preserved_transits = preserve_relocated_transits(
                latest_draft['data'] if latest_draft else None,
                resolved_ids,
            )
            draft_payload = {
                'method': method,
                'region': region,
                'regions': selected_regions,
                'include_city_crops': include_city_crops,
                'bodies': bodies,
                'radius_km': radius_km,
                'country': country,
                'relocated_location_ids': resolved_ids,
                'curated_cities': curated_cities,
                'notes': notes,
            }
            if preserved_transits is not None:
                draft_payload['relocated_transits'] = preserved_transits
            draft_id = store.save_astrocartography_draft(chart_id, draft_payload)
            if generate_share or store.get_astrocartography_share_for_chart(chart_id):
                store.upsert_astrocartography_share(chart_id, draft_id)
        except (ValueError, EphemerisError) as exc:
            return str(exc), 400

        if generate_share:
            return redirect(
                url_for(
                    'astrocartography',
                    chart_id=chart_id,
                    draft_id=draft_id,
                    share_notice='Link exclusivo do cliente atualizado com a curadoria atual.',
                )
            )
        return redirect(
            url_for(
                'astrocartography',
                chart_id=chart_id,
                draft_id=draft_id,
                share_notice='Curadoria salva e prévia do PDF atualizada.',
            )
        )

    @app.post('/mapas/<int:chart_id>/astrocartografia/cidades')
    def update_astrocartography_cities(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return 'A astrocartografia exige horário exato de nascimento.', 400

        action = request.form.get('action', '').strip().lower()
        location_id = request.form.get('location_id', '').strip()
        redirect_anchor = request.form.get('redirect_anchor', 'mapas-relocados').strip()
        if redirect_anchor not in ('mapas-relocados', 'mapa-interativo', 'exportar-pdf'):
            redirect_anchor = 'mapas-relocados'

        if action not in ('add', 'remove') or not location_id:
            return 'Ação ou cidade inválida.', 400

        latest_draft = store.latest_astrocartography_draft(chart_id)
        base = dict(latest_draft['data']) if latest_draft else {}

        method = request.form.get('method', '').strip() or base.get('method', 'in_mundo')
        region = request.form.get('region', '').strip() or base.get('region', DEFAULT_REGION)
        regions = list(base.get('regions') or [])
        include_city_crops = bool(base.get('include_city_crops', True))
        bodies = list(dict.fromkeys(base.get('bodies') or DEFAULT_BODIES))
        radius_km = int(base.get('radius_km', DEFAULT_RADIUS_KM))
        country = str(base.get('country') or '')
        notes = str(base.get('notes') or '')
        relocated_ids = list(dict.fromkeys(base.get('relocated_location_ids') or []))

        if action == 'add':
            if location_id not in relocated_ids:
                relocated_ids.append(location_id)
        else:
            relocated_ids = [item for item in relocated_ids if item != location_id]

        try:
            relocated_locations = resolve_relocated_locations(root / 'catalog.sqlite', relocated_ids)
            resolved_ids = [loc['id'] for loc in relocated_locations]
            curated_cities = normalize_curated_cities(
                base.get('curated_cities'),
                relocated_ids=resolved_ids,
            )
            preserved_transits = preserve_relocated_transits(base, resolved_ids)
            draft_payload = {
                'method': method,
                'region': region,
                'regions': regions,
                'include_city_crops': include_city_crops,
                'bodies': bodies,
                'radius_km': radius_km,
                'country': country,
                'relocated_location_ids': resolved_ids,
                'curated_cities': curated_cities,
                'notes': notes,
            }
            if preserved_transits is not None:
                draft_payload['relocated_transits'] = preserved_transits
            draft_id = store.save_astrocartography_draft(chart_id, draft_payload)
            if store.get_astrocartography_share_for_chart(chart_id):
                store.upsert_astrocartography_share(chart_id, draft_id)
        except ValueError as exc:
            return redirect(
                url_for(
                    'astrocartography',
                    chart_id=chart_id,
                    error=str(exc),
                )
                + f'#{redirect_anchor}'
            )

        notice = (
            'Cidade adicionada e salva automaticamente na curadoria.'
            if action == 'add'
            else 'Cidade removida e curadoria atualizada.'
        )
        return redirect(
            url_for(
                'astrocartography',
                chart_id=chart_id,
                draft_id=draft_id,
                share_notice=notice,
            )
            + f'#{redirect_anchor}'
        )

    @app.post('/mapas/<int:chart_id>/astrocartografia/compartilhar')
    def share_astrocartography(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return 'A astrocartografia exige horário exato de nascimento.', 400

        latest_draft = store.latest_astrocartography_draft(chart_id)
        if latest_draft:
            draft_id = latest_draft['id']
        else:
            default_payload = {
                'method': 'in_mundo',
                'region': DEFAULT_REGION,
                'regions': [],
                'bodies': list(DEFAULT_BODIES),
                'radius_km': DEFAULT_RADIUS_KM,
                'country': '',
                'relocated_location_ids': [],
                'curated_cities': [],
                'notes': '',
            }
            draft_id = store.save_astrocartography_draft(chart_id, default_payload)

        share = store.upsert_astrocartography_share(chart_id, draft_id)
        return redirect(
            url_for(
                'astrocartography',
                chart_id=chart_id,
                draft_id=draft_id,
                share_notice=f'Link exclusivo gerado ({share["token"][:8]}…).',
            )
        )

    @app.get('/astrocartografia/<int:draft_id>/previa')
    def preview_astrocartography(draft_id):
        try:
            draft = store.get_astrocartography_draft(draft_id)
            saved = store.get_chart(draft['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        share = store.get_astrocartography_share_for_chart(draft['chart_id'])
        client_share_url = (
            url_for('client_astrocartography', token=share['token'], _external=True)
            if share
            else None
        )
        try:
            brand = _resolve_appointment_branding(
                saved['appointment_id'],
                include_logo_data_uri=True,
            )
            html, _ = render_astrocartography_pdf(
                saved['data'],
                appointment,
                draft['data'],
                root / 'maps',
                root / 'catalog.sqlite',
                root / 'ephe',
                client_share_url=client_share_url,
                brand=brand,
            )
            return html
        except (ValueError, EphemerisError, FileNotFoundError) as exc:
            return str(exc), 400

    @app.post('/astrocartografia/<int:draft_id>/exportar')
    def export_astrocartography(draft_id):
        try:
            draft = store.get_astrocartography_draft(draft_id)
            saved = store.get_chart(draft['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        share = store.get_astrocartography_share_for_chart(draft['chart_id'])
        client_share_url = (
            url_for('client_astrocartography', token=share['token'], _external=True)
            if share
            else None
        )
        try:
            brand = _resolve_appointment_branding(
                saved['appointment_id'],
                include_logo_data_uri=True,
            )
            pdf = export_astrocartography_pdf(
                saved['data'],
                appointment,
                draft['data'],
                root / 'maps',
                root / 'catalog.sqlite',
                root / 'ephe',
                client_share_url=client_share_url,
                brand=brand,
            )
            export_id = store.save_astrocartography_export(draft_id, '2', pdf)
            return redirect(url_for('download_astrocartography', export_id=export_id))
        except (ValueError, EphemerisError, FileNotFoundError) as exc:
            return str(exc), 400

    @app.get('/astrocartografia/pdfs/<int:export_id>')
    def download_astrocartography(export_id):
        try:
            exported = store.get_astrocartography_export(export_id)
            pdf = exported['pdf']
            draft = store.get_astrocartography_draft(exported['draft_id'])
            saved = store.get_chart(draft['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
            filename = _pdf_filename(appointment.get('name'), 'astrocartografia', export_id)
        except KeyError:
            abort(404)
        return send_file(
            BytesIO(pdf),
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename,
        )

    @app.get('/api/mapas/<int:chart_id>/astrocartografia/dados')
    def api_astrocartography_data(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return jsonify({'error': 'A astrocartografia exige horário exato de nascimento.'}), 400

        method = request.args.get('method', 'in_mundo')
        region = request.args.get('region', DEFAULT_REGION)
        country = request.args.get('country', '').strip() or None
        raw_radius = request.args.get('radius_km', str(DEFAULT_RADIUS_KM)).strip()
        raw_bodies = request.args.getlist('bodies')
        if request.args.get('filter_applied') == '1' or 'bodies' in request.args:
            selected_bodies = list(dict.fromkeys(item for item in raw_bodies if item))
        else:
            selected_bodies = list(DEFAULT_BODIES)
        relocated_ids = [item.strip() for item in request.args.getlist('relocated_location_ids') if item.strip()]

        try:
            validate_region(region)
            radius_km = int(raw_radius)
            validate_radius_km(radius_km)
            relocated_locations = resolve_relocated_locations(root / 'catalog.sqlite', relocated_ids)
            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=selected_bodies,
            )
            payload = _build_interactive_map_data(
                astro_data,
                chart_id=chart_id,
                birth_loc=chart.get('birth', {}).get('location'),
                relocated_locations=relocated_locations,
                region=region,
                radius_km=radius_km,
                country=country,
            )
            return jsonify(payload)
        except (ValueError, EphemerisError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.get('/api/astrocartografia/cidades')
    def api_astrocartography_cities():
        try:
            min_lat = float(request.args.get('min_lat', '-66'))
            max_lat = float(request.args.get('max_lat', '76'))
            min_lon = float(request.args.get('min_lon', '-180'))
            max_lon = float(request.args.get('max_lon', '180'))
            zoom = int(float(request.args.get('zoom', '4')))
            default_min_pop, default_limit = _cities_lod_for_zoom(zoom)
            min_pop = int(request.args.get('min_population', default_min_pop))
            limit = int(request.args.get('limit', default_limit))
            cities = list_cities_in_bbox(
                root / 'catalog.sqlite',
                lon_min=min_lon,
                lon_max=max_lon,
                lat_min=min_lat,
                lat_max=max_lat,
                min_population=min_pop,
                limit=limit,
            )
            return jsonify({
                'zoom': zoom,
                'min_population': min_pop,
                'cities': [
                    {
                        'id': city['id'],
                        'name': city['name'],
                        'region': city.get('region') or '',
                        'country': city.get('country') or '',
                        'population': city.get('population') or 0,
                        'latitude': float(city['latitude']),
                        'longitude': float(city['longitude']),
                    }
                    for city in cities
                ],
            })
        except (ValueError, TypeError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.get('/api/mapas/<int:chart_id>/astrocartografia/inspecionar')
    def api_astrocartography_inspect(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return jsonify({'error': 'A astrocartografia exige horário exato de nascimento.'}), 400

        method = request.args.get('method', 'in_mundo')
        raw_bodies = request.args.getlist('bodies')
        if request.args.get('filter_applied') == '1' or 'bodies' in request.args:
            selected_bodies = list(dict.fromkeys(item for item in raw_bodies if item))
        else:
            selected_bodies = list(DEFAULT_BODIES)
        location_id = request.args.get('location_id', '').strip() or None

        try:
            limit = int(request.args.get('limit', '10'))
            if not 1 <= limit <= 48:
                raise ValueError('Limite deve estar entre 1 e 48')
            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=selected_bodies,
            )
            location_payload = None
            if location_id:
                try:
                    loc = get_location(root / 'catalog.sqlite', location_id)
                except KeyError as exc:
                    raise ValueError(f'Localidade não encontrada: {location_id}') from exc
                lat = float(loc['latitude'])
                lon = float(loc['longitude'])
                location_payload = {
                    'id': loc['id'],
                    'name': loc['name'],
                    'region': loc.get('region') or '',
                    'country': loc.get('country') or '',
                    'population': loc.get('population') or 0,
                    'latitude': lat,
                    'longitude': lon,
                }
                matches = inspect_city_lines(
                    astro_data,
                    loc,
                    limit=limit,
                    max_distance_km=MAX_INFLUENCE_DISTANCE_KM,
                )
            else:
                if 'lat' not in request.args or 'lon' not in request.args:
                    raise ValueError('Informe lat e lon ou location_id para inspecionar')
                lat = float(request.args['lat'])
                lon = normalize_longitude(float(request.args['lon']))
                matches = inspect_point_lines(
                    astro_data,
                    lat,
                    lon,
                    limit=limit,
                    max_distance_km=MAX_INFLUENCE_DISTANCE_KM,
                )
            goal_id = request.args.get('goal', '').strip() or None
            raw_horizon = request.args.get('horizon', '').strip()
            horizon = raw_horizon if raw_horizon in HORIZONS else 'moradia'
            natal_context = build_natal_context(chart)
            natal_by_body = natal_context.get('by_body', {})
            enriched_lines = [
                {
                    **item,
                    'interpretation': describe_line(
                        item['body'],
                        item['angle'],
                        item['distance_km'],
                        goal_id=goal_id,
                        horizon=horizon,
                    ),
                    'natal': natal_by_body.get(item['body']),
                }
                for item in matches
            ]
            nearby_zeniths = [
                {
                    **item,
                    'interpretation': describe_zenith(item['body'], item['distance_km']),
                }
                for item in inspect_point_zeniths(astro_data, lat, lon, max_distance_km=500.0)
            ]
            paran_orb_raw = request.args.get('paran_orb', '2').strip()
            try:
                paran_orb = float(paran_orb_raw)
            except ValueError:
                paran_orb = 2.0
            if paran_orb not in (1.0, 2.0):
                paran_orb = 2.0
            crossings = [
                {
                    **item,
                    **describe_crossing_client(
                        item['body_a'],
                        item['angle_a'],
                        item['body_b'],
                        item['angle_b'],
                    ),
                    'interpretation': describe_crossing(
                        item['body_a'],
                        item['angle_a'],
                        item['body_b'],
                        item['angle_b'],
                    ),
                }
                for item in inspect_latitude_crossings(
                    astro_data,
                    lat,
                    max_lat_diff=paran_orb,
                    limit=16,
                )
            ]
            return jsonify({
                'latitude': round(lat, 5),
                'longitude': round(lon, 5),
                'location': location_payload,
                'lines': enriched_lines,
                'zeniths': nearby_zeniths,
                'crossings': crossings,
                'paran_orb': paran_orb,
            })
        except (ValueError, TypeError, EphemerisError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.get('/api/mapas/<int:chart_id>/astrocartografia/radar')
    def api_astrocartography_radar(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            return jsonify({'error': 'A astrocartografia exige horário exato de nascimento.'}), 400

        method = request.args.get('method', 'in_mundo')
        raw_bodies = request.args.getlist('bodies')
        if request.args.get('filter_applied') == '1' or 'bodies' in request.args:
            selected_bodies = list(dict.fromkeys(item for item in raw_bodies if item))
        else:
            selected_bodies = list(DEFAULT_BODIES)

        raw_angles = [item.strip() for item in request.args.getlist('angles') if item.strip()]
        angles_applied = request.args.get('angles_applied') == '1'
        country = request.args.get('country', '').strip() or None
        region = request.args.get('region', DEFAULT_REGION).strip() or DEFAULT_REGION
        label = request.args.get('label', '').strip()
        location_id = request.args.get('location_id', '').strip() or None

        try:
            radius_km = int(request.args.get('radius_km', str(DEFAULT_RADIUS_KM)).strip())
            validate_radius_km(radius_km)

            reference_points = None
            exclude_ids = None
            if 'lat' in request.args and 'lon' in request.args:
                lat = float(request.args['lat'])
                lon = normalize_longitude(float(request.args['lon']))
                if not -90.0 <= lat <= 90.0:
                    raise ValueError('Latitude deve estar entre -90 e 90 graus')
                dlat = 8.0
                dlon = min(45.0, 8.0 / max(0.15, math.cos(math.radians(lat))))
                bbox = (
                    max(-180.0, lon - dlon),
                    min(180.0, lon + dlon),
                    max(-85.0, lat - dlat),
                    min(85.0, lat + dlat),
                )
                title_scope = f'Arredores de {label}' if label else f'Arredores de {lat:.2f}°, {lon:.2f}°'
                country_filter = None
                reference_points = [(lat, lon)]
                exclude_ids = {location_id} if location_id else None
            elif country:
                bbox = None
                title_scope = f'País: {country}'
                country_filter = country
            elif region == 'world':
                bbox = None
                title_scope = 'Mundo'
                country_filter = None
            else:
                validate_region(region)
                bbox = REGIONS[region]['bbox']
                title_scope = REGIONS[region]['label']
                country_filter = None

            if not selected_bodies or (angles_applied and not raw_angles):
                astro_data = {'lines': []}
            else:
                astro_data = calculate_astrocartography(
                    chart,
                    root / 'ephe',
                    method=method,
                    bodies=selected_bodies,
                )
                if raw_angles:
                    allowed_angles = set(raw_angles)
                    astro_data = {
                        **astro_data,
                        'lines': [
                            line
                            for line in astro_data['lines']
                            if line['angle'] in allowed_angles
                        ],
                    }

            nearby, mode = find_radar_cities(
                astro_data,
                root / 'catalog.sqlite',
                radius_km=radius_km,
                country=country_filter,
                bbox=bbox,
                reference_points=reference_points,
                exclude_ids=exclude_ids,
                fallback_limit=80,
            )
            return jsonify({
                'title_scope': title_scope,
                'radius_km': radius_km,
                'mode': mode,
                'total': len(nearby),
                'cities': nearby[:80],
            })
        except (ValueError, TypeError, EphemerisError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.get('/api/mapas/geometria/world')
    def api_world_geometry():
        try:
            return jsonify(load_map_data(root / 'maps', scale='50m'))
        except FileNotFoundError as exc:
            return jsonify({'error': str(exc)}), 400

    @app.get('/api/paises')
    def api_countries():
        query = request.args.get('q', '').strip()
        if len(query) < 2:
            return jsonify([])
        return jsonify(search_countries(root / 'catalog.sqlite', query, limit=15))

    def _load_client_share(token):
        try:
            share = store.get_astrocartography_share_by_token(token)
            draft = store.get_astrocartography_draft(share['draft_id'])
            saved = store.get_chart(share['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)
        chart = saved['data']
        if chart.get('uncertainty'):
            abort(404)
        hub = store.get_client_delivery_hub_for_appointment(saved['appointment_id'])
        if not is_share_allowed_by_hub(hub, 'astro_map'):
            abort(404)
        return share, draft, chart, appointment

    def _saved_place_to_location(row):
        loc_id = row.get('location_id')
        region = ''
        country = ''
        if loc_id:
            try:
                catalog_loc = get_location(root / 'catalog.sqlite', loc_id)
                region = catalog_loc.get('region') or ''
                country = catalog_loc.get('country') or ''
            except KeyError:
                pass
        return {
            'id': f"saved_{row['id']}",
            'name': row['name'],
            'region': region,
            'country': country,
            'latitude': float(row['latitude']),
            'longitude': float(row['longitude']),
        }

    def _evaluate_saved_place_transit(chart, row, astro_data, *, date_iso=None, include_fast=True):
        if not chart or chart.get('uncertainty'):
            return None
        loc = _saved_place_to_location(row)
        target_iso = date_iso or today_iso()
        curated_city = {
            'location_id': loc['id'],
            'goal': row.get('goal_id') or 'carreira',
            'horizon': row.get('horizon') or 'moradia',
            'note': '',
        }
        transit_curation = {
            'include_in_client': True,
            'excluded_transit_ids': [],
            'timing_note': '',
        }
        evaluated = evaluate_city_relocated_transits(
            chart,
            loc,
            target_iso,
            root / 'ephe',
            include_fast=include_fast,
            curated_city=curated_city,
            transit_curation=transit_curation,
            astro_data=astro_data,
            include_svg=False,
        )
        evaluated['is_saved_place'] = True
        evaluated['saved_place_id'] = row['id']
        return evaluated

    def _serialize_client_saved_place(row, astro_data, *, chart=None, include_fast=True):
        goal_id = row.get('goal_id') or ''
        goal_info = GOALS_BY_ID.get(goal_id)
        horizon_id = row.get('horizon') or 'moradia'
        horizon_info = HORIZONS.get(horizon_id, HORIZONS['moradia'])
        loc_id = row.get('location_id')
        matches = None
        if loc_id:
            try:
                loc = get_location(root / 'catalog.sqlite', loc_id)
                matches = inspect_city_lines(
                    astro_data,
                    loc,
                    limit=2,
                    max_distance_km=MAX_INFLUENCE_DISTANCE_KM,
                )
            except KeyError:
                matches = None
        if matches is None:
            matches = inspect_point_lines(
                astro_data,
                float(row['latitude']),
                float(row['longitude']),
                limit=2,
                max_distance_km=MAX_INFLUENCE_DISTANCE_KM,
            )
        nearest_lines = []
        for item in matches[:2]:
            desc = describe_line(
                item['body'],
                item['angle'],
                item['distance_km'],
                goal_id=goal_id or None,
                horizon=horizon_info['id'],
            )
            nearest_lines.append({
                'key': f"{item['body']}:{item['angle']}",
                'body': item['body'],
                'human_label': desc['human_title'],
                'profile': desc['profile'],
                'profile_label': desc['profile_label'],
            })
        timing_payload = None
        if chart and not chart.get('uncertainty'):
            try:
                evaluated = _evaluate_saved_place_transit(
                    chart,
                    row,
                    astro_data,
                    include_fast=include_fast,
                )
                if evaluated:
                    timing_payload = {
                        'month_year': evaluated['month_year'],
                        'date_br': evaluated['date_br'],
                        'verdict': evaluated['verdict'],
                    }
            except (ValueError, EphemerisError, FileNotFoundError):
                timing_payload = None
        return {
            'id': row['id'],
            'timing_id': f"saved_{row['id']}",
            'name': row['name'],
            'location_id': loc_id,
            'latitude': float(row['latitude']),
            'longitude': float(row['longitude']),
            'goal_id': goal_info['id'] if goal_info else '',
            'goal_short_label': goal_info['short_label'] if goal_info else '',
            'horizon': horizon_info['id'],
            'horizon_short_label': horizon_info['short_label'],
            'nearest_lines': nearest_lines,
            'timing': timing_payload,
            'created_at': row['created_at'],
        }

    @app.get('/cliente/astrocartografia/<token>')
    def client_astrocartography(token):
        share, draft, chart, appointment = _load_client_share(token)
        draft_data = draft['data']
        method = draft_data.get('method', 'in_mundo')
        region = draft_data.get('region', DEFAULT_REGION)
        if region not in REGIONS:
            region = DEFAULT_REGION
        radius_km = int(draft_data.get('radius_km', DEFAULT_RADIUS_KM))
        relocated_ids = list(draft_data.get('relocated_location_ids') or [])
        curated_entries = normalize_curated_cities(
            draft_data.get('curated_cities'),
            relocated_ids=relocated_ids,
        )
        relocated_locations = resolve_relocated_locations(
            root / 'catalog.sqlite',
            [entry['location_id'] for entry in curated_entries],
        )
        astro_data = calculate_astrocartography(
            chart,
            root / 'ephe',
            method=method,
            bodies=_client_draft_bodies(draft_data),
        )
        curated_cards = _build_curated_cards(curated_entries, relocated_locations, astro_data)
        curated_by_id = {entry['location_id']: entry for entry in curated_entries}
        client_transits_by_id = {}
        has_client_transits = has_client_visible_transits(
            draft_data,
            relocated_ids=[loc['id'] for loc in relocated_locations],
        )
        if has_client_transits and relocated_locations:
            rt_client = evaluate_relocated_transits(
                chart,
                relocated_locations,
                root / 'ephe',
                curated_by_id=curated_by_id,
                transit_state=draft_data.get('relocated_transits'),
                astro_data=astro_data,
                include_svg=False,
                only_client_visible=True,
            )
            client_transits_by_id = {
                city['location_id']: city
                for city in rt_client['cities']
            }
            has_client_transits = bool(client_transits_by_id)
        rt_state_norm = normalize_relocated_transits(
            draft_data.get('relocated_transits'),
            relocated_ids=[loc['id'] for loc in relocated_locations],
        )
        saved_places = [
            _serialize_client_saved_place(
                row,
                astro_data,
                chart=chart,
                include_fast=rt_state_norm['include_fast'],
            )
            for row in store.list_client_saved_places(share['id'])
        ]
        if any(place.get('timing') for place in saved_places):
            has_client_transits = True
        birth_loc = chart.get('birth', {}).get('location')
        country = str(draft_data.get('country') or '').strip()
        bbox = None if country or region == 'world' else REGIONS[region]['bbox']
        nearby_cities, _ = find_radar_cities(
            astro_data,
            root / 'catalog.sqlite',
            radius_km=radius_km,
            country=country or None,
            bbox=bbox,
            fallback_limit=80,
        )
        interactive_map_data = _build_interactive_map_data(
            astro_data,
            chart_id=None,
            birth_loc=birth_loc,
            relocated_locations=relocated_locations,
            region=region,
            radius_km=radius_km,
            country=country,
            curated_cards=curated_cards,
            mode='client',
            client_token=token,
        )
        interactive_map_data['saved_places'] = saved_places
        client_audios = _client_audio_map(
            share['chart_id'],
            'astrocartography',
            _visible_astrocartography_audio_keys(draft_data, 'astrocartography'),
            f'/cliente/astrocartografia/{token}/audios',
        )
        client_brand = _resolve_appointment_branding(
            store.get_chart(share['chart_id'])['appointment_id']
        )
        return render_template(
            'astrocartography_client.html',
            brand=client_brand,
            client_name=appointment['name'],
            client_token=token,
            birth_label=appointment['birth_label'],
            location_label=appointment['location_label'],
            curated_cards=curated_cards,
            saved_places=saved_places,
            client_transits_by_id=client_transits_by_id,
            has_client_transits=has_client_transits,
            general_notes=draft_data.get('notes', ''),
            client_audios=client_audios,
            goals=GOALS,
            horizons=HORIZONS,
            energy_profiles=ENERGY_PROFILES,
            angle_client_labels=ANGLE_CLIENT_LABELS,
            angular_lines_guide=ANGULAR_LINES_GUIDE,
            relocation_mechanism_guide=RELOCATION_MECHANISM_GUIDE,
            client_glossary=CLIENT_ASTRO_GLOSSARY,
            regions=REGIONS,
            region=region,
            radius_km=radius_km,
            country=country,
            nearby_cities=nearby_cities,
            interactive_map_data=interactive_map_data,
        )

    @app.get('/cliente/astrocartografia/<token>/transitos')
    def client_astrocartography_transits(token):
        share, draft, chart, appointment = _load_client_share(token)
        draft_data = draft['data']
        relocated_ids = list(dict.fromkeys(draft_data.get('relocated_location_ids') or []))
        saved_rows = store.list_client_saved_places(share['id'])
        has_curated_transits = has_client_visible_transits(
            draft_data,
            relocated_ids=relocated_ids,
        )
        if not has_curated_transits and not saved_rows:
            abort(404)

        method = draft_data.get('method', 'in_mundo')
        curated_entries = normalize_curated_cities(
            draft_data.get('curated_cities'),
            relocated_ids=relocated_ids,
        )
        curated_by_id = {entry['location_id']: entry for entry in curated_entries}
        relocated_locations = resolve_relocated_locations(
            root / 'catalog.sqlite',
            [entry['location_id'] for entry in curated_entries],
        )
        astro_data = calculate_astrocartography(
            chart,
            root / 'ephe',
            method=method,
            bodies=_client_draft_bodies(draft_data),
        )
        visible_cities = []
        if has_curated_transits and relocated_locations:
            rt_client = evaluate_relocated_transits(
                chart,
                relocated_locations,
                root / 'ephe',
                curated_by_id=curated_by_id,
                transit_state=draft_data.get('relocated_transits'),
                astro_data=astro_data,
                include_svg=False,
                only_client_visible=True,
            )
            for city in rt_client['cities']:
                city['is_saved_place'] = False
                visible_cities.append(city)

        rt_state_norm = normalize_relocated_transits(
            draft_data.get('relocated_transits'),
            relocated_ids=relocated_ids,
        )
        for row in saved_rows:
            evaluated_saved = _evaluate_saved_place_transit(
                chart,
                row,
                astro_data,
                include_fast=rt_state_norm['include_fast'],
            )
            if evaluated_saved:
                visible_cities.append(evaluated_saved)

        if not visible_cities:
            abort(404)

        today_dt = parse_transit_date(None, default_today=True)
        today_iso_str = today_dt.isoformat()
        max_date_iso_str = (today_dt + timedelta(days=730)).isoformat()
        ephemeris_track = build_ephemeris_track(
            center_date=today_dt,
            ephemeris_path=root / 'ephe',
            days_before=0,
            days_after=730,
        )

        rt_client_audios = _client_audio_map(
            share['chart_id'],
            'astrocartography_transits',
            _visible_astrocartography_audio_keys(draft_data, 'astrocartography_transits'),
            f'/cliente/astrocartografia/{token}/audios',
        )
        for city in visible_cities:
            base_dt = parse_transit_date(city['iso_date'], default_today=False)
            presets = []
            for days_offset in (90, 180, 365):
                iso_p = (base_dt + timedelta(days=days_offset)).isoformat()
                presets.append({'iso': iso_p, 'label': format_month_year(iso_p)})
            city['sim_presets'] = presets
            if not city.get('is_saved_place'):
                city['timing_audio'] = rt_client_audios.get(f"city:{city['location_id']}")
            else:
                city['timing_audio'] = None

        client_bootstrap = {
            'api_url': f'/api/cliente/astrocartografia/{token}/transitos',
            'today_iso': today_iso_str,
            'max_date_iso': max_date_iso_str,
            'ephemeris_track': ephemeris_track,
            'cities': visible_cities,
        }
        client_brand = _resolve_appointment_branding(
            store.get_chart(share['chart_id'])['appointment_id']
        )
        return render_template(
            'astrocartography_client_transits.html',
            brand=client_brand,
            client_name=appointment['name'],
            client_token=token,
            birth_label=appointment['birth_label'],
            location_label=appointment['location_label'],
            today_iso=today_iso_str,
            max_date_iso=max_date_iso_str,
            cities=visible_cities,
            client_bootstrap=client_bootstrap,
        )

    @app.get('/api/cliente/astrocartografia/<token>/transitos')
    def api_client_astrocartography_transits(token):
        share, draft, chart, _ = _load_client_share(token)
        draft_data = draft['data']
        relocated_ids = list(dict.fromkeys(draft_data.get('relocated_location_ids') or []))
        location_id = request.args.get('location_id', '').strip()
        raw_date = request.args.get('date', '').strip()

        if not location_id:
            return jsonify({'error': 'Cidade não disponível neste compartilhamento.'}), 404

        normalized = normalize_relocated_transits(
            draft_data.get('relocated_transits'),
            relocated_ids=relocated_ids,
        )

        if location_id.startswith('saved_'):
            raw_saved_id = location_id.split('_', 1)[1]
            if not raw_saved_id.isdigit():
                return jsonify({'error': 'Local salvo não encontrado.'}), 404
            saved_id = int(raw_saved_id)
            saved_row = next(
                (r for r in store.list_client_saved_places(share['id']) if r['id'] == saved_id),
                None,
            )
            if not saved_row:
                return jsonify({'error': 'Local salvo não encontrado.'}), 404
            try:
                sim_date = parse_transit_date(raw_date, default_today=False).isoformat()
            except ValueError as exc:
                return jsonify({'error': str(exc)}), 400
            try:
                method = draft_data.get('method', 'in_mundo')
                astro_data = calculate_astrocartography(
                    chart,
                    root / 'ephe',
                    method=method,
                    bodies=_client_draft_bodies(draft_data),
                )
                evaluated = _evaluate_saved_place_transit(
                    chart,
                    saved_row,
                    astro_data,
                    date_iso=sim_date,
                    include_fast=normalized['include_fast'],
                )
                if not evaluated:
                    return jsonify({'error': 'Trânsitos indisponíveis para este mapa.'}), 400
                return jsonify(evaluated)
            except (ValueError, KeyError, EphemerisError, FileNotFoundError) as exc:
                return jsonify({'error': str(exc)}), 400

        if location_id not in relocated_ids:
            return jsonify({'error': 'Cidade não disponível neste compartilhamento.'}), 404

        city_cfg = normalized['cities'].get(location_id)
        if not city_cfg or not city_cfg.get('include_in_client'):
            return jsonify({'error': 'Trânsitos não habilitados para esta cidade.'}), 404

        try:
            sim_date = parse_transit_date(raw_date, default_today=False).isoformat()
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400

        try:
            method = draft_data.get('method', 'in_mundo')
            curated_entries = normalize_curated_cities(
                draft_data.get('curated_cities'),
                relocated_ids=relocated_ids,
            )
            curated_by_id = {entry['location_id']: entry for entry in curated_entries}
            loc = get_location(root / 'catalog.sqlite', location_id)
            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=_client_draft_bodies(draft_data),
            )
            evaluated = evaluate_city_relocated_transits(
                chart,
                loc,
                sim_date,
                root / 'ephe',
                include_fast=normalized['include_fast'],
                curated_city=curated_by_id.get(location_id),
                transit_curation=city_cfg,
                astro_data=astro_data,
                include_svg=False,
            )
            return jsonify(evaluated)
        except (ValueError, KeyError, EphemerisError, FileNotFoundError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.get('/cliente/astrocartografia/<token>/manifest.webmanifest')
    def client_astrocartography_manifest(token):
        share, _, _, appointment = _load_client_share(token)
        client_brand = _resolve_appointment_branding(
            store.get_chart(share['chart_id'])['appointment_id']
        )
        start_url = f'/cliente/astrocartografia/{token}'
        client_name = (appointment.get('name') or '').strip()
        app_name = (
            f'{client_brand.brand_name} · {client_name}'
            if client_name
            else f'{client_brand.brand_name} · Astrocartografia'
        )
        payload = json.dumps(
            _build_pwa_manifest(
                start_url=start_url,
                name=app_name,
                description=f'Seu mapa astrocartográfico personalizado · {client_brand.brand_name}.',
                brand=client_brand,
            ),
            ensure_ascii=False,
        )
        return Response(
            payload,
            mimetype='application/manifest+json',
            headers={'Cache-Control': 'private, max-age=300'},
        )

    @app.get('/api/cliente/astrocartografia/<token>/inspecionar')
    def api_client_astrocartography_inspect(token):
        _, draft, chart, _ = _load_client_share(token)
        draft_data = draft['data']
        method = draft_data.get('method', 'in_mundo')
        raw_goal = request.args.get('goal', '').strip()
        goal_id = raw_goal if raw_goal in GOALS_BY_ID else None
        raw_horizon = request.args.get('horizon', '').strip()
        horizon = raw_horizon if raw_horizon in HORIZONS else 'moradia'
        location_id = request.args.get('location_id', '').strip() or None

        try:
            limit = int(request.args.get('limit', '6'))
            if not 1 <= limit <= 12:
                raise ValueError('Limite inválido')
            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=_client_draft_bodies(draft_data),
            )
            location_payload = None
            if location_id:
                try:
                    loc = get_location(root / 'catalog.sqlite', location_id)
                except KeyError as exc:
                    raise ValueError('Localidade não encontrada') from exc
                lat = float(loc['latitude'])
                lon = float(loc['longitude'])
                location_payload = {
                    'id': loc['id'],
                    'name': loc['name'],
                    'region': loc.get('region') or '',
                    'country': loc.get('country') or '',
                    'latitude': lat,
                    'longitude': lon,
                }
                matches = inspect_city_lines(
                    astro_data,
                    loc,
                    limit=limit,
                    max_distance_km=MAX_INFLUENCE_DISTANCE_KM,
                )
            else:
                if 'lat' not in request.args or 'lon' not in request.args:
                    raise ValueError('Informe lat e lon ou location_id para inspecionar')
                lat = float(request.args['lat'])
                lon = normalize_longitude(float(request.args['lon']))
                matches = inspect_point_lines(
                    astro_data,
                    lat,
                    lon,
                    limit=limit,
                    max_distance_km=MAX_INFLUENCE_DISTANCE_KM,
                )

            curated_ids = {
                entry['location_id']: entry
                for entry in normalize_curated_cities(
                    draft_data.get('curated_cities'),
                    relocated_ids=draft_data.get('relocated_location_ids') or [],
                )
            }
            curated_match = curated_ids.get(location_id) if location_id else None
            enriched_lines = [
                {
                    **item,
                    'interpretation': describe_line(
                        item['body'],
                        item['angle'],
                        item['distance_km'],
                        goal_id=goal_id,
                        horizon=horizon,
                    ),
                }
                for item in matches
            ]
            nearby_zeniths = [
                {
                    **item,
                    'interpretation': describe_zenith(item['body'], item['distance_km']),
                }
                for item in inspect_point_zeniths(astro_data, lat, lon, max_distance_km=500.0)
            ]
            client_paran_orb = 2.0
            crossings = [
                {
                    **item,
                    **describe_crossing_client(
                        item['body_a'],
                        item['angle_a'],
                        item['body_b'],
                        item['angle_b'],
                    ),
                    'interpretation': describe_crossing(
                        item['body_a'],
                        item['angle_a'],
                        item['body_b'],
                        item['angle_b'],
                    ),
                }
                for item in inspect_latitude_crossings(
                    astro_data,
                    lat,
                    max_lat_diff=client_paran_orb,
                    limit=16,
                )
            ]
            return jsonify({
                'latitude': round(lat, 5),
                'longitude': round(lon, 5),
                'location': location_payload,
                'is_curated': curated_match is not None,
                'curated_note': curated_match['note'] if curated_match else '',
                'horizon': horizon,
                'lines': enriched_lines,
                'zeniths': nearby_zeniths,
                'crossings': crossings,
                'paran_orb': client_paran_orb,
            })
        except (ValueError, TypeError, EphemerisError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.get('/api/cliente/astrocartografia/<token>/radar')
    def api_client_astrocartography_radar(token):
        _, draft, chart, _ = _load_client_share(token)
        draft_data = draft['data']
        method = draft_data.get('method', 'in_mundo')
        raw_goal = request.args.get('goal', '').strip()
        goal_id = raw_goal if raw_goal in GOALS_BY_ID else None
        raw_line_keys = [item.strip() for item in request.args.getlist('line_keys') if item.strip()]
        line_keys_applied = request.args.get('line_keys_applied') == '1'
        country = request.args.get('country', '').strip() or None
        region = request.args.get('region', DEFAULT_REGION).strip() or DEFAULT_REGION
        label = request.args.get('label', '').strip()
        location_id = request.args.get('location_id', '').strip() or None

        try:
            radius_km = int(request.args.get('radius_km', str(DEFAULT_RADIUS_KM)).strip())
            validate_radius_km(radius_km)

            reference_points = None
            exclude_ids = None
            if 'lat' in request.args and 'lon' in request.args:
                lat = float(request.args['lat'])
                lon = normalize_longitude(float(request.args['lon']))
                if not -90.0 <= lat <= 90.0:
                    raise ValueError('Latitude deve estar entre -90 e 90 graus')
                dlat = 8.0
                dlon = min(45.0, 8.0 / max(0.15, math.cos(math.radians(lat))))
                bbox = (
                    max(-180.0, lon - dlon),
                    min(180.0, lon + dlon),
                    max(-85.0, lat - dlat),
                    min(85.0, lat + dlat),
                )
                title_scope = f'Arredores de {label}' if label else f'Arredores de {lat:.2f}°, {lon:.2f}°'
                country_filter = None
                reference_points = [(lat, lon)]
                exclude_ids = {location_id} if location_id else None
            elif country:
                bbox = None
                title_scope = f'País: {country}'
                country_filter = country
            elif region == 'world':
                bbox = None
                title_scope = 'Mundo'
                country_filter = None
            else:
                validate_region(region)
                bbox = REGIONS[region]['bbox']
                title_scope = REGIONS[region]['label']
                country_filter = None

            astro_data = calculate_astrocartography(
                chart,
                root / 'ephe',
                method=method,
                bodies=_client_draft_bodies(draft_data),
            )
            if goal_id:
                goal_info = GOALS_BY_ID[goal_id]
                allowed_keys = {
                    f'{body}:{angle}'
                    for pairs in goal_info['profiles'].values()
                    for body, angle in pairs
                }
                astro_data = {
                    **astro_data,
                    'lines': [
                        line
                        for line in astro_data['lines']
                        if f"{line['body']}:{line['angle']}" in allowed_keys
                    ],
                }
            elif line_keys_applied:
                allowed_keys = set(raw_line_keys)
                astro_data = {
                    **astro_data,
                    'lines': [
                        line
                        for line in astro_data['lines']
                        if f"{line['body']}:{line['angle']}" in allowed_keys
                    ],
                }

            nearby, mode = find_radar_cities(
                astro_data,
                root / 'catalog.sqlite',
                radius_km=radius_km,
                country=country_filter,
                bbox=bbox,
                reference_points=reference_points,
                exclude_ids=exclude_ids,
                fallback_limit=80,
            )
            return jsonify({
                'title_scope': title_scope,
                'radius_km': radius_km,
                'mode': mode,
                'total': len(nearby),
                'cities': nearby[:80],
            })
        except (ValueError, TypeError, EphemerisError) as exc:
            return jsonify({'error': str(exc)}), 400

    @app.get('/api/cliente/astrocartografia/<token>/cidades')
    def api_client_astrocartography_cities(token):
        _load_client_share(token)
        return api_astrocartography_cities()

    @app.get('/api/cliente/astrocartografia/<token>/buscar')
    def api_client_astrocartography_search(token):
        _load_client_share(token)
        return jsonify(search(root / 'catalog.sqlite', request.args.get('q', '')))

    @app.get('/api/cliente/astrocartografia/<token>/paises')
    def api_client_astrocartography_countries(token):
        _load_client_share(token)
        query = request.args.get('q', '').strip()
        if len(query) < 2:
            return jsonify([])
        return jsonify(search_countries(root / 'catalog.sqlite', query, limit=15))

    @app.get('/api/cliente/astrocartografia/<token>/geometria')
    def api_client_astrocartography_geometry(token):
        _load_client_share(token)
        return api_world_geometry()

    @app.post('/api/cliente/astrocartografia/<token>/locais-salvos')
    def api_client_astrocartography_save_place(token):
        share, draft, chart, _ = _load_client_share(token)
        if not request.is_json:
            return jsonify({'error': 'Envie os dados em formato JSON.'}), 415
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify({'error': 'Payload JSON inválido.'}), 400

        raw_loc_id = str(body.get('location_id') or '').strip() or None
        raw_name = str(body.get('name') or '').strip()
        raw_goal = str(body.get('goal_id') or '').strip()
        goal_id = raw_goal if raw_goal in GOALS_BY_ID else ''
        raw_horizon = str(body.get('horizon') or '').strip()
        horizon = raw_horizon if raw_horizon in HORIZONS else 'moradia'

        try:
            if raw_loc_id:
                try:
                    loc = get_location(root / 'catalog.sqlite', raw_loc_id)
                except KeyError as exc:
                    raise ValueError('Localidade não encontrada') from exc
                lat = float(loc['latitude'])
                lon = normalize_longitude(float(loc['longitude']))
                if not raw_name:
                    place_parts = [
                        loc.get('name'),
                        loc.get('region'),
                        loc.get('country'),
                    ]
                    raw_name = ' · '.join(part for part in place_parts if part)
            else:
                if 'latitude' not in body or 'longitude' not in body:
                    raise ValueError('Informe latitude e longitude para salvar um ponto.')
                lat = float(body['latitude'])
                lon = float(body['longitude'])
                if not (math.isfinite(lat) and math.isfinite(lon)):
                    raise ValueError('Coordenadas inválidas.')
                if not (-90.0 <= lat <= 90.0):
                    raise ValueError('Latitude fora do intervalo válido.')
                if not (-180.0 <= lon <= 180.0):
                    raise ValueError('Longitude fora do intervalo válido.')
                lon = normalize_longitude(lon)
                if not raw_name:
                    raw_name = f'Ponto salvo ({lat:.2f}°, {lon:.2f}°)'
        except (ValueError, TypeError) as exc:
            return jsonify({'error': str(exc)}), 400

        clean_name = raw_name[:120].strip()
        if not clean_name:
            clean_name = f'Ponto salvo ({lat:.2f}°, {lon:.2f}°)'

        try:
            saved_row = store.add_client_saved_place(
                share['id'],
                location_id=raw_loc_id,
                name=clean_name,
                latitude=lat,
                longitude=lon,
                goal_id=goal_id,
                horizon=horizon,
            )
        except SavedPlaceDuplicateError:
            return jsonify({
                'error': 'Este local já está na sua lista de locais salvos.',
                'code': 'already_saved',
            }), 409
        except SavedPlaceLimitError:
            return jsonify({
                'error': f'Limite de {MAX_CLIENT_SAVED_PLACES} locais salvos atingido.',
                'code': 'limit_reached',
            }), 422

        method = draft['data'].get('method', 'in_mundo')
        astro_data = calculate_astrocartography(
            chart,
            root / 'ephe',
            method=method,
            bodies=_client_draft_bodies(draft['data']),
        )
        rt_state_norm = normalize_relocated_transits(
            draft['data'].get('relocated_transits'),
            relocated_ids=list(dict.fromkeys(draft['data'].get('relocated_location_ids') or [])),
        )
        return jsonify({
            'place': _serialize_client_saved_place(
                saved_row,
                astro_data,
                chart=chart,
                include_fast=rt_state_norm['include_fast'],
            ),
        }), 201

    @app.delete('/api/cliente/astrocartografia/<token>/locais-salvos/<int:place_id>')
    def api_client_astrocartography_delete_place(token, place_id):
        share, _, _, _ = _load_client_share(token)
        deleted = store.delete_client_saved_place(share['id'], place_id)
        if not deleted:
            return jsonify({'error': 'Local salvo não encontrado.'}), 404
        return jsonify({'deleted': True, 'id': place_id}), 200

    def _parse_transit_draft_form(form):
        ref_date = form.get('reference_date', '').strip() or datetime.now().strftime('%Y-%m-%d')
        pinned_ids = [
            tid.strip()
            for tid in form.getlist('pinned_ids')
            if tid.strip()
        ]
        pdf_ids = [
            tid.strip()
            for tid in form.getlist('pdf_ids')
            if tid.strip()
        ]
        notes = {}
        for key, value in form.items():
            if key.startswith('note_'):
                tid = key[5:].strip()
                cleaned = str(value or '').strip()
                if tid and cleaned:
                    notes[tid] = cleaned
        return {
            'reference_date': ref_date,
            'pinned_ids': pinned_ids,
            'pdf_ids': pdf_ids,
            'notes': notes,
            'general_message': form.get('general_message', '').strip(),
        }

    @app.get('/mapas/<int:chart_id>/transitos')
    def transits_studio(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)

        latest_draft = store.latest_transit_draft(chart_id)
        draft_data = latest_draft['data'] if latest_draft else {}
        ref_date = request.args.get('date', '').strip() or draft_data.get('reference_date') or None
        include_fast = request.args.get('include_fast') == '1'

        try:
            transit_data = calculate_transits(
                saved['data'],
                target_date=ref_date,
                ephemeris_path=root / 'ephe',
                include_fast=include_fast,
            )
            merge_curated_transits(transit_data, draft_data)
            ephemeris_track = build_ephemeris_track(
                ephemeris_path=root / 'ephe',
            )
        except (ValueError, EphemerisError) as exc:
            return redirect(url_for('edit', chart_id=chart_id, error=str(exc)))

        share = store.get_transit_share_for_chart(chart_id)
        client_share_url = (
            url_for('client_transits', token=share['token'], _external=True)
            if share
            else None
        )

        return render_template(
            'transits.html',
            chart_id=chart_id,
            appointment=appointment,
            chart=saved['data'],
            transit_data=transit_data,
            ephemeris_track=ephemeris_track,
            include_fast=include_fast,
            client_share_url=client_share_url,
            audio_notes_map=_audio_map_for_scope(chart_id, 'transits'),
            birth_edit_feedback=_pop_birth_edit_feedback(chart_id),
            notice=request.args.get('notice'),
            error=request.args.get('error'),
        )

    @app.post('/mapas/<int:chart_id>/transitos/salvar')
    def save_transits_draft(chart_id):
        try:
            store.get_chart(chart_id)
        except KeyError:
            abort(404)

        draft_data = _parse_transit_draft_form(request.form)
        draft_id = store.save_transit_draft(chart_id, draft_data)
        existing_share = store.get_transit_share_for_chart(chart_id)
        if existing_share:
            store.upsert_transit_share(chart_id, draft_id)

        return redirect(
            url_for(
                'transits_studio',
                chart_id=chart_id,
                date=draft_data['reference_date'],
                notice='Curadoria de trânsitos salva com sucesso.',
            )
        )

    @app.post('/mapas/<int:chart_id>/transitos/compartilhar')
    def share_transits(chart_id):
        try:
            store.get_chart(chart_id)
        except KeyError:
            abort(404)

        latest_draft = store.latest_transit_draft(chart_id)
        if latest_draft is None:
            draft_id = store.save_transit_draft(
                chart_id,
                {
                    'reference_date': datetime.now().strftime('%Y-%m-%d'),
                    'pinned_ids': [],
                    'pdf_ids': [],
                    'notes': {},
                    'general_message': '',
                },
            )
        else:
            draft_id = latest_draft['id']
        store.upsert_transit_share(chart_id, draft_id)
        return redirect(
            url_for(
                'transits_studio',
                chart_id=chart_id,
                notice='Link da Visão do Cliente gerado! Você já pode copiar e enviar.',
            )
        )

    @app.get('/api/mapas/<int:chart_id>/transitos')
    def api_transits_data(chart_id):
        try:
            saved = store.get_chart(chart_id)
        except KeyError:
            abort(404)

        ref_date = request.args.get('date', '').strip() or None
        include_fast = request.args.get('include_fast') == '1'
        latest_draft = store.latest_transit_draft(chart_id)
        draft_data = latest_draft['data'] if latest_draft else {}

        try:
            transit_data = calculate_transits(
                saved['data'],
                target_date=ref_date,
                ephemeris_path=root / 'ephe',
                include_fast=include_fast,
            )
            merge_curated_transits(transit_data, draft_data)
            return jsonify(transit_data)
        except (ValueError, EphemerisError) as exc:
            return jsonify({'error': str(exc)}), 400

    def _load_transit_share(token):
        try:
            share = store.get_transit_share_by_token(token)
            saved = store.get_chart(share['chart_id'])
            appointment = store.get_appointment(saved['appointment_id'])
            draft = store.get_transit_draft(share['draft_id'])
        except KeyError:
            abort(404)
        hub = store.get_client_delivery_hub_for_appointment(saved['appointment_id'])
        if not is_share_allowed_by_hub(hub, 'transits'):
            abort(404)
        return share, saved, appointment, draft

    @app.get('/cliente/transitos/<token>')
    def client_transits(token):
        share, saved, appointment, draft = _load_transit_share(token)
        draft_data = draft['data'] or {}
        ref_date = request.args.get('date', '').strip() or None

        try:
            transit_data = calculate_transits(
                saved['data'],
                target_date=ref_date,
                ephemeris_path=root / 'ephe',
                include_fast=False,
            )
            merge_curated_transits(transit_data, draft_data)
            timeline = build_six_month_timeline(
                transit_data['aspects'],
                transit_data['reference_date_iso'],
            )
        except (ValueError, EphemerisError):
            abort(400)

        curated_items = [item for item in transit_data['aspects'] if item.get('pinned_client')]
        client_audios = _client_audio_map(
            share['chart_id'],
            'transits',
            _visible_transit_audio_keys(draft_data),
            f'/cliente/transitos/{token}/audios',
        )

        client_brand = _resolve_appointment_branding(
            store.get_chart(share['chart_id'])['appointment_id']
        )
        return render_template(
            'transits_client.html',
            brand=client_brand,
            client_token=token,
            client_name=appointment['name'],
            birth_label=appointment['birth_label'],
            location_label=appointment['location_label'],
            transit_data=transit_data,
            curated_items=curated_items,
            general_message=transit_data.get('general_message', ''),
            client_audios=client_audios,
            timeline=timeline,
        )

    @app.get('/cliente/transitos/<token>/manifest.webmanifest')
    def client_transits_manifest(token):
        share, _, appointment, _ = _load_transit_share(token)
        client_brand = _resolve_appointment_branding(
            store.get_chart(share['chart_id'])['appointment_id']
        )
        first_name = (appointment['name'].split() or ['Cliente'])[0]
        payload = json.dumps(
            _build_pwa_manifest(
                start_url=f'/cliente/transitos/{token}',
                name=f'Trânsitos · {first_name}',
                description=(
                    f'Acompanhamento de trânsitos astrológicos de {appointment["name"]} '
                    f'· {client_brand.brand_name}'
                ),
                brand=client_brand,
            ),
            ensure_ascii=False,
        )
        return Response(
            payload,
            mimetype='application/manifest+json',
            headers={'Cache-Control': 'private, max-age=300'},
        )

    @app.post('/api/audio/transcribe')
    def api_audio_transcribe():
        audio_file = request.files.get('audio')
        raw_bytes = audio_file.read() if audio_file else b''
        mime_type = (
            (audio_file.mimetype or audio_file.content_type or '')
            if audio_file
            else ''
        )
        try:
            normalized_mime, _ = validate_audio_upload(
                raw_bytes,
                mime_type,
                request.form.get('duration_seconds'),
            )
        except AudioValidationError as exc:
            return jsonify({'error': exc.message}), exc.status_code

        if not get_gemini_api_key():
            return jsonify({
                'error': (
                    'A transcrição por voz não está configurada no servidor '
                    '(PORTAL_GEMINI_API_KEY ausente).'
                )
            }), 503

        allowed = store.check_and_record_transcription_event(
            g.user['id'],
            limit=TRANSCRIBE_RATE_LIMIT,
            window_seconds=TRANSCRIBE_RATE_WINDOW_SECONDS,
        )
        if not allowed:
            return jsonify({
                'error': (
                    'Limite de transcrições atingido (15 em 10 minutos). '
                    'Aguarde alguns instantes e tente novamente.'
                )
            }), 429

        try:
            text = transcribe_audio(
                raw_bytes,
                normalized_mime,
                context_hint=request.form.get('context_hint'),
            )
        except TranscriptionConfigError as exc:
            return jsonify({'error': str(exc)}), 503
        except TranscriptionUpstreamError as exc:
            return jsonify({'error': str(exc)}), 502
        except AudioValidationError as exc:
            return jsonify({'error': exc.message}), exc.status_code

        return jsonify({'text': text}), 200

    def _serialize_astrologer_audio(audio_row):
        return {
            'id': audio_row['id'],
            'scope': audio_row['scope'],
            'field_key': audio_row['field_key'],
            'duration_seconds': audio_row['duration_seconds'],
            'mime_type': audio_row['mime_type'],
            'stream_url': f"/api/mapas/{audio_row['chart_id']}/audios/{audio_row['id']}",
            'delete_url': f"/api/mapas/{audio_row['chart_id']}/audios/{audio_row['id']}/excluir",
            'transcribe_url': f"/api/mapas/{audio_row['chart_id']}/audios/{audio_row['id']}/transcrever",
        }

    def _audio_map_for_scope(chart_id, scope):
        rows = store.list_audio_notes(chart_id, scopes=(scope,))
        return {
            row['field_key']: _serialize_astrologer_audio(row)
            for row in rows
        }

    @app.post('/api/mapas/<int:chart_id>/audios')
    def api_upload_audio_note(chart_id):
        try:
            store.get_chart(chart_id)
        except KeyError:
            abort(404)

        audio_file = request.files.get('audio')
        raw_bytes = audio_file.read() if audio_file else b''
        mime_type = (
            (audio_file.mimetype or audio_file.content_type or '')
            if audio_file
            else ''
        )
        try:
            scope, field_key = validate_audio_scope_and_key(
                request.form.get('scope'),
                request.form.get('field_key'),
            )
            normalized_mime, duration_seconds = validate_audio_upload(
                raw_bytes,
                mime_type,
                request.form.get('duration_seconds'),
            )
            final_bytes, final_mime, final_ext = transcode_to_mp3(
                raw_bytes,
                normalized_mime,
            )
        except AudioValidationError as exc:
            return jsonify({'error': exc.message}), exc.status_code

        file_name = save_audio_file(root, final_bytes, final_ext)
        try:
            saved_row, old_file_name = store.upsert_audio_note(
                chart_id,
                scope,
                field_key,
                file_name=file_name,
                mime_type=final_mime,
                duration_seconds=duration_seconds,
                size_bytes=len(final_bytes),
            )
        except Exception:
            remove_audio_file(root, file_name)
            raise

        if old_file_name and old_file_name != file_name:
            remove_audio_file(root, old_file_name)

        return jsonify(_serialize_astrologer_audio(saved_row)), 200

    @app.route('/api/mapas/<int:chart_id>/audios/<int:audio_id>', methods=['GET', 'HEAD'])
    def api_stream_audio_note(chart_id, audio_id):
        audio = store.get_audio_note(audio_id)
        if audio is None or audio['chart_id'] != chart_id:
            abort(404)
        try:
            path = resolve_audio_path(root, audio['file_name'])
        except AudioValidationError:
            abort(404)
        if not path.is_file():
            abort(404)
        return send_file(
            path,
            mimetype=audio['mime_type'],
            conditional=True,
        )

    @app.post('/api/mapas/<int:chart_id>/audios/<int:audio_id>/excluir')
    def api_delete_audio_note(chart_id, audio_id):
        deleted_file = store.delete_audio_note(chart_id, audio_id)
        if deleted_file is None:
            abort(404)
        remove_audio_file(root, deleted_file)
        return jsonify({'ok': True}), 200

    @app.post('/api/mapas/<int:chart_id>/audios/<int:audio_id>/transcrever')
    def api_transcribe_saved_audio_note(chart_id, audio_id):
        audio = store.get_audio_note(audio_id)
        if audio is None or audio['chart_id'] != chart_id:
            abort(404)
        try:
            path = resolve_audio_path(root, audio['file_name'])
        except AudioValidationError:
            abort(404)
        if not path.is_file():
            abort(404)

        if not get_gemini_api_key():
            return jsonify({
                'error': (
                    'A transcrição por voz não está configurada no servidor '
                    '(PORTAL_GEMINI_API_KEY ausente).'
                )
            }), 503

        allowed = store.check_and_record_transcription_event(
            g.user['id'],
            limit=TRANSCRIBE_RATE_LIMIT,
            window_seconds=TRANSCRIBE_RATE_WINDOW_SECONDS,
        )
        if not allowed:
            return jsonify({
                'error': (
                    'Limite de transcrições atingido (15 em 10 minutos). '
                    'Aguarde alguns instantes e tente novamente.'
                )
            }), 429

        raw_bytes = path.read_bytes()
        try:
            text = transcribe_audio(
                raw_bytes,
                audio['mime_type'],
                context_hint=request.form.get('context_hint'),
            )
        except TranscriptionConfigError as exc:
            return jsonify({'error': str(exc)}), 503
        except TranscriptionUpstreamError as exc:
            return jsonify({'error': str(exc)}), 502
        except AudioValidationError as exc:
            return jsonify({'error': exc.message}), exc.status_code

        return jsonify({'text': text}), 200

    def _serialize_client_audio(audio_row, url_prefix):
        return {
            'id': audio_row['id'],
            'scope': audio_row['scope'],
            'field_key': audio_row['field_key'],
            'duration_seconds': audio_row['duration_seconds'],
            'duration_label': format_duration_label(audio_row['duration_seconds']),
            'mime_type': audio_row['mime_type'],
            'stream_url': f"{url_prefix}/{audio_row['id']}",
        }

    def _visible_astrocartography_audio_keys(draft_data, scope):
        relocated_ids = list(dict.fromkeys((draft_data or {}).get('relocated_location_ids') or []))
        if scope == 'astrocartography':
            return {'general_notes'} | {f'city:{loc_id}' for loc_id in relocated_ids}
        if scope == 'astrocartography_transits':
            rt_state = normalize_relocated_transits(
                (draft_data or {}).get('relocated_transits'),
                relocated_ids=relocated_ids,
            )
            cities_map = rt_state.get('cities') or {}
            return {
                f'city:{loc_id}'
                for loc_id in relocated_ids
                if (cities_map.get(loc_id) or {}).get('include_in_client')
            }
        return set()

    def _visible_transit_audio_keys(draft_data):
        pinned_ids = [
            str(tid).strip()
            for tid in ((draft_data or {}).get('pinned_ids') or [])
            if str(tid).strip()
        ]
        return {'general_message'} | {f'transit:{tid}' for tid in pinned_ids}

    def _client_audio_map(chart_id, scope, visible_keys, url_prefix):
        rows = store.list_audio_notes(chart_id, scopes=(scope,))
        return {
            row['field_key']: _serialize_client_audio(row, url_prefix)
            for row in rows
            if row['field_key'] in visible_keys
        }

    def _serve_audio_row(audio):
        try:
            path = resolve_audio_path(root, audio['file_name'])
        except AudioValidationError:
            abort(404)
        if not path.is_file():
            abort(404)
        return send_file(
            path,
            mimetype=audio['mime_type'],
            conditional=True,
        )

    @app.route('/cliente/astrocartografia/<token>/audios/<int:audio_id>', methods=['GET', 'HEAD'])
    def client_astrocartography_audio(token, audio_id):
        share, draft, _, _ = _load_client_share(token)
        audio = store.get_audio_note(audio_id)
        if audio is None or audio['chart_id'] != share['chart_id']:
            abort(404)
        if audio['scope'] not in ('astrocartography', 'astrocartography_transits'):
            abort(404)
        visible_keys = _visible_astrocartography_audio_keys(draft['data'], audio['scope'])
        if audio['field_key'] not in visible_keys:
            abort(404)
        return _serve_audio_row(audio)

    @app.route('/cliente/transitos/<token>/audios/<int:audio_id>', methods=['GET', 'HEAD'])
    def client_transits_audio(token, audio_id):
        share, _, _, draft = _load_transit_share(token)
        audio = store.get_audio_note(audio_id)
        if audio is None or audio['chart_id'] != share['chart_id']:
            abort(404)
        if audio['scope'] != 'transits':
            abort(404)
        visible_keys = _visible_transit_audio_keys(draft['data'])
        if audio['field_key'] not in visible_keys:
            abort(404)
        return _serve_audio_row(audio)

    def _serialize_delivery_row(row):
        channel = row.get('channel') or 'email'
        status = row.get('status') or 'sent'
        return {
            'id': row['id'],
            'channel': channel,
            'channel_label': DELIVERY_CHANNEL_LABELS.get(channel, channel),
            'status': status,
            'status_label': DELIVERY_STATUS_LABELS.get(status, status),
            'recipient_email': row.get('recipient_email') or '',
            'error_message': row.get('error_message') or '',
            'created_at': row.get('created_at') or '',
        }

    def _build_default_natal_revision_data(chart, appointment):
        gender = appointment.get('gender', 'female')
        default_elements = default_elements_notes(chart['points'])
        default_comments = {
            key: default_point_comment(key, chart['points'][key]['sign'], gender=gender)
            for key in ('ascendant', 'sun', 'moon')
            if chart['points'].get(key) and chart['points'][key].get('sign')
        }
        question_text = appointment.get('question', '')
        return {
            'elements': default_elements,
            'comments': [
                {'title': label, 'text': default_comments.get(key, '')}
                for key, _, label in POINT_LABELS
                if key in ('ascendant', 'sun', 'moon') and chart['points'].get(key)
            ],
            'tikun': '',
            'question': question_text,
            'answer': '',
            'questions': [
                {'question': question_text, 'answer': ''},
            ],
        }

    def _ensure_delivery_resources(
        saved,
        appointment,
        *,
        include_natal_pdf=False,
        include_astro_map=False,
        include_astro_pdf=False,
        include_transits=False,
    ):
        chart_id = saved['id']
        appointment_id = saved['appointment_id']
        chart = saved['data']

        if include_natal_pdf and not store.list_exports(appointment_id):
            latest_rev = store.latest_revision(chart_id)
            if latest_rev is None:
                default_data = _build_default_natal_revision_data(chart, appointment)
                rev_id, _ = store.save_revision(chart_id, default_data, 0)
                latest_rev = store.get_revision(rev_id)
            brand_for_pdf = _resolve_appointment_branding(
                appointment_id,
                include_logo_data_uri=True,
            )
            pdf_bytes = export_revision(
                chart,
                appointment,
                latest_rev['data'],
                brand=brand_for_pdf,
            )
            store.save_export(latest_rev['id'], '1', pdf_bytes)

        if include_astro_map or include_astro_pdf:
            latest_draft = store.latest_astrocartography_draft(chart_id)
            if latest_draft is None:
                default_astro = {
                    'method': 'in_mundo',
                    'region': DEFAULT_REGION,
                    'regions': [],
                    'bodies': list(DEFAULT_BODIES),
                    'radius_km': DEFAULT_RADIUS_KM,
                    'country': '',
                    'relocated_location_ids': [],
                    'curated_cities': [],
                    'notes': '',
                }
                draft_id = store.save_astrocartography_draft(chart_id, default_astro)
                latest_draft = store.get_astrocartography_draft(draft_id)
            if include_astro_map and not store.get_latest_astrocartography_share_for_appointment(
                appointment_id
            ):
                store.upsert_astrocartography_share(chart_id, latest_draft['id'])
            if include_astro_pdf and not store.list_astrocartography_exports(appointment_id):
                share = store.get_latest_astrocartography_share_for_appointment(
                    appointment_id
                )
                client_share_url = (
                    url_for('client_astrocartography', token=share['token'], _external=True)
                    if share
                    else None
                )
                brand_for_pdf = _resolve_appointment_branding(
                    appointment_id,
                    include_logo_data_uri=True,
                )
                astro_pdf = export_astrocartography_pdf(
                    chart,
                    appointment,
                    latest_draft['data'],
                    root / 'maps',
                    root / 'catalog.sqlite',
                    root / 'ephe',
                    client_share_url=client_share_url,
                    brand=brand_for_pdf,
                )
                store.save_astrocartography_export(latest_draft['id'], '2', astro_pdf)

        if include_transits and not store.get_latest_transit_share_for_appointment(
            appointment_id
        ):
            latest_transit = store.latest_transit_draft(chart_id)
            if latest_transit is None:
                transit_draft_id = store.save_transit_draft(
                    chart_id,
                    {
                        'reference_date': datetime.now().strftime('%Y-%m-%d'),
                        'pinned_ids': [],
                        'pdf_ids': [],
                        'notes': {},
                        'general_message': '',
                    },
                )
            else:
                transit_draft_id = latest_transit['id']
            store.upsert_transit_share(chart_id, transit_draft_id)

    @app.get('/api/mapas/<int:chart_id>/entrega')
    def api_delivery_hub_state(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)

        appointment_id = saved['appointment_id']
        chart = saved['data']
        is_uncertain = bool(chart.get('uncertainty'))
        hub = store.get_client_delivery_hub_for_appointment(appointment_id)
        natal_exports = store.list_exports(appointment_id)
        astro_exports = store.list_astrocartography_exports(appointment_id)
        astro_share = store.get_latest_astrocartography_share_for_appointment(
            appointment_id
        )
        transit_share = store.get_latest_transit_share_for_appointment(
            appointment_id
        )
        deliveries = [
            _serialize_delivery_row(row)
            for row in store.list_email_deliveries(appointment_id, limit=10)
        ]
        base_url = request.url_root.rstrip('/')
        hub_url = f"{base_url}/cliente/entrega/{hub['token']}" if hub else ''

        return jsonify({
            'ok': True,
            'chart_id': chart_id,
            'appointment_id': appointment_id,
            'client_name': appointment.get('name', ''),
            'uncertainty': is_uncertain,
            'contact': {
                'client_email': appointment.get('client_email', ''),
                'client_whatsapp': appointment.get('client_whatsapp', ''),
            },
            'hub': {
                'exists': hub is not None,
                'token': hub['token'] if hub else '',
                'hub_url': hub_url,
                'include_natal_pdf': hub['include_natal_pdf'] if hub else True,
                'include_astro_map': (
                    (hub['include_astro_map'] and not is_uncertain)
                    if hub
                    else (not is_uncertain)
                ),
                'include_astro_pdf': (
                    (hub['include_astro_pdf'] and not is_uncertain)
                    if hub
                    else (not is_uncertain)
                ),
                'include_transits': hub['include_transits'] if hub else True,
                'personal_note': hub['personal_note'] if hub else '',
            },
            'items': {
                'natal_pdf': {
                    'ready': bool(natal_exports),
                    'available': True,
                },
                'astro_map': {
                    'ready': bool(astro_share),
                    'available': not is_uncertain,
                },
                'astro_pdf': {
                    'ready': bool(astro_exports),
                    'available': not is_uncertain,
                },
                'transits': {
                    'ready': bool(transit_share),
                    'available': True,
                },
            },
            'deliveries': deliveries,
            'email_configured': resolved_email_provider.is_configured,
        })

    @app.post('/api/mapas/<int:chart_id>/entrega/enviar')
    def api_delivery_hub_send(chart_id):
        try:
            saved = store.get_chart(chart_id)
            appointment = store.get_appointment(saved['appointment_id'])
        except KeyError:
            abort(404)

        appointment_id = saved['appointment_id']
        chart = saved['data']
        is_uncertain = bool(chart.get('uncertainty'))

        def _form_bool(name):
            raw = (request.form.get(name) or '').strip().lower()
            return raw in ('1', 'true', 'yes', 'on')

        try:
            validated = validate_delivery_request(
                channel=request.form.get('channel', ''),
                client_email=request.form.get('client_email', ''),
                client_whatsapp=request.form.get('client_whatsapp', ''),
                include_natal_pdf=_form_bool('include_natal_pdf'),
                include_astro_map=_form_bool('include_astro_map'),
                include_astro_pdf=_form_bool('include_astro_pdf'),
                include_transits=_form_bool('include_transits'),
                chart_uncertainty=is_uncertain,
            )
        except ValueError as exc:
            return jsonify({'ok': False, 'error': str(exc)}), 400

        try:
            _ensure_delivery_resources(
                saved,
                appointment,
                include_natal_pdf=validated['include_natal_pdf'],
                include_astro_map=validated['include_astro_map'],
                include_astro_pdf=validated['include_astro_pdf'],
                include_transits=validated['include_transits'],
            )
        except (ValueError, PageLimitError, EphemerisError, FileNotFoundError) as exc:
            return (
                jsonify({
                    'ok': False,
                    'error': f'Não foi possível gerar o material automaticamente: {exc}',
                }),
                400,
            )

        updated_appointment = store.update_appointment_contact(
            appointment_id,
            client_email=validated['client_email'],
            client_whatsapp=validated['client_whatsapp'],
        )
        personal_note = (request.form.get('personal_note') or '').strip()[:1200]
        hub = store.upsert_client_delivery_hub(
            appointment_id,
            include_natal_pdf=validated['include_natal_pdf'],
            include_astro_map=validated['include_astro_map'],
            include_astro_pdf=validated['include_astro_pdf'],
            include_transits=validated['include_transits'],
            personal_note=personal_note,
        )

        base_url = request.url_root.rstrip('/')
        hub_url = f"{base_url}/cliente/entrega/{hub['token']}"
        brand = _resolve_appointment_branding(appointment_id)
        items = selected_item_labels(
            include_natal_pdf=validated['include_natal_pdf'],
            include_astro_map=validated['include_astro_map'],
            include_astro_pdf=validated['include_astro_pdf'],
            include_transits=validated['include_transits'],
        )
        channel = validated['channel']

        whatsapp_url = ''
        if channel in ('whatsapp', 'both'):
            wa_message = build_whatsapp_message(
                client_name=updated_appointment.get('name', ''),
                hub_url=hub_url,
                brand_name=brand.brand_name,
                astrologer_name=brand.astrologer_name,
                items=items,
                personal_note=hub['personal_note'],
            )
            whatsapp_url = build_whatsapp_url(
                validated['whatsapp_digits'],
                wa_message,
            )

        email_sent = False
        email_error = ''
        provider_name = 'whatsapp'
        provider_message_id = ''
        subject = f'Sua Central de Entrega está pronta · {brand.brand_name}'
        delivery_status = 'sent'
        http_status = 200

        if channel in ('email', 'both'):
            html_body = render_template(
                'emails/delivery_hub.html',
                brand=brand,
                subject=subject,
                client_name=updated_appointment.get('name', ''),
                hub_url=hub_url,
                items=items,
                personal_note=hub['personal_note'],
            )
            alt_lines = [
                f"Olá, {updated_appointment.get('name', '')},",
                '',
                f'Seu estudo preparado por {brand.astrologer_name} está disponível na sua Central de Entrega:',
                hub_url,
            ]
            if items:
                alt_lines.append('')
                alt_lines.append('Materiais disponíveis:')
                for item in items:
                    alt_lines.append(f'- {item}')
            if hub['personal_note']:
                alt_lines.extend(['', f'Mensagem de {brand.astrologer_name}:', hub['personal_note']])
            alt_lines.extend(['', f'{brand.astrologer_name} · {brand.brand_name}'])
            alt_body = '\n'.join(alt_lines)

            result = resolved_email_provider.send_transactional(
                to_email=validated['client_email'],
                to_name=updated_appointment.get('name', ''),
                subject=subject,
                html_body=html_body,
                alt_body=alt_body,
                sender_name=brand.brand_name,
                reply_to=brand.contact_email,
            )
            provider_name = result.provider
            provider_message_id = result.message_id
            if result.ok:
                email_sent = True
                delivery_status = 'sent'
                http_status = 200
            else:
                email_sent = False
                email_error = result.error
                if channel == 'both':
                    delivery_status = 'partial'
                    http_status = 200
                else:
                    delivery_status = 'failed'
                    http_status = 502

        delivery_row = store.record_email_delivery(
            appointment_id=appointment_id,
            owner_user_id=g.user['id'],
            recipient_email=validated['client_email'] or validated['whatsapp_digits'],
            template_key='delivery_hub',
            subject=subject,
            provider=provider_name,
            status=delivery_status,
            provider_message_id=provider_message_id,
            error_message=email_error,
            channel=channel,
        )

        return (
            jsonify({
                'ok': http_status == 200,
                'hub_url': hub_url,
                'email_sent': email_sent,
                'email_error': email_error,
                'whatsapp_url': whatsapp_url,
                'delivery': _serialize_delivery_row(delivery_row),
            }),
            http_status,
        )

    def _load_delivery_hub(token):
        try:
            hub = store.get_client_delivery_hub_by_token(token)
            appointment = store.get_appointment(hub['appointment_id'])
        except KeyError:
            abort(404)
        latest_chart = store.latest_chart_for_appointment(hub['appointment_id'])
        if latest_chart is None:
            abort(404)
        return hub, appointment, latest_chart

    @app.get('/cliente/entrega/<token>')
    def client_delivery_hub(token):
        hub, appointment, latest_chart = _load_delivery_hub(token)
        client_brand = _resolve_appointment_branding(hub['appointment_id'])
        natal_exports = store.list_exports(hub['appointment_id'])
        astro_exports = store.list_astrocartography_exports(hub['appointment_id'])
        astro_share = store.get_latest_astrocartography_share_for_appointment(
            hub['appointment_id']
        )
        transit_share = store.get_latest_transit_share_for_appointment(
            hub['appointment_id']
        )
        cards = build_hub_public_items(
            hub,
            token=token,
            chart=latest_chart['data'],
            natal_export=natal_exports[0] if natal_exports else None,
            astro_share=astro_share,
            astro_export=astro_exports[0] if astro_exports else None,
            transit_share=transit_share,
        )
        return render_template(
            'client_delivery_hub.html',
            brand=client_brand,
            appointment=appointment,
            hub=hub,
            cards=cards,
            first_name=extract_first_name(appointment.get('name')),
        )

    @app.get('/cliente/entrega/<token>/pdf/natal')
    def client_delivery_hub_natal_pdf(token):
        hub, appointment, _ = _load_delivery_hub(token)
        if not hub['include_natal_pdf']:
            abort(404)
        exports = store.list_exports(hub['appointment_id'])
        if not exports:
            abort(404)
        exported = store.get_export(exports[0]['id'])
        filename = _pdf_filename(
            appointment.get('name'),
            'mapaastral',
            exported['id'],
        )
        return send_file(
            BytesIO(exported['pdf']),
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename,
        )

    @app.get('/cliente/entrega/<token>/pdf/astrocartografia')
    def client_delivery_hub_astro_pdf(token):
        hub, appointment, latest_chart = _load_delivery_hub(token)
        if not hub['include_astro_pdf'] or latest_chart['data'].get('uncertainty'):
            abort(404)
        exports = store.list_astrocartography_exports(hub['appointment_id'])
        if not exports:
            abort(404)
        exported = store.get_astrocartography_export(exports[0]['id'])
        filename = _pdf_filename(
            appointment.get('name'),
            'astrocartografia',
            exported['id'],
        )
        return send_file(
            BytesIO(exported['pdf']),
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename,
        )

    return app


if __name__ == '__main__':
    import logging
    logging.getLogger('werkzeug').disabled = True
    lan_enabled = _env_flag('PORTAL_LAN_ACCESS', default=False)
    auto_reload = _env_flag('PORTAL_AUTO_RELOAD', default=True)
    repo_root = Path(__file__).resolve().parent.parent
    extra_watch_files = [
        str(path)
        for path in sorted(repo_root.glob('*.json'))
    ]
    create_app().run(
        host='0.0.0.0' if lan_enabled else '127.0.0.1',
        port=8765,
        debug=False,
        use_debugger=False,
        use_reloader=auto_reload,
        extra_files=extra_watch_files,
    )
