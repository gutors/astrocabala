"""Faixa natal: conserva incerteza em vez de escolher um horário presumido."""

from datetime import timedelta, timezone
from copy import deepcopy

from portal.domain import SIGNS
from portal.natal import EphemerisError, calculate_instant

# Limite conservador para os astros geocêntricos usados; se observado maior, interromper.
MAX_BODY_SPEED = 40.0  # graus por dia
STEP_SECONDS = 60
MIN_REFINEMENT_SECONDS = 0.25
MAX_REFINEMENTS_PER_POINT = 512


def _refine_body_intervals(name, sample_windows, sample_at):
    """Refina apenas intervalos cuja borda ainda é possível sob o limite adotado.

    O limite contínuo é uma hipótese; se a resolução ou o orçamento terminar,
    mantemos os dois signos possíveis, sem inferir que houve uma passagem.
    """
    values = []
    uncertain = set()
    budget = MAX_REFINEMENTS_PER_POINT
    collected = {}

    def explore(start, first, end, last):
        nonlocal budget
        if abs(first['speed']) > MAX_BODY_SPEED or abs(last['speed']) > MAX_BODY_SPEED:
            raise EphemerisError(f'A velocidade de {name} excedeu o limite para avaliar a faixa')
        collected[start] = first
        collected[end] = last
        if first['sign'] != last['sign']:
            return
        left = first['longitude'] % 30
        right = last['longitude'] % 30
        travel = MAX_BODY_SPEED * (end - start).total_seconds() / 86400
        lower, upper = left + right <= travel, 60 - left - right <= travel
        if not (lower or upper):
            return
        if (end - start).total_seconds() <= MIN_REFINEMENT_SECONDS or budget == 0:
            index = int(first['longitude'] // 30) % 12
            if lower:
                uncertain.add(SIGNS[(index - 1) % 12])
            if upper:
                uncertain.add(SIGNS[(index + 1) % 12])
            return
        middle = start + (end - start) / 2
        midpoint = sample_at(middle)['points'][name]
        if midpoint is None:
            raise EphemerisError(f'{name} indisponível durante a avaliação da faixa')
        budget -= 1
        explore(start, first, middle, midpoint)
        explore(middle, midpoint, end, last)

    for window in sample_windows:
        collected = {}
        if len(window) == 1:
            collected[window[0][0]] = window[0][1]['points'][name]
        for (start, first), (end, last) in zip(window, window[1:]):
            explore(start, first['points'][name], end, last['points'][name])
        values.extend(collected[instant] for instant in sorted(collected))
    return values, uncertain


def calculate_window(start, end, latitude, longitude, ephemeris_path, *, unknown=False, additional_windows=()):
    windows = [(start, end), *additional_windows]
    if any(a.utcoffset() is None or b.utcoffset() is None or a >= b for a, b in windows):
        raise ValueError('Cada faixa UTC precisa ter início anterior ao fim')
    windows = [(a.astimezone(timezone.utc), b.astimezone(timezone.utc)) for a, b in windows]
    start, end = min(a for a, _ in windows), max(b for _, b in windows)
    samples = []
    sample_windows = []
    cache = {}

    def sample_at(instant):
        if instant not in cache:
            cache[instant] = calculate_instant(instant, latitude, longitude, ephemeris_path)
        return cache[instant]

    for window_start, window_end in windows:
        window_samples = []
        cursor = window_start
        while cursor < window_end:
            window_samples.append((cursor, sample_at(cursor)))
            cursor += timedelta(seconds=STEP_SECONDS)
        last = window_end - timedelta(microseconds=1)
        if not window_samples or window_samples[-1][0] != last:
            window_samples.append((last, sample_at(last)))
        sample_windows.append(window_samples)
        samples.extend(sample for _, sample in window_samples)
    first = deepcopy(samples[0])
    points = {}
    for name in first['points']:
        if unknown and name in ('ascendant', 'midheaven'):
            points[name] = None
            continue
        values = [sample['points'][name] for sample in samples]
        if any(value is None for value in values):
            points[name] = None
            continue
        angles = name in ('ascendant', 'midheaven')
        if not angles and any(abs(value['speed']) > MAX_BODY_SPEED for value in values):
            raise EphemerisError(f'A velocidade de {name} excedeu o limite para avaliar a faixa')
        additional_signs = set()
        if not angles:
            values, additional_signs = _refine_body_intervals(name, sample_windows, sample_at)
        positions = [value['longitude'] for value in values]
        unwrapped = [positions[0]]
        for value in positions[1:]:
            unwrapped.append(unwrapped[-1] + ((value - unwrapped[-1] + 180) % 360 - 180))
        possible = {value['sign'] for value in values} | additional_signs
        if angles:
            # Ângulos podem avançar depressa; uma margem baseada na velocidade evita
            # confirmar perto da borda sem assumir que são astros geocêntricos.
            margin = max(3.0, max(abs(value['speed']) for value in values) * STEP_SECONDS * 2 / 86400)
            if margin >= 30:
                possible.update(SIGNS)
            for position in positions:
                within = position % 30
                index = int(position // 30) % 12
                if within < margin:
                    possible.add(SIGNS[(index - 1) % 12])
                if 30 - within < margin:
                    possible.add(SIGNS[(index + 1) % 12])
        # A amostragem não garante detectar todas as mudanças do nodo verdadeiro.
        # O nodo oposto depende da mesma posição e também não pode ser confirmado.
        sign = next(iter(possible)) if len(possible) == 1 and name not in ('north_node', 'south_node') else None
        points[name] = {'longitude': None, 'sign': sign, 'possible_signs': [s for s in SIGNS if s in possible],
                        'range': {'minimum': min(unwrapped), 'maximum': max(unwrapped), 'sample_seconds': STEP_SECONDS},
                        'retrograde': None}
    aspects = {(a['first'], a['second'], a['type']): a for a in samples[0]['aspects']}
    for sample in samples[1:]:
        keys = {(a['first'], a['second'], a['type']) for a in sample['aspects']}
        aspects = {key: value for key, value in aspects.items() if key in keys}
    files = {item['sha256']: item for sample in cache.values() for item in sample['engine']['files']}
    first['engine']['files'] = list(files.values())
    first.update({'utc': None, 'utc_window': {'start': start.isoformat(), 'end_exclusive': end.isoformat(),
                                              'segments': [{'start': a.isoformat(), 'end_exclusive': b.isoformat()} for a, b in windows]},
                  'points': points, 'houses': None, 'aspects': list(aspects.values()),
                  'house_ranges': None, 'uncertainty': 'unknown' if unknown else 'approximate'})
    if not unknown and all(sample['houses'] for sample in samples):
        ranges = []
        for index in range(12):
            values = [sample['houses'][index] for sample in samples]
            unwrapped = [values[0]]
            for value in values[1:]:
                unwrapped.append(unwrapped[-1] + ((value - unwrapped[-1] + 180) % 360 - 180))
            ranges.append({'minimum': min(unwrapped), 'maximum': max(unwrapped), 'sample_seconds': STEP_SECONDS})
        first['house_ranges'] = ranges
    first['warnings'] = list(dict.fromkeys(w for sample in samples for w in sample['warnings']))
    first['warnings'].append('Faixa amostrada a cada 60 segundos; a hipótese de velocidade máxima de 40°/dia '
                             'não comprova todas as posições entre amostras. Extremos de casas são amostrados.')
    first['warnings'].append('Nodo Norte e Nodo Sul pendentes em horários incertos; os signos e extremos exibidos são amostrados e podem não cobrir todas as posições.')
    return first
