from app import releases
from app import observability
from app.inventory import ingest
from app.policies import stage
from app.errors import Conflict
from tests.support import CatalogCase, PUBLISHER, VIEWER

EMPTY_QUERY = {"docket": "26-H17", "page": 8}   # sealed page: no public attachment
NONEMPTY_QUERY = {"docket": "26-H17", "page": 5}


class MeasurementTests(CatalogCase):
    def observe(self, query):
        return self.catalog.search(VIEWER, query, observe=True)["impression_id"]

    def complete(self, impression):
        return self.catalog.add_feedback(VIEWER, {
            "impression_id": impression, "item_id": "HX-A2", "event": "completed"})

    def measurements(self, generation):
        return self.catalog.measurements(PUBLISHER, generation)

    def test_completion_rate_uses_the_whole_manual_batch(self):
        generation = self.seed()
        # Five non-empty observations, one of which a clerk completed.
        impressions = [self.observe(NONEMPTY_QUERY) for _ in range(5)]
        self.complete(impressions[0])
        # Six empty searches (withdrawn/sealed page) belong to the batch too.
        for _ in range(6):
            self.observe(EMPTY_QUERY)
        result = self.measurements(generation)
        self.assertEqual(result["sample_size"], 11)
        self.assertEqual(result["nonempty_impressions"], 5)
        self.assertEqual(result["empty_impressions"], 6)
        self.assertEqual(result["completed_observations"], 1)
        self.assertEqual(result["completion_rate"], round(1 / 11, 6))
        self.assertEqual(result["empty_result_rate"], round(6 / 11, 6))

    def test_empty_search_is_never_a_completed_observation(self):
        generation = self.seed()
        self.observe(EMPTY_QUERY)
        result = self.measurements(generation)
        self.assertEqual((result["sample_size"], result["completed_observations"]), (1, 0))
        self.assertEqual(result["completion_rate"], 0.0)

    def _revamp(self):
        first = self.seed()
        current = self.catalog.info(PUBLISHER)["current"]
        with self.catalog.store.transaction(write=True) as db:
            ingest(db, [{"id": "HX-NEW", "sequence": 1, "record": {
                "id": "HX-NEW", "docket": "26-H30", "revision": 1, "state": "public",
                "type": "map", "title": "new case", "text": "fresh docket",
                "first": 1, "last": 2}}])
            revision = stage(db, {"minimum_prefix": 3, "maximum_items": 20,
                                  "revamp": True}, "revamp")["revision"]
            release = releases.publish(db, revision, current["generation"], "revamp")
        return first, release["generation"]

    def test_delta_excludes_case_files_added_by_the_revamp(self):
        first, second = self._revamp()
        # Observations on the older case files exist in both generations.
        for _ in range(4):
            self.observe(NONEMPTY_QUERY)
        self.complete(self.observe(NONEMPTY_QUERY))
        for _ in range(5):
            self.observe({"docket": "26-H17", "page": 5})
        for _ in range(3):
            self.observe({"docket": "26-H30", "page": 1})
        result = self.measurements(second)
        # The whole generation still reports every observation it holds.
        self.assertEqual(result["generation"], second)
        self.assertEqual(result["sample_size"], 13)
        # The delta compares only the shared population, so added files do not leak in.
        delta = result["delta"]
        self.assertEqual((delta["generation"], delta["previous_generation"]), (second, first))
        self.assertEqual(delta["population"], "shared_items")
        self.assertEqual(delta["sample_size"], 10)
        self.assertEqual(delta["previous_sample_size"], 0)
        self.assertEqual(delta["impressions"], 10)

    def test_delta_ignores_revamp_only_observations(self):
        first, second = self._revamp()
        # Only the newly added case file is observed after the revamp.
        for _ in range(6):
            self.observe({"docket": "26-H30", "page": 1})
        result = self.measurements(second)
        delta = result["delta"]
        self.assertEqual(delta["sample_size"], 0)
        self.assertEqual(delta["previous_sample_size"], 0)
        self.assertEqual(delta["impressions"], 0)
        self.assertEqual(delta["events"], {event: 0 for event in ("completed", "opened",
                                                                  "rejected", "selected")})

    def test_measurement_names_generation_and_sample_size(self):
        generation = self.seed()
        result = self.measurements(generation)
        self.assertEqual(result["generation"], generation)
        self.assertIn("sample_size", result)
        self.assertEqual(result["sample_size"], result["impressions"])

    def test_corrupt_observation_still_raises_conflict(self):
        generation = self.seed()
        self.observe(NONEMPTY_QUERY)
        with self.catalog.store.transaction(write=True) as db:
            db.execute("UPDATE impressions SET ids='not json' WHERE generation=?", (generation,))
        with self.assertRaises(Conflict):
            observability.measurements(self.catalog.store.connect(), generation)
