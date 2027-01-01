import hashlib
import unittest
from unittest.mock import patch

from scripts import benchmark_head_landmarks as bench
from workflow.domains.modeling_studio import fresh_landmarks as recipe, replay_review


class LandmarkReplayTests(unittest.TestCase):
    def test_routes_preserve_existing_review_numbers(self):
        serial = bench.requests("serial")
        self.assertEqual(len(serial), 16)
        numbers = [row["reviewRevision"] for row in serial]
        self.assertNotIn("r27.98", numbers)
        self.assertNotIn("r27.100", numbers)
        self.assertEqual(numbers[-1], "r27.108")
        self.assertEqual(
            bench.requests("combined"),
            [dict(stage="freshLandmarks", reviewRevision="r27.108")],
        )
        self.assertNotIn("freshLandmarks", replay_review.REVIEW_STAGES)
        self.assertIs(replay_review.RECIPES["freshLandmarks"][0], recipe.rebuild)

    def test_preserves_both_turn_controls(self):
        previous = self.enterContext(
            patch.object(
                recipe.fresh_detail,
                "rebuild",
                return_value=(b"base", dict(stages=[], finishParameters={})),
            )
        )
        tool = recipe.auricle_turn
        expected = hashlib.sha256(b"new").hexdigest()
        with (
            patch.object(recipe, "STEPS", ((tool, expected),)),
            patch.object(
                tool,
                "apply_generated",
                return_value=(b"new", dict(auricleTurnDeg=6, conchaInsetMm=1)),
            ) as turn,
        ):
            blob, report = recipe.rebuild(None, None, camera=b"camera")
        previous.assert_called_once_with(None, None, camera=b"camera")
        turn.assert_called_once_with(b"base", 6, 1)
        self.assertEqual(blob, b"new")
        self.assertEqual(
            report["finishParameters"], dict(auricleTurnDeg=6, conchaInsetMm=1)
        )
        self.assertEqual(report["stages"][0]["sha256"], expected)

    def test_stop_before_next_stage(self):
        with (
            patch.object(recipe.fresh_detail, "rebuild", return_value=(b"base", {})),
            patch.object(
                recipe.neck_profile, "apply_generated", return_value=(b"wrong", {})
            ),
            patch.object(recipe.lobule_join, "apply_generated") as later,
        ):
            with self.assertRaisesRegex(ValueError, "neckProfile"):
                recipe.rebuild(None, None, camera=b"camera")
            later.assert_not_called()

    def test_pair_rejects_comparison_or_input_drift(self):
        reference = dict(
            inputs={"views": "a"},
            assets={"model": "b", "comparison": "c"},
            iou=[0.97] * 8,
            elapsed=10,
        )
        combined = dict(reference, elapsed=6)
        with patch.object(bench, "measure", side_effect=[reference, combined]) as run:
            self.assertAlmostEqual(bench.compare(None)["reduction"], 0.4)
            self.assertEqual(
                [call.args[1] for call in run.call_args_list], ["serial", "combined"]
            )
        for key in ("inputs", "assets", "iou"):
            with (
                self.subTest(key=key),
                patch.object(
                    bench,
                    "measure",
                    side_effect=[reference, dict(combined, **{key: None})],
                ),
            ):
                with self.assertRaisesRegex(ValueError, key):
                    bench.compare(None)
