"""Cálculo natal de um instante, sem substituir arquivos Swiss ausentes."""

from datetime import datetime, timezone
from hashlib import sha256
from importlib import metadata
from math import isfinite
from pathlib import Path

from portal.domain import sign_for_longitude

POINTS = ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto", "true_node")
ASPECTS = (("conjunction", 0, 8), ("sextile", 60, 6), ("square", 90, 7), ("trine", 120, 8), ("opposition", 180, 8))


class EphemerisError(Exception):
    pass


def calculate_instant(utc, latitude, longitude, ephemeris_path, *, swiss=None):
    """Retorna posições e casas de um instante UTC; não calcula janelas incertas."""
    if utc.tzinfo is None or utc.utcoffset() is None:
        raise ValueError("O instante deve informar o fuso")
    if not all(isfinite(n) for n in (latitude, longitude)) or not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Coordenadas inválidas")
    if swiss is None:
        import swisseph as swiss
    utc = utc.astimezone(timezone.utc)
    hour = utc.hour + utc.minute / 60 + (utc.second + utc.microsecond / 1_000_000) / 3600
    julian_day = swiss.julday(utc.year, utc.month, utc.day, hour)
    swiss.set_ephe_path(str(ephemeris_path))
    points = {}
    files = {}
    for name in POINTS:
        try:
            values, flags, warning = swiss.calc_ut(julian_day, getattr(swiss, name.upper()), swiss.FLG_SWIEPH | swiss.FLG_SPEED)
        except Exception as exc:
            raise EphemerisError(f"Falha no cálculo de {name}: {exc}") from exc
        if not flags & swiss.FLG_SWIEPH:
            raise EphemerisError(f"Arquivos Swiss indisponíveis para {name}: {warning or 'fonte alternativa detectada'}")
        file_path, start, end, de_number = swiss.get_current_file_data(1 if name == "moon" else 0)
        if file_path and file_path not in files:
            source = Path(file_path)
            if not source.is_file():
                raise EphemerisError(f"Não foi possível registrar a origem de {name}")
            files[file_path] = {"name": source.name, "sha256": sha256(source.read_bytes()).hexdigest(), "start_jd": start, "end_jd": end, "jpl_number": de_number}
        key = "north_node" if name == "true_node" else name
        points[key] = {"longitude": values[0], "sign": sign_for_longitude(values[0]), "retrograde": values[3] < 0, "speed": values[3]}
    north = points["north_node"]
    south_longitude = (north["longitude"] + 180) % 360
    points["south_node"] = {"longitude": south_longitude, "sign": sign_for_longitude(south_longitude), "retrograde": north["retrograde"], "speed": north["speed"]}
    warnings = []
    try:
        cusps, angles, _, angle_speeds = swiss.houses_ex2(julian_day, latitude, longitude, b"P", 0)
        if len(cusps) == 13:
            cusps = cusps[1:]
        if len(cusps) != 12:
            raise ValueError("O motor não retornou 12 cúspides")
        houses = list(cusps)
        for name, value, speed in zip(("ascendant", "midheaven"), angles, angle_speeds):
            points[name] = {"longitude": value, "sign": sign_for_longitude(value), "retrograde": None, "speed": speed}
    except Exception as exc:
        houses = None
        warnings.append(f"Casas Placidus indisponíveis: {exc}")
        points.update({"ascendant": None, "midheaven": None})
    aspect_points = [name for name in points if name not in ("ascendant", "midheaven")]
    aspects = []
    for index, first in enumerate(aspect_points):
        for second in aspect_points[index + 1:]:
            separation = abs((points[first]["longitude"] - points[second]["longitude"] + 180) % 360 - 180)
            for name, angle, orb in ASPECTS:
                if abs(separation - angle) <= orb:
                    aspects.append({"first": first, "second": second, "type": name, "orb": abs(separation - angle)})
                    break
    try:
        binding_version = metadata.version("pysweph")
    except metadata.PackageNotFoundError:
        binding_version = "unknown"
    return {"schema_version": 1, "utc": utc.isoformat(), "coordinates": {"latitude": latitude, "longitude": longitude}, "points": points, "houses": houses, "aspects": aspects, "warnings": warnings, "conventions": {"zodiac": "tropical", "houses": "Placidus", "node": "true", "positions": "geocentric", "aspects_version": 1}, "engine": {"name": "Swiss Ephemeris", "version": swiss.version, "binding": "pysweph", "binding_version": binding_version, "source": "Swiss Ephemeris", "files": list(files.values())}}
