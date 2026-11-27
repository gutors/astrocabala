"""Conversão civil que detecta horas inexistentes e repetidas."""

from datetime import datetime, time, timedelta, timezone
from importlib import metadata, resources
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def pinned_zone(zone_name):
    """Abre a versão empacotada de tzdata, sem depender do sistema operacional."""
    if not zone_name or any(part in ("", ".", "..") for part in zone_name.split("/")) or "\\" in zone_name:
        raise ZoneInfoNotFoundError(zone_name)
    try:
        source = resources.files("tzdata.zoneinfo").joinpath(*zone_name.split("/"))
        with source.open("rb") as zone_file:
            return ZoneInfo.from_file(zone_file, key=zone_name)
    except (FileNotFoundError, IsADirectoryError, ModuleNotFoundError) as exc:
        raise ZoneInfoNotFoundError(zone_name) from exc


def timezone_data_version():
    return metadata.version("tzdata")


def utc_candidates(local_time, zone_name):
    if local_time.tzinfo is not None:
        raise ValueError("Informe uma data e hora local sem fuso")
    zone = pinned_zone(zone_name)
    candidates = set()
    for fold in (0, 1):
        candidate = local_time.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if candidate.astimezone(zone).replace(tzinfo=None) == local_time:
            candidates.add(candidate)
    return sorted(candidates)


def resolve_window(start, end, zone_name, *, selected_start=None, selected_end=None):
    """Converte uma faixa civil inclusiva, exigindo escolha para limites repetidos."""
    if start.tzinfo is not None or end.tzinfo is not None or start > end:
        raise ValueError('Informe limites locais válidos, em ordem e sem fuso')

    def resolve(value, selected):
        options = utc_candidates(value, zone_name)
        if not options:
            raise ValueError('Um limite da faixa não existiu no horário local')
        if selected is None:
            if len(options) > 1:
                raise ValueError('Um limite da faixa é ambíguo: ' + ' ou '.join(x.isoformat() for x in options))
            return options[0]
        if selected.tzinfo is None or selected.astimezone(timezone.utc) not in options:
            raise ValueError('A opção UTC não corresponde ao limite informado')
        return selected.astimezone(timezone.utc)

    first, last = resolve(start, selected_start), resolve(end, selected_end)
    if first > last:
        raise ValueError('Os limites UTC ficaram fora de ordem')
    return first, last


def civil_day_window(day, zone_name):
    """Retorna o início inclusivo e o fim exclusivo do dia civil real."""
    if isinstance(day, datetime):
        raise ValueError('Informe somente a data')
    beginning = datetime.combine(day, time.min)

    def first_valid(start):
        for second in range(86401):
            candidate = start + timedelta(seconds=second)
            options = utc_candidates(candidate, zone_name)
            if options:
                return candidate, options[0]
        raise ValueError('Não foi encontrado um início de dia civil válido')

    local_start, first = first_valid(beginning)
    if local_start.date() != day:
        raise ValueError('Essa data civil não existiu nesse fuso')
    _, after = first_valid(beginning + timedelta(days=1))
    if after <= first:
        raise ValueError('Não foi possível definir o dia civil nesse fuso')
    return first, after


def offset_segments(start_utc, end_utc, zone_name):
    """Lista trechos contíguos de offset em [início, fim), com limites em segundos."""
    if start_utc.utcoffset() is None or end_utc.utcoffset() is None or start_utc >= end_utc:
        raise ValueError('Informe uma janela UTC não vazia')
    start_utc, end_utc = start_utc.astimezone(timezone.utc), end_utc.astimezone(timezone.utc)
    zone = pinned_zone(zone_name)
    def offset(value):
        return int(value.astimezone(zone).utcoffset().total_seconds())
    result, segment_start, cursor = [], start_utc, start_utc
    current = offset(cursor)
    while cursor < end_utc:
        probe = min(cursor + timedelta(minutes=1), end_utc - timedelta(microseconds=1))
        if probe <= cursor:
            break
        changed = offset(probe)
        if changed != current:
            low, high = cursor, probe
            while (high - low).total_seconds() > 0.000001:
                middle = low + (high - low) / 2
                if offset(middle) == current:
                    low = middle
                else:
                    high = middle
            result.append({'start_utc': segment_start, 'end_utc': high, 'offset_seconds': current})
            segment_start, current = high, changed
        cursor = probe
    result.append({'start_utc': segment_start, 'end_utc': end_utc, 'offset_seconds': current})
    return result


def validate_corrections(segments, start, end):
    """Exige fontes e cobertura contígua integral para correções históricas."""
    cursor = start
    if start >= end or not segments:
        raise ValueError('Correções precisam cobrir uma faixa não vazia')
    for item in segments:
        offset = item.get('offset_seconds')
        if (item.get('start') != cursor or item.get('end') is None or item['end'] <= cursor
                or item['end'] > end or not isinstance(offset, int) or isinstance(offset, bool)
                or abs(offset) >= 86400 or not str(item.get('source', '')).strip()):
            raise ValueError('Cada trecho corrigido precisa de limites contíguos, offset e fonte')
        cursor = item['end']
    if cursor != end:
        raise ValueError('A fonte informada não cobre toda a faixa de nascimento')
    return segments
