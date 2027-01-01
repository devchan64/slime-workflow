import hashlib
import unittest
from unittest.mock import Mock, patch

from scripts import benchmark_head_landmarks as bench
from workflow.domains.modeling_studio import fresh_consensus as recipe
from workflow.domains.modeling_studio import replay_review


class FreshConsensusTests(unittest.TestCase):
    def test_only_lineage_stages(self):
        actions = bench.requests("serial", consensus=True)
        self.assertEqual(len(actions), 20)
        self.assertEqual(
            [a["reviewRevision"] for a in actions[-4:]],
            ["r27.109", "r27.111", "r27.112", "r27.114"],
        )
        self.assertEqual(
            bench.requests("combined", consensus=True),
            [{"stage": "freshConsensus", "reviewRevision": "r27.114"}],
        )
        self.assertNotIn(recipe.STAGE, replay_review.REVIEW_STAGES)
        self.assertIs(replay_review.RECIPES[recipe.STAGE][0], recipe.rebuild)

    def test_in_memory_inputs_and_record(self):
        archive = Mock()
        archive.read_bytes.return_value = b"depth"
        tool = recipe.ear_consensus
        expected = hashlib.sha256(b"output").hexdigest()
        with (
            patch.object(
                recipe.fresh_landmarks,
                "rebuild",
                return_value=(b"input", {"stages": [], "finishParameters": {}}),
            ),
            patch.object(recipe, "STEPS", ((tool, recipe.REVISION, expected),)),
            patch.object(
                tool,
                "apply_generated",
                return_value=(b"output", {tool.STRENGTH: 1, "deformation": {}}),
            ) as apply,
        ):
            _, report = recipe.rebuild(None, archive, camera=b"views")
        apply.assert_called_once_with(
            b"input", strength=1, camera=b"views", archive=b"depth"
        )
        self.assertEqual(report["finishParameters"], {"earConsensusStrength": 1})
        self.assertEqual(report["stages"][0]["sha256"], expected)

    def test_stop_on_changed_intermediate(self):
        with (
            patch.object(recipe.fresh_landmarks, "rebuild", return_value=(b"base", {})),
            patch.object(
                recipe.helix_crown, "apply_generated", return_value=(b"bad", {})
            ),
            patch.object(recipe.jaw_fairing, "apply_generated") as later,
        ):
            with self.assertRaisesRegex(ValueError, "r27.109"):
                recipe.rebuild(None, None, camera=b"views")
            later.assert_not_called()

    def test_measurement_order_and_completeness(self):
        from scripts.summarize_head_benchmarks import validate_time

        row = {"steps": [{}, {}], "elapsed": 2, "cumulativeSeconds": [1, 2]}
        validate_time(row)
        for times in ([2], [1, 3], [3, 2], [float("nan"), 2], [0, 2]):
            with self.subTest(times=times), self.assertRaises(ValueError):
                validate_time({**row, "cumulativeSeconds": times})

    def test_reject_duplicate_runs(self):
        from pathlib import Path

        from scripts.summarize_head_benchmarks import summarize

        with self.assertRaisesRegex(ValueError, "두 번"):
            summarize(None, [Path(__file__), Path(__file__)])
