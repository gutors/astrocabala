"""Conversão civil que detecta horas inexistentes e repetidas."""

from datetime import timezone
from zoneinfo import ZoneInfo


def utc_candidates(local_time, zone_name):
    if local_time.tzinfo is not None:
        raise ValueError("Informe uma data e hora local sem fuso")
    zone = ZoneInfo(zone_name)
    candidates = set()
    for fold in (0, 1):
        candidate = local_time.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if candidate.astimezone(zone).replace(tzinfo=None) == local_time:
            candidates.add(candidate)
    return sorted(candidates)
