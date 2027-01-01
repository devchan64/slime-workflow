import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import story_audit as audit


class StoryAuditTests(unittest.TestCase):
    def test_detour_and_reverse_are_reviews(self):
        legs = [
            [1, "start", "a", [0, 0], [2, 0], 8, 8, 9.1, 10],
            [2, "end", "a", [2, 0], [0, 0], 2, 2, 2, 2],
            [2, "town", "b", [0, 0], [2, 0], 2, 0, 0, 0],
        ]
        result = audit.audit_routes(legs)
        self.assertEqual(result["steps"], 12)
        self.assertEqual(result["expectedFP"], 11.1)
        self.assertEqual([r["row"] for r in result["review"]], [1, 2])

    def test_reject_impossible_cost_and_distance(self):
        for costs in [[1, 1, 1, 1], [2, 2, 4, 3]]:
            with self.assertRaises(ValueError):
                audit.audit_routes([[1, "go", "a", [0, 0], [2, 0], *costs]])

    def test_path_cannot_borrow_another_branch_image(self):
        a, b = "a" * 64, "b" * 64
        result = audit.audit_images({
            "first": [{"images": [a, a.upper()]}, {"images": [a, b]}],
            "second": [{"images": [a, b]}],
        })
        self.assertEqual(result["mean"], 2)
        self.assertEqual(result["unique"], 2)
        self.assertEqual(result["violations"], [{"event": "first", "path": 1, "unique": 1}])

    def test_no_images_vs_missing_evidence(self):
        self.assertTrue(audit.audit_images({"e": [{"images": []}]})["violations"])
        for value in [{}, {"e": []}, {"e": [{}]}, {"e": [{"images": ["art-01"]}]}]:
            with self.assertRaises(ValueError):
                audit.audit_images(value)

    def test_waits_overlap_and_touch(self):
        result = audit.audit_waits([{"id": "one", "elapsed": 12, "fp": [[0, 6], [2, 8]],
                                     "hp": [[2, 8], [8, 10]]}])["intervals"][0]
        self.assertEqual((result["fpOnly"], result["hpOnly"], result["both"]), (2, 2, 6))
        self.assertEqual((result["blocked"], result["other"]), (10, 2))

    def test_invalid_wait_window(self):
        with self.assertRaises(ValueError):
            audit.audit_waits([{"id": "one", "elapsed": 10, "fp": [[0, 11]], "hp": []}])

    def test_restore_distinguishes_false_and_zero(self):
        result = audit.audit_restore([{"id": "a", "before": {"auto": False, "hp": 1, "pos": [1, None]},
                                       "after": {"auto": 0, "pos": [1, 2]}}])
        self.assertEqual(result["violations"], [["a", "auto"]])
        self.assertEqual(result["unknown"], [["a", "hp"], ["a", "pos"]])

    def test_cli_status(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            path = Path(folder) / "input.json"
            for value, expected in [(1, 0), (0, 1), (None, 2)]:
                path.write_text(json.dumps([{"id": "a", "before": {"x": 1}, "after": {"x": value}}]))
                self.assertEqual(audit.main(["restore", str(path)]), expected)
            path.write_text('{"a": [], "a": []}')
            with self.assertRaises(SystemExit) as error:
                audit.main(["images", str(path)])
            self.assertEqual(error.exception.code, 2)
