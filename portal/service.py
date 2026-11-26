"""Fluxo de cálculo para nascimento com horário exato."""

from datetime import datetime, timedelta, timezone

from portal.civil_time import timezone_data_version, utc_candidates
from portal.natal import calculate_instant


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
