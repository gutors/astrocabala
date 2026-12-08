import unittest
from datetime import datetime, timezone

from portal.civil_time import utc_candidates
from portal.domain import (
    SIGNS,
    WEIGHTS,
    default_aspect_comment,
    default_elements_notes,
    default_point_comment,
    element_analysis,
    element_score,
    normalize_questions,
    sign_for_longitude,
    tikun_for_sign,
)


class DomainTests(unittest.TestCase):
    def test_sign_boundary_before_rounding(self):
        self.assertEqual(sign_for_longitude(29.999999), "aries")
        self.assertEqual(sign_for_longitude(30), "taurus")
        self.assertEqual(sign_for_longitude(360), "aries")

    def test_complete_and_partial_scores(self):
        signs = dict.fromkeys(WEIGHTS, "aries")
        self.assertEqual(element_score(signs)["confirmed"], 22)
        for point in ("ascendant", "midheaven"):
            signs[point] = None
        self.assertEqual(element_score(signs)["confirmed"], 18)
        signs["moon"] = None
        result = element_score(signs)
        self.assertEqual(result["confirmed"], 15)
        self.assertTrue(result["partial"])
        self.assertEqual(set(result["pending"]), {"ascendant", "midheaven", "moon"})

    def test_tikun_is_selected_by_true_north_sign(self):
        entry = tikun_for_sign("aquarius")
        self.assertEqual(entry["nodes"]["south_node"]["sign"], "leo")
        self.assertIsNone(tikun_for_sign(None))
        for sign in SIGNS:
            self.assertEqual(tikun_for_sign(sign)["nodes"]["north_node"]["sign"], sign)

    def test_sao_paulo_offsets(self):
        self.assertEqual(utc_candidates(datetime(2018, 12, 1, 12), "America/Sao_Paulo"), [datetime(2018, 12, 1, 14, tzinfo=timezone.utc)])
        self.assertEqual(utc_candidates(datetime(2020, 12, 1, 12), "America/Sao_Paulo"), [datetime(2020, 12, 1, 15, tzinfo=timezone.utc)])

    def test_gap_and_fold(self):
        self.assertEqual(len(utc_candidates(datetime(2018, 11, 4, 0, 30), "America/Sao_Paulo")), 0)
        self.assertEqual(len(utc_candidates(datetime(2019, 2, 16, 23, 30), "America/Sao_Paulo")), 2)

    def test_element_analysis_applies_half_weight_discount_for_retrograde_planets(self):
        # 3 raw points in Fogo (mercury=2 retro + jupiter=1) -> 1 + 1 = 2 -> 'low' (0-2)
        # 4 raw points in Terra (moon=3 + saturn=1 retro) -> 3 + 0.5 = 3.5 -> floor 3 -> 'balanced' (3-11)
        # 12 raw points in Ar (asc=3 + sun=3 + venus=2 + mars=2 + uranus=1 + north_node=1 retro) -> node not discounted -> 12 -> 'high' (12+)
        points = {
            "mercury": {"sign": "aries", "retrograde": True},
            "jupiter": {"sign": "leo", "retrograde": False},
            "moon": {"sign": "taurus", "retrograde": False},
            "saturn": {"sign": "virgo", "retrograde": True},
            "ascendant": {"sign": "gemini", "retrograde": None},
            "sun": {"sign": "libra", "retrograde": False},
            "venus": {"sign": "aquarius", "retrograde": False},
            "mars": {"sign": "gemini", "retrograde": False},
            "uranus": {"sign": "libra", "retrograde": False},
            "north_node": {"sign": "aquarius", "retrograde": True},
            "neptune": {"sign": "cancer", "retrograde": False},
            "pluto": {"sign": "scorpio", "retrograde": False},
            "midheaven": {"sign": "pisces", "retrograde": None},
        }
        analysis = element_analysis(points)
        self.assertEqual(analysis["totals"]["Fogo"], 3)
        self.assertEqual(analysis["effective_totals"]["Fogo"], 2)
        self.assertEqual(analysis["levels"]["Fogo"], "low")
        self.assertEqual(analysis["totals"]["Terra"], 4)
        self.assertEqual(analysis["effective_totals"]["Terra"], 3)
        self.assertEqual(analysis["levels"]["Terra"], "balanced")
        self.assertEqual(analysis["effective_totals"]["Ar"], 12)
        self.assertEqual(analysis["levels"]["Ar"], "high")
        notes = default_elements_notes(points)
        self.assertIn("Fogo — Pouca presença (falta) (3 pontos)", notes)
        self.assertIn("Ar — Excesso (12 pontos)", notes)
        self.assertNotIn("efetiv", notes)
        self.assertNotIn("Terra —", notes)

    def test_default_point_comment_covers_big_three_for_all_signs(self):
        for key in ("sun", "moon", "ascendant"):
            for sign in SIGNS:
                text = default_point_comment(key, sign)
                self.assertTrue(len(text) > 40, (key, sign))
                self.assertNotIn("{", text)
        self.assertEqual(default_point_comment("sun", None), "")
        self.assertIn("valorizada, reconhecida", default_point_comment("moon", "leo", gender="female"))
        self.assertIn("valorizado, reconhecido", default_point_comment("moon", "leo", gender="male"))
        self.assertIn("sente viva", default_point_comment("sun", "sagittarius", gender="female"))
        self.assertIn("sente vivo", default_point_comment("sun", "sagittarius", gender="male"))
        self.assertIn("sente segura", default_point_comment("moon", "capricorn", gender="female"))
        self.assertIn("sente seguro", default_point_comment("moon", "capricorn", gender="male"))

    def test_default_point_comment_covers_all_planets_and_points_for_all_signs(self):
        all_points = (
            "ascendant",
            "sun",
            "moon",
            "mercury",
            "venus",
            "mars",
            "jupiter",
            "saturn",
            "uranus",
            "neptune",
            "pluto",
            "north_node",
            "south_node",
            "midheaven",
        )
        for key in all_points:
            for sign in SIGNS:
                for gender in ("female", "male"):
                    text = default_point_comment(key, sign, gender=gender)
                    self.assertTrue(len(text) > 40, (key, sign, gender))
                    self.assertNotIn("{", text)
                    self.assertNotIn("}", text)

    def test_default_aspect_comment_covers_all_pairs_and_aspect_types(self):
        aspect_points = (
            "sun",
            "moon",
            "mercury",
            "venus",
            "mars",
            "jupiter",
            "saturn",
            "uranus",
            "neptune",
            "pluto",
            "north_node",
            "south_node",
        )
        aspect_types = ("conjunction", "sextile", "square", "trine", "opposition")
        for idx, first in enumerate(aspect_points):
            for second in aspect_points[idx + 1:]:
                if {first, second} == {"north_node", "south_node"}:
                    continue
                for aspect_type in aspect_types:
                    text = default_aspect_comment(first, second, aspect_type, gender="female")
                    self.assertTrue(len(text) > 60, (first, second, aspect_type))
                    self.assertNotIn("{", text)
                    self.assertNotIn("}", text)
                    reversed_text = default_aspect_comment(second, first, aspect_type, gender="male")
                    self.assertTrue(len(reversed_text) > 60, (second, first, aspect_type))
                    self.assertNotIn("{", reversed_text)

    def test_normalize_questions_handles_single_multiple_and_cap(self):
        self.assertEqual(
            normalize_questions({"question": "Q1", "answer": "A1"}),
            [{"question": "Q1", "answer": "A1"}],
        )
        many = {
            "questions": [
                {"question": "Q1", "answer": "A1"},
                {"question": "Q2", "answer": "A2"},
                {"question": "Q3", "answer": "A3"},
                {"question": "Q4", "answer": "A4"},
            ],
        }
        self.assertEqual(len(normalize_questions(many)), 3)
        self.assertEqual(normalize_questions(many)[2]["question"], "Q3")


if __name__ == "__main__":
    unittest.main()
