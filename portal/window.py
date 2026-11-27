"""Faixa natal: conserva incerteza em vez de escolher um horário presumido."""

from datetime import timedelta, timezone
from copy import deepcopy

from portal.domain import SIGNS
from portal.natal import EphemerisError, calculate_instant

# Limite conservador para os astros geocêntricos usados; se observado maior, interromper.
MAX_BODY_SPEED = 40.0  # graus por dia
STEP_SECONDS = 60


def calculate_window(start, end, latitude, longitude, ephemeris_path, *, unknown=False, additional_windows=()):
    windows = [(start, end), *additional_windows]
    if any(a.utcoffset() is None or b.utcoffset() is None or a >= b for a, b in windows):
        raise ValueError('Cada faixa UTC precisa ter início anterior ao fim')
    windows = [(a.astimezone(timezone.utc), b.astimezone(timezone.utc)) for a, b in windows]
    start, end = min(a for a, _ in windows), max(b for _, b in windows)
    samples = []
    for window_start, window_end in windows:
        cursor = window_start
        while cursor < window_end:
            samples.append(calculate_instant(cursor, latitude, longitude, ephemeris_path))
            cursor += timedelta(seconds=STEP_SECONDS)
        samples.append(calculate_instant(window_end - timedelta(microseconds=1), latitude, longitude, ephemeris_path))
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
        positions = [value['longitude'] for value in values]
        unwrapped = [positions[0]]
        for value in positions[1:]:
            unwrapped.append(unwrapped[-1] + ((value - unwrapped[-1] + 180) % 360 - 180))
        possible = {value['sign'] for value in values}
        if not angles:
            # Se uma borda puder ser alcançada entre amostras, o signo adjacente fica pendente.
            # Cada instante entre duas amostras está a no máximo meio passo da
            # amostra mais próxima; os dois extremos de cada janela são incluídos.
            margin = MAX_BODY_SPEED * STEP_SECONDS / (2 * 86400)
            for position in positions:
                within = position % 30
                index = int(position // 30) % 12
                if within < margin:
                    possible.add(SIGNS[(index - 1) % 12])
                if 30 - within < margin:
                    possible.add(SIGNS[(index + 1) % 12])
        else:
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
        sign = next(iter(possible)) if len(possible) == 1 else None
        points[name] = {'longitude': None, 'sign': sign, 'possible_signs': [s for s in SIGNS if s in possible],
                        'range': {'minimum': min(unwrapped), 'maximum': max(unwrapped), 'sample_seconds': STEP_SECONDS},
                        'retrograde': None}
    aspects = {(a['first'], a['second'], a['type']): a for a in samples[0]['aspects']}
    for sample in samples[1:]:
        keys = {(a['first'], a['second'], a['type']) for a in sample['aspects']}
        aspects = {key: value for key, value in aspects.items() if key in keys}
    files = {item['sha256']: item for sample in samples for item in sample['engine']['files']}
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
    return first
