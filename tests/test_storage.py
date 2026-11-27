import tempfile
import unittest
from pathlib import Path

from portal.storage import RevisionConflict, Storage


class StorageTests(unittest.TestCase):
    def test_uncertain_saved_chart_does_not_reconfirm_nodes(self):
        chart = {'uncertainty': 'approximate', 'points': {
            'north_node': {'sign': 'aquarius', 'possible_signs': ['aquarius']},
            'south_node': {'sign': 'leo', 'possible_signs': ['leo']}}, 'warnings': []}
        chart_id = self.store.save_chart(self.appointment, chart)
        loaded = self.store.get_chart(chart_id)['data']
        self.assertIsNone(loaded['points']['north_node']['sign'])
        self.assertIsNone(loaded['points']['south_node']['sign'])
        self.assertIn('Revise eventuais textos de Tikun anteriores.', loaded['warnings'][0])
        self.assertEqual(chart['points']['north_node']['sign'], 'aquarius')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Storage(Path(self.tmp.name) / "test.sqlite")
        self.appointment = self.store.create_appointment({"name": "Ana"})
        self.chart = self.store.save_chart(self.appointment, {"schema_version": 1})

    def test_revisions_and_exports_remain_associated(self):
        first, number = self.store.save_revision(self.chart, {"question": "Por quê?", "answer": "Ação"}, 0)
        export = self.store.save_export(first, "1", b"%PDF-primeiro")
        second, _ = self.store.save_revision(self.chart, {"question": "Outra?", "answer": "Luz"}, number)
        self.assertEqual(self.store.get_revision(first)["data"]["answer"], "Ação")
        self.assertEqual(self.store.get_export(export)["revision_id"], first)
        self.assertEqual(self.store.get_export(export)["pdf"], b"%PDF-primeiro")
        self.assertNotEqual(first, second)

    def test_stale_update_is_rejected(self):
        self.store.save_revision(self.chart, {"answer": "Primeira"}, 0)
        with self.assertRaises(RevisionConflict):
            self.store.save_revision(self.chart, {"answer": "Perdida"}, 0)
