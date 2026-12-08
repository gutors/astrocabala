"""Regras independentes de interface para a leitura do mapa natal."""

import json
import math
import re
from pathlib import Path

SIGNS = (
    "aries",
    "taurus",
    "gemini",
    "cancer",
    "leo",
    "virgo",
    "libra",
    "scorpio",
    "sagittarius",
    "capricorn",
    "aquarius",
    "pisces",
)
ELEMENTS = ("Fogo", "Terra", "Ar", "Água")
WEIGHTS = {
    "sun": 3,
    "moon": 3,
    "ascendant": 3,
    "mercury": 2,
    "venus": 2,
    "mars": 2,
    "jupiter": 1,
    "saturn": 1,
    "uranus": 1,
    "neptune": 1,
    "pluto": 1,
    "midheaven": 1,
    "north_node": 1,
}
RETROGRADE_DISCOUNT_POINTS = frozenset({
    "mercury",
    "venus",
    "mars",
    "jupiter",
    "saturn",
    "uranus",
    "neptune",
    "pluto",
})
ELEMENT_LOW_MAX = 2
ELEMENT_HIGH_MIN = 12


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


def elements_dictionary(dictionary_path=None):
    path = (
        Path(dictionary_path)
        if dictionary_path
        else Path(__file__).resolve().parent.parent / "elements_dictionary.json"
    )
    with path.open(encoding="utf-8") as source:
        return json.load(source)["elements"]


def classify_element_level(effective_score):
    if effective_score <= ELEMENT_LOW_MAX:
        return "low"
    if effective_score >= ELEMENT_HIGH_MIN:
        return "high"
    return "balanced"


def element_analysis(points):
    """Calcula pontuação bruta e efetiva por elemento, descontando metade do peso de planetas retrógrados."""
    totals = dict.fromkeys(ELEMENTS, 0)
    effective_raw = dict.fromkeys(ELEMENTS, 0.0)
    retrograde_counts = dict.fromkeys(ELEMENTS, 0)
    contributors = {element: [] for element in ELEMENTS}
    pending = []

    for point, weight in WEIGHTS.items():
        data = points.get(point)
        sign = data.get("sign") if data else None
        if sign is None:
            pending.append(point)
            continue
        if sign not in SIGNS:
            raise ValueError(f"Signo inválido para {point}: {sign}")

        element = ELEMENTS[SIGNS.index(sign) % 4]
        is_retro = bool(data.get("retrograde"))
        discounted = is_retro and point in RETROGRADE_DISCOUNT_POINTS
        effective_weight = weight / 2 if discounted else float(weight)

        totals[element] += weight
        effective_raw[element] += effective_weight
        if discounted:
            retrograde_counts[element] += 1
        contributors[element].append({
            "key": point,
            "sign": sign,
            "weight": weight,
            "effective_weight": effective_weight,
            "retrograde": is_retro,
            "discounted": discounted,
        })

    effective_totals = {
        element: math.floor(effective_raw[element])
        for element in ELEMENTS
    }
    levels = {
        element: classify_element_level(effective_totals[element])
        for element in ELEMENTS
    }
    confirmed = sum(totals.values())
    return {
        "totals": totals,
        "effective_totals": effective_totals,
        "effective_raw": effective_raw,
        "retrograde_counts": retrograde_counts,
        "contributors": contributors,
        "levels": levels,
        "confirmed": confirmed,
        "maximum": 22,
        "pending": pending,
        "partial": bool(pending),
    }


def default_elements_notes(points, dictionary_path=None):
    """Gera o texto inicial editável de recomendações com base em faltas e excessos dos elementos."""
    analysis = element_analysis(points)
    dictionary = elements_dictionary(dictionary_path)
    blocks = []

    for element in ELEMENTS:
        level = analysis["levels"][element]
        if level not in ("low", "high"):
            continue
        entry = dictionary[element]
        section = entry[level]
        label = "Pouca presença (falta)" if level == "low" else "Excesso"
        raw_total = analysis["totals"][element]
        score_note = f"{raw_total} ponto" if raw_total == 1 else f"{raw_total} pontos"
        lines = [
            f"{element} — {label} ({score_note})",
            section["summary"],
            "Recomendações práticas:",
        ]
        for recommendation in section.get("recommendations", []):
            lines.append(f"- {recommendation}")
        blocks.append("\n".join(lines))

    if not blocks:
        blocks.append(
            "Os quatro elementos apresentam distribuição equilibrada no mapa, sem faltas acentuadas "
            "nem excessos marcados."
        )

    if analysis["partial"]:
        blocks.append(
            "Observação: pontuação parcial devido à incerteza no horário de nascimento. "
            "Confirme os pontos pendentes antes de concluir as recomendações."
        )

    return "\n\n".join(blocks)


def point_readings_dictionary(dictionary_path=None):
    path = (
        Path(dictionary_path)
        if dictionary_path
        else Path(__file__).resolve().parent.parent / "point_readings_dictionary.json"
    )
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def apply_gender(text, gender="female"):
    """Resolve marcações de gênero {feminino|masculino} conforme o sexo informado."""
    use_male = str(gender or "").strip().lower() in ("male", "m", "masculino", "homem")
    return re.sub(
        r"\{([^{}|]*)\|([^{}|]*)\}",
        lambda match: match.group(2) if use_male else match.group(1),
        str(text or ""),
    )


def default_point_comment(point_key, sign, *, gender="female", dictionary_path=None):
    """Retorna leitura inicial simples para qualquer planeta ou ponto em um signo confirmado."""
    if not sign or sign not in SIGNS:
        return ""
    data = point_readings_dictionary(dictionary_path)
    template = data.get("readings", {}).get(point_key, {}).get(sign, "")
    return apply_gender(template, gender)


def aspect_readings_dictionary(dictionary_path=None):
    path = (
        Path(dictionary_path)
        if dictionary_path
        else Path(__file__).resolve().parent.parent / "aspect_readings_dictionary.json"
    )
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def default_aspect_comment(first, second, aspect_type, *, gender="female", dictionary_path=None):
    """Retorna interpretação padrão para um aspecto entre dois planetas/pontos."""
    data = aspect_readings_dictionary(dictionary_path)
    pairs = data.get("pairs", {})
    pair = pairs.get(f"{first}__{second}") or pairs.get(f"{second}__{first}")
    if not pair:
        return ""
    opener_template = data.get("aspect_openers", {}).get(aspect_type)
    closer_template = data.get("aspect_closers", {}).get(aspect_type)
    if not opener_template or not closer_template:
        return ""
    point_names = data.get("point_names", {})
    first_name = point_names.get(first, first)
    second_name = point_names.get(second, second)
    opener = opener_template.format(
        first=first_name,
        second=second_name,
        fusion=pair["fusion"],
        harmony=pair["harmony"],
        tension=pair["tension"],
    )
    closer = closer_template.format(advice=pair["advice"])
    return apply_gender(f"{opener} {closer}", gender)


MAX_AUTHORIAL_QUESTIONS = 3


def normalize_questions(revision, *, max_questions=MAX_AUTHORIAL_QUESTIONS):
    """Normaliza perguntas e respostas da leitura autoral (1 a 3 itens), preservando compatibilidade."""
    raw_list = revision.get("questions") if isinstance(revision, dict) else None
    items = []
    if isinstance(raw_list, list) and raw_list:
        for entry in raw_list[:max_questions]:
            if isinstance(entry, dict):
                items.append({
                    "question": str(entry.get("question") or ""),
                    "answer": str(entry.get("answer") or ""),
                })
    if not items:
        items.append({
            "question": str((revision or {}).get("question") or ""),
            "answer": str((revision or {}).get("answer") or ""),
        })
    return items
