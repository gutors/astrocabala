"""Regras independentes de interface para a leitura do mapa natal."""

import json
import math
from pathlib import Path

SIGNS = ("aries", "taurus", "gemini", "cancer", "leo", "virgo", "libra", "scorpio", "sagittarius", "capricorn", "aquarius", "pisces")
ELEMENTS = ("Fogo", "Terra", "Ar", "Água")
WEIGHTS = {"sun": 3, "moon": 3, "ascendant": 3, "mercury": 2, "venus": 2, "mars": 2, "jupiter": 1, "saturn": 1, "uranus": 1, "neptune": 1, "pluto": 1, "midheaven": 1, "north_node": 1}


def sign_for_longitude(longitude):
    """Classifica a longitude não arredondada no zodíaco tropical."""
    if not math.isfinite(longitude):
        raise ValueError("Longitude deve ser finita")
    return SIGNS[int((longitude % 360) // 30)]


def element_score(signs):
    """Soma apenas signos confirmados; ausentes ou incertos ficam pendentes."""
    totals = dict.fromkeys(ELEMENTS, 0)
    pending = []
    for point, weight in WEIGHTS.items():
        sign = signs.get(point)
        if sign is None:
            pending.append(point)
        elif sign not in SIGNS:
            raise ValueError(f"Signo inválido para {point}: {sign}")
        else:
            totals[ELEMENTS[SIGNS.index(sign) % 4]] += weight
    confirmed = sum(totals.values())
    return {"totals": totals, "confirmed": confirmed, "maximum": 22, "pending": pending, "partial": bool(pending)}


def tikun_for_sign(sign, dictionary_path=None):
    if sign is None:
        return None
    if sign not in SIGNS:
        raise ValueError(f"Signo inválido: {sign}")
    path = Path(dictionary_path) if dictionary_path else Path(__file__).resolve().parent.parent / "tikun_dictionary.json"
    with path.open(encoding="utf-8") as source:
        entries = json.load(source)["tikunim"]
    matches = [entry for entry in entries if entry["nodes"]["north_node"]["sign"] == sign]
    if len(matches) != 1:
        raise ValueError(f"Dicionário sem entrada única para {sign}")
    return matches[0]
