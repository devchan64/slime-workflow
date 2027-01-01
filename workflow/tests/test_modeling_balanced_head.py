import hashlib
import unittest
from unittest.mock import patch

from scripts import benchmark_finished_head as bench
from workflow.domains.modeling_studio import fresh_balanced as balanced, replay_review


class BalancedTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(
                balanced.fresh_finished,
                "rebuild",
                return_value=(b"base", dict(stages=[], finishParameters={})),
            )
        )
        self.cheek = self.enterContext(
            patch.object(
                balanced.cheek_volume,
                "apply_generated",
                return_value=(b"cheek", dict(cheekStrength=1, deformation={})),
            )
        )
        self.jaw = self.enterContext(
            patch.object(
                balanced.jaw_balance,
                "apply_generated",
                return_value=(b"jaw", dict(jawBalanceStrength=1, deformation={})),
            )
        )
        self.enterContext(
            patch.object(
                balanced.jaw_balance, "DIGEST", hashlib.sha256(b"cheek").hexdigest()
            )
        )
        self.enterContext(
            patch.object(balanced, "RESULT_HASH", hashlib.sha256(b"jaw").hexdigest())
        )

    def test_source_only(self):
        self.assertNotIn("freshBalanced", replay_review.REVIEW_STAGES)
        fn, _ = replay_review.RECIPES["freshBalanced"]
        blob, report = fn(None, None)
        self.assertEqual(blob, b"jaw")
        self.cheek.assert_called_once_with(b"base", 1)
        self.jaw.assert_called_once_with(b"cheek", 1)
        self.assertEqual(
            report["finishParameters"], dict(cheekStrength=1, jawBalanceStrength=1)
        )
        self.assertEqual(
            [step["stage"] for step in report["stages"]], ["cheekVolume", "jawBalance"]
        )

    def test_wrong_cheek_stops_before_jaw(self):
        self.cheek.return_value = (b"other", {})
        with self.assertRaisesRegex(ValueError, "cheekVolume"):
            balanced.rebuild(None, None)
        self.jaw.assert_not_called()

    def test_wrong_jaw_stops_before_registration(self):
        self.jaw.return_value = (b"other", {})
        with self.assertRaisesRegex(ValueError, "jawBalance"):
            balanced.rebuild(None, None)

    def test_paths_keep_prior_target(self):
        self.assertEqual(
            bench.requests(True), [dict(stage="freshFinished", reviewRevision="r27.93")]
        )
        self.assertEqual(
            bench.requests(True, True),
            [dict(stage="freshBalanced", reviewRevision="r27.95")],
        )
        self.assertEqual(
            [item["stage"] for item in bench.requests(False, True)],
            ["freshFace", "freshEarRelief", "rearEar", "cheekVolume", "jawBalance"],
        )

    def test_two_equal_outputs_can_still_disagree_with_registered_png(self):
        row = dict(
            sha256=hashlib.sha256(b"mesh").hexdigest(),
            comparison=hashlib.sha256(b"image").hexdigest(),
            inputs={},
        )
        report = dict(serial=row, combined=dict(row))
        from pathlib import Path

        with (
            patch.object(
                bench.work_review, "entries", return_value={bench.BALANCED_REVIEW: {}}
            ),
            patch.object(
                bench.work_review, "read_asset", side_effect=[b"mesh", b"changed"]
            ),
            patch.object(bench.replay, "_fingerprints", return_value={}),
        ):
            with self.assertRaisesRegex(ValueError, "comparison"):
                bench.verify_registered(Path("."), report)
