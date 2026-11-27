"""Fluxo de cálculo para nascimento com horário exato."""

from datetime import datetime, time, timedelta, timezone

from portal.civil_time import civil_day_window, offset_segments, resolve_window, timezone_data_version, utc_candidates, validate_corrections
from portal.natal import calculate_instant
from portal.window import calculate_window


def calculate_exact(local_time, location, ephemeris_path, *, selected_utc=None, historical_review=None,
                    known_timezone_disagreement=False):
    if not isinstance(local_time, datetime) or local_time.tzinfo is not None:
        raise ValueError('Informe a data e hora local sem fuso')
    required = ('name', 'region', 'country', 'latitude', 'longitude', 'timezone', 'source', 'source_version')
    if any(location.get(key) is None or location.get(key) == '' for key in required):
        raise ValueError('Localidade incompleta; confirme nome, região, país, coordenadas, fuso e origem')
    candidates = utc_candidates(local_time, location['timezone'])
    review = historical_review or {}
    if review and review.get('kind') not in ('iana', 'correction'):
        raise ValueError('Escolha a confirmação IANA ou uma correção documentada')
    if review.get('kind') == 'correction':
        offset_seconds = review.get('offset_seconds')
        if not isinstance(offset_seconds, int) or isinstance(offset_seconds, bool) or abs(offset_seconds) >= 86400 or not str(review.get('source', '')).strip():
            raise ValueError('A correção histórica precisa de offset válido e fonte documentada')
        selected = local_time.replace(tzinfo=timezone(timedelta(seconds=offset_seconds))).astimezone(timezone.utc)
    else:
        if selected_utc is None:
            if not candidates:
                raise ValueError('Esse horário local não existiu; corrija a hora ou registre uma correção histórica documentada')
            if len(candidates) > 1:
                raise ValueError('Esse horário ocorreu duas vezes. Escolha uma opção UTC: ' + ' ou '.join(item.isoformat() for item in candidates))
            selected = candidates[0]
        else:
            if not isinstance(selected_utc, datetime) or selected_utc.tzinfo is None:
                raise ValueError('Escolha UTC inválida')
            selected = selected_utc.astimezone(timezone.utc)
            if selected not in candidates:
                raise ValueError('A opção UTC não corresponde ao horário informado')
    if review.get('kind') == 'iana' and len(candidates) != 1 and selected_utc is None:
        raise ValueError('Confirme a opção válida para o horário ambíguo')
    requires_review = local_time.year < 1970 or known_timezone_disagreement
    chart = calculate_instant(selected, location['latitude'], location['longitude'], ephemeris_path)
    chart['birth'] = {'local': local_time.isoformat(), 'timezone': location['timezone'],
                      'timezone_rules': {'provider': 'IANA tzdata', 'version': timezone_data_version()},
                      'historical_review_required': requires_review and not bool(review),
                      'historical_review': review or None,
                      'location': {key: location[key] for key in required}}
    if chart['birth']['historical_review_required']:
        chart['warnings'].append('Horário exige conferência histórica antes da exportação')
    return chart


def calculate_range(start, end, location, ephemeris_path, *, unknown=False, selected_start=None, selected_end=None,
                    historical_review=None, known_timezone_disagreement=False):
    required = ('name', 'region', 'country', 'latitude', 'longitude', 'timezone', 'source', 'source_version')
    if any(location.get(key) is None or location.get(key) == '' for key in required):
        raise ValueError('Localidade incompleta; confirme nome, região, país, coordenadas, fuso e origem')
    if start.tzinfo is not None or end.tzinfo is not None or start > end:
        raise ValueError('Informe limites locais válidos e em ordem')
    if unknown and (start.time() != time.min or end != start + timedelta(days=1)):
        raise ValueError('Para hora desconhecida, informe um dia civil completo')
    review = historical_review or {}
    if review and review.get('kind') not in ('iana', 'correction', 'corrections'):
        raise ValueError('Escolha a confirmação IANA ou uma correção documentada')
    if review.get('kind') == 'corrections':
        parts = review.get('segments') or []
        validate_corrections(parts, start, end)
        segments = []
        for index, part in enumerate(parts):
            zone = timezone(timedelta(seconds=part['offset_seconds']))
            a = part['start'].replace(tzinfo=zone).astimezone(timezone.utc)
            b = part['end'].replace(tzinfo=zone).astimezone(timezone.utc)
            if index == len(parts) - 1 and not unknown:
                b += timedelta(microseconds=1)
            segments.append({'start_utc': a, 'end_utc': b, 'offset_seconds': part['offset_seconds'], 'source': part['source']})
        first, after = segments[0]['start_utc'], segments[0]['end_utc']
    elif review.get('kind') == 'correction':
        offset = review.get('offset_seconds')
        if (not isinstance(offset, int) or isinstance(offset, bool) or abs(offset) >= 86400
                or not str(review.get('source', '')).strip() or review.get('covers_window') is not True):
            raise ValueError('A correção precisa de offset, fonte e confirmação de cobertura da faixa inteira')
        zone = timezone(timedelta(seconds=offset))
        first = start.replace(tzinfo=zone).astimezone(timezone.utc)
        after = end.replace(tzinfo=zone).astimezone(timezone.utc) + (timedelta(microseconds=1) if not unknown else timedelta())
        segments = [{'start_utc': first, 'end_utc': after, 'offset_seconds': offset}]
    else:
        if unknown:
            first, after = civil_day_window(start.date(), location['timezone'])
        else:
            first, last = resolve_window(start, end, location['timezone'], selected_start=selected_start, selected_end=selected_end)
            after = last + timedelta(microseconds=1)
        segments = offset_segments(first, after, location['timezone'])
    extra = [(part['start_utc'], part['end_utc']) for part in segments[1:]] if review.get('kind') == 'corrections' else ()
    chart = calculate_window(first, after, location['latitude'], location['longitude'], ephemeris_path, unknown=unknown, additional_windows=extra)
    needs_review = start.year < 1970 or known_timezone_disagreement
    stored_review = review
    if review.get('kind') == 'corrections':
        stored_review = {'kind': 'corrections', 'segments': [{**part, 'start': part['start'].isoformat(), 'end': part['end'].isoformat()} for part in parts]}
    chart['birth'] = {'local': start.isoformat(), 'local_end': end.isoformat(), 'timezone': location['timezone'],
                      'timezone_rules': {'provider': 'IANA tzdata', 'version': timezone_data_version()},
                      'offset_segments': [{**part, 'start_utc': part['start_utc'].isoformat(), 'end_utc': part['end_utc'].isoformat()} for part in segments],
                      'historical_review_required': needs_review and not bool(review), 'historical_review': stored_review or None,
                      'location': {key: location[key] for key in required}}
    if chart['birth']['historical_review_required']:
        chart['warnings'].append('Horário exige conferência histórica antes da exportação')
    return chart
