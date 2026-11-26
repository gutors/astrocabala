"""Conversão civil que detecta horas inexistentes e repetidas."""

from datetime import timezone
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
