import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from workflow.domains.modeling_studio import (
    contract,
    service,
    replay_review,
    trial_review,
    work_review,
)


class ReplayReviewTest(unittest.TestCase):
    def setUp(self):
        storage = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(contract, "STUDIO_PROJECT_ROOT", storage))
        service.execute_studio_command("studio-create", dict(project="검수"))
        self.root = storage / "검수"
        inputs = self.root / "inputs"
        (inputs / "depth").mkdir(parents=True)
        for file in ("reference.png", "depth/head-sheet.npz", "views.json"):
            (inputs / file).write_bytes(b"fixture")
        self.blob = service.read_baseline_model(self.root, 1)
        self.build = Mock(return_value=(self.blob, dict(stages=[])))
        self.enterContext(patch.dict(replay_review.RECIPES, mouth=(self.build, "구강")))
        self.compare = self.enterContext(
            patch.object(trial_review, "compare", return_value=([0.97] * 8, b"png"))
        )

    def call(self, **kw):
        return service.execute_studio_command(
            "studio-replay-head", dict(project="검수", stage="mouth", **kw)
        )

    def test_inner_brow_strength_is_bounded_and_stage_specific(self):
        with self.assertRaises(ValueError):
            self.call(browStrength=0.5)
        with patch.dict(replay_review.RECIPES, innerBrow=(self.build, "눈두덩")):
            request = dict(project="검수", stage="innerBrow")
            for value in (None, True, "1", float("nan"), float("inf"), -0.1, 1.1):
                with self.assertRaises(ValueError):
                    service.execute_studio_command(
                        "studio-replay-head", dict(request, browStrength=value)
                    )
            self.build.assert_not_called()
            report = service.execute_studio_command(
                "studio-replay-head", dict(request, browStrength=0.5)
            )
            self.build.assert_called_once_with(self.root, strength=0.5)
            self.assertFalse(report["registered"])

    def test_orbit_sheet_is_registered_and_retry_is_stable(self):
        def orbit(root, strength):
            self.assertEqual(root, self.root)
            return self.blob, {
                "stages": [],
                "browStrength": strength,
                "browLighting": [{"slot": 0}],
                "brow-lighting.png": b"fixture-png",
            }

        request = dict(
            project="검수",
            stage="orbitLight",
            browStrength=0.75,
            reviewRevision="r27.61",
        )
        with patch.dict(replay_review.RECIPES, orbitLight=(orbit, "안와")):
            report = service.execute_studio_command("studio-replay-head", request)
            self.assertEqual(
                report, service.execute_studio_command("studio-replay-head", request)
            )
        self.assertNotIn("brow-lighting.png", report["trace"])
        record = work_review.entries(self.root)[report["reviewId"]]
        self.assertEqual(
            work_review.read_asset(self.root, record, work_review.SHADED),
            b"fixture-png",
        )
        self.assertEqual(service.list_project_revisions(self.root), [1])

    def test_preview_and_register_without_adopting(self):
        self.assertFalse(self.call()["registered"])
        self.assertFalse(work_review.entries(self.root))
        result = self.call(reviewRevision="r27.33")
        self.assertEqual(self.call(reviewRevision="r27.33"), result)
        self.assertEqual(
            work_review.load(self.root, result["reviewId"])["sourceHash"],
            result["sha256"],
        )
        self.assertEqual(service.list_project_revisions(self.root), [1])
        self.assertEqual(service.read_baseline_model(self.root, 1), self.blob)

    def test_bad_path_or_external_input(self):
        for args in (
            dict(reviewRevision="../escape"),
            dict(reviewRevision=None),
            dict(reference="other"),
        ):
            with self.assertRaises(ValueError):
                self.call(**args)
        target = self.root / "inputs/views.json"
        target.unlink()
        target.symlink_to(self.root / "inputs/reference.png")
        with self.assertRaises(ValueError):
            self.call()
        self.build.assert_not_called()

    def test_failed_gate_or_changed_source(self):
        self.compare.return_value = ([0.95] * 8, b"png")
        with self.assertRaises(ValueError):
            self.call(reviewRevision="r27.33")

        def change(*_):
            (self.root / "inputs/views.json").write_bytes(b"changed")
            return [0.97] * 8, b"png"

        self.compare.side_effect = change
        with self.assertRaises(ValueError):
            self.call(reviewRevision="r27.33")
        self.assertFalse(work_review.entries(self.root))

    def test_retry_keeps_later_expression_sheet(self):
        key = self.call(reviewRevision="r27.33")["reviewId"]
        item = work_review.entries(self.root)[key]
        sheet = self.root / "comparison-r27.33/poses.png"
        item[work_review.EXPRESSIONS] = trial_review.store_file(
            self.root, sheet, b"png"
        )
        work_review.register(self.root, {key: item})
        self.call(reviewRevision="r27.33")
        self.assertEqual(work_review.entries(self.root)[key], item)

    def test_graft_requires_verified_pair(self):
        with self.assertRaises(ValueError):
            replay_review.ear_graft.from_reviews(self.root)
        with self.assertRaises(ValueError):
            replay_review.ear_graft.build(self.blob, self.blob)

    def test_aperture_requires_integrated_head_and_preserves_midline(self):
        import numpy as np
        from workflow.domains.modeling_studio import replay_aperture

        with self.assertRaises(ValueError):
            replay_aperture.from_reviews(self.root)
        with self.assertRaises(ValueError):
            replay_aperture.build(self.blob)
        points = np.array(
            [[0, 0.835, 0.068], [0.032, 0.835, 0.068], [-0.032, 0.835, 0.068]]
        )
        result = replay_aperture.warp(points)
        np.testing.assert_array_equal(result[0], points[0])
        np.testing.assert_array_equal(result[1], result[2] * [-1, 1, 1])
        np.testing.assert_allclose(result[1], [0.03465, 0.8398, 0.068])

    def test_lid_arc_needs_exact_aperture_review(self):
        from workflow.domains.modeling_studio import replay_lid_arc

        with self.assertRaisesRegex(ValueError, "r27.42"):
            replay_review.run(self.root, dict(stage="lidArc"))
        with self.assertRaisesRegex(ValueError, "해시"):
            replay_lid_arc.build(self.blob)
        self.assertFalse(work_review.entries(self.root))

    def test_eyeliner_rejects_missing_or_different_lid_arc(self):
        from workflow.domains.modeling_studio import replay_eyeliner

        with self.assertRaisesRegex(ValueError, "r27.43"):
            replay_review.run(self.root, dict(stage="eyeliner"))
        with self.assertRaisesRegex(ValueError, "r27.43"):
            replay_eyeliner.build(self.blob)
        self.assertFalse(work_review.entries(self.root))

    def test_standard_retries_keep_source_chain_and_omit_timing(self):
        import json

        recipe = Mock(
            side_effect=[
                (
                    self.blob,
                    {
                        "sourceReviews": {"ear": "fixed"},
                        "stages": [
                            {"reviewId": "last", "sha256": "same", "elapsed": time}
                        ],
                    },
                )
                for time in (20, 30)
            ]
        )
        with patch.dict(replay_review.RECIPES, standardHead=(recipe, "표준")):
            request = dict(project="검수", stage="standardHead", reviewRevision="r27.2")
            for _ in range(2):
                result = service.execute_studio_command("studio-replay-head", request)
                self.assertTrue(result["registered"])
        data = json.loads(
            (self.root / "comparison-r27.2/replay/report.json").read_text()
        )
        self.assertEqual(data["sourceReviews"], {"ear": "fixed"})
        self.assertEqual(data["recipe"], ["last"])
        self.assertNotIn("elapsed", json.dumps(data))
        self.assertEqual(service.list_project_revisions(self.root), [1])
