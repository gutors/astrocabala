import unittest
from datetime import datetime, timezone

from portal.civil_time import utc_candidates
from portal.domain import SIGNS, WEIGHTS, element_score, sign_for_longitude, tikun_for_sign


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


if __name__ == "__main__":
    unittest.main()
