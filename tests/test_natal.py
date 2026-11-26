import os
import unittest
from datetime import datetime, timezone
from pathlib import Path

from portal.domain import element_score
from portal.natal import EphemerisError, calculate_instant


class NatalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import swisseph
        except ImportError:
            raise unittest.SkipTest("pysweph não instalado")
        cls.swiss = swisseph
        cls.ephe = os.environ.get("SWISS_EPHEMERIS_PATH", "")
        if not cls.ephe or not Path(cls.ephe, "sepl_18.se1").exists() or not Path(cls.ephe, "semo_18.se1").exists():
            raise unittest.SkipTest("arquivos Swiss 1800–2399 não disponíveis")

    def test_maceio_true_node_and_22_points(self):
        chart = calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, self.ephe, swiss=self.swiss)
        points = chart["points"]
        self.assertAlmostEqual(points["sun"]["longitude"], 112.8057769, places=4)
        self.assertEqual(points["north_node"]["sign"], "aquarius")
        self.assertEqual(points["south_node"]["sign"], "leo")
        self.assertEqual(element_score({k: v["sign"] for k, v in points.items() if v})["totals"], {"Fogo": 5, "Terra": 5, "Ar": 6, "Água": 6})
        self.assertEqual(len(chart["houses"]), 12)
        self.assertEqual(chart["engine"]["source"], "Swiss Ephemeris")
        self.assertEqual({f["name"] for f in chart["engine"]["files"]}, {"sepl_18.se1", "semo_18.se1"})
        self.assertTrue(all(len(f["sha256"]) == 64 for f in chart["engine"]["files"]))

    def test_missing_swiss_files_rejects_fallback(self):
        with self.assertRaises(EphemerisError):
            calculate_instant(datetime(1990, 7, 15, 13, 30, tzinfo=timezone.utc), -9.665, -35.735, "/nonexistent-ephemeris", swiss=self.swiss)

    def test_polar_placidus_omits_unavailable_houses(self):
        chart = calculate_instant(datetime(2000, 1, 1, 12, tzinfo=timezone.utc), 89, 0, self.ephe, swiss=self.swiss)
        self.assertIsNone(chart["houses"])
        self.assertIsNone(chart["points"]["ascendant"])
        self.assertTrue(chart["warnings"])
