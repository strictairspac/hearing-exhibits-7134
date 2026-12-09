from unittest import TestCase

from app.domain.contracts import POLICY, RECORDS
from app.domain.engine import evaluate
from app.domain.workflow import apply


class ExhibitTests(TestCase):
    def search(self, query, records=RECORDS):
        return evaluate(query, records, POLICY, {})

    def test_phrase_matches_order(self):
        self.assertEqual(self.search({"text": '"gate access"'})["matched"], 2)
        self.assertEqual(self.search({"text": '"access gate"'})["matched"], 0)

    def test_prefix_is_bounded(self):
        self.assertEqual(self.search({"text": "park*"})["items"][0]["id"], "HX-B1")
        with self.assertRaises(ValueError):
            self.search({"text": "m*"})

    def test_docket_and_page_boundary_are_inclusive(self):
        self.assertEqual(self.search({"docket": "26-h17", "page": 4})["items"][0]["id"], "HX-A1")
        self.assertEqual(self.search({"docket": "26-h17", "page": 5})["items"][0]["id"], "HX-A2")

    def test_sealed_entries_do_not_match_by_page_or_text(self):
        self.assertEqual(self.search({"docket": "26-H17", "page": 8})["matched"], 0)
        self.assertEqual(self.search({"text": "private"})["matched"], 0)

    def test_corrupt_exhibit_is_quarantined(self):
        self.assertEqual(self.search({"text": "market"}, [{"id": "broken"}, *RECORDS])["quarantined"], 1)

    def test_overlapping_correction_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "重叠"):
            apply("correct_exhibit", {"id": "HX-A2", "revision": 2, "fields": {"first": 4}, "note": "correct scan"}, RECORDS, POLICY, {})

    def test_correction_increments_citation_and_saves_previous_pages(self):
        change = apply("correct_exhibit", {"id": "HX-A2", "revision": 2, "fields": {"last": 8}, "note": "extra page"}, RECORDS, POLICY, {})
        edited = change["changes"][0]
        self.assertEqual(edited["supersedes"]["pages"], [5, 7])
        self.assertEqual(self.search({"docket": "26-H17", "page": 8}, [edited])["items"][0]["citation"], "26-H17/HX-A2@3#pp=5-8")

    def test_stale_withdrawal_does_not_change_publication(self):
        with self.assertRaisesRegex(ValueError, "版号"):
            apply("withdraw_exhibit", {"id": "HX-A2", "revision": 1, "note": "scan error"}, RECORDS, POLICY, {})

    def test_withdrawal_keeps_document_revision_without_showing_content(self):
        result = apply("withdraw_exhibit", {"id": "HX-A2", "revision": 2, "note": "scan error"}, RECORDS, POLICY, {})
        self.assertEqual(result["response"]["revision"], 3)
        self.assertEqual(self.search({"text": "market"}, result["changes"])["matched"], 0)
