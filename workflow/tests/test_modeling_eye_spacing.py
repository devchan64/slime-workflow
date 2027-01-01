import unittest

import numpy as np

from workflow.domains.modeling_studio import eye_opening as opening
from workflow.domains.modeling_studio import (
    replay_eye_spacing as spacing,
    replay_review,
)


class EyeSpacingTests(unittest.TestCase):
    def test_spherical_motion_and_lash_attachment(self):
        centers = np.array([[34.65, 829.68, 46], [-34.65, 829.68, 46]]) * 0.001
        moved = spacing.transform(centers, centers, 1)
        np.testing.assert_allclose(
            moved * 1000, [[33.65, 829.39, 45.6], [-33.65, 829.39, 45.6]]
        )
        for axis in np.eye(3):
            globe = centers + axis * 0.0211
            rotated = spacing.transform(globe, centers, 1)
            np.testing.assert_allclose(
                rotated - moved, np.tile(axis * 0.0211 * 1.036, (2, 1))
            )
        lid = centers + [0, 0.007, 0.021]
        gap = np.array([0, 0, 0.00022])
        roots = spacing.transform(lid + gap, centers, 1, lashes=True)
        np.testing.assert_allclose(
            roots, spacing.transform(lid, centers, 1, skin=True) + gap
        )
        protected = np.array([[0, 0.83, 0.08], [0.012, 0.86, 0.075]])
        np.testing.assert_array_equal(
            spacing.transform(protected, centers, 1, skin=True), protected
        )
        np.testing.assert_array_equal(
            spacing.transform(lid, centers, 0, skin=True), lid
        )

    def test_invalid_stage_and_strength(self):
        self.assertIs(replay_review.RECIPES["eyeSpacing"][0], spacing.from_reviews)
        self.assertIn("eyeSpacing", replay_review.REVIEW_STAGES)
        with self.assertRaises(ValueError):
            replay_review.run(None, dict(stage="upperBrow", eyeStrength=0.5))
        for bad in (True, -0.1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                replay_review.run(None, dict(stage="eyeSpacing", eyeStrength=bad))
        with self.assertRaises(ValueError):
            spacing.build(b"unverified")

    def test_eye_area_and_width_in_reference_pixels(self):
        self.assertEqual(len(opening.MARKS), len(opening.CROPS))
        for i in range(6):
            target = opening.reference(i)
            metrics = opening.score(target, target)
            self.assertEqual(metrics["iou"], 1)
            self.assertEqual(
                metrics["widthPx"], np.ptp(np.array(opening.MARKS[i])[:, 0])
            )
            self.assertGreater(metrics["areaPx"], 600)
            with self.assertRaises(ValueError):
                opening.score(np.zeros_like(target), target)

    def test_lid_fields_follow_globe_and_mirror_in_x(self):
        from workflow.domains.modeling_studio import replay_lid_fit as lid

        pivot = np.array([0.03365, 0.82939, 0.0456])
        points = np.array(
            [[0.021, 0.826, 0.069], [-0.021, 0.826, 0.069], [0, 0.83, 0.08]]
        )
        basis = lid.fields(points, pivot)
        self.assertGreater(np.linalg.norm(basis[0]), 0.1)
        np.testing.assert_allclose(basis[0], basis[1] * np.array([[-1], [1], [1]]))
        np.testing.assert_allclose((points[0] - pivot) @ basis[0], 0, atol=1e-14)
        np.testing.assert_array_equal(basis[2], 0)
        self.assertIs(replay_review.RECIPES["lidFit"][0], lid.from_reviews)
        for strength in (-0.1, 1.1, False, float("nan")):
            with self.assertRaises(ValueError):
                replay_review.run(None, dict(stage="lidFit", eyeStrength=strength))

    def test_no_visible_globe_does_not_fit_background(self):
        from workflow.domains.modeling_studio import replay_lid_fit as lid
        from unittest.mock import patch

        view = dict(yaw=0, elevation=0, scale=1, offsetX=0, offsetY=0)
        empty = np.zeros_like(opening.reference(0))
        with patch.object(opening, "exposure", return_value=empty):
            with self.assertRaisesRegex(ValueError, "피부 삼각형"):
                lid.boundary_equation(
                    np.eye(3), np.array([[0, 1, 2]]), [], np.zeros(3), [view], 0
                )

    def test_corner_uses_side_toward_nose(self):
        target = np.ones((10, 11), dtype=bool)
        fitted = target.copy()
        fitted[:, -1] = False
        self.assertAlmostEqual(opening.inner_corner_iou(fitted, target, 0), 2 / 3)
        self.assertEqual(opening.inner_corner_iou(fitted, target, 1), 1)
        self.assertEqual(opening.inner_corner_iou(fitted[:, ::-1], target, 4), 1)
        self.assertAlmostEqual(
            opening.inner_corner_iou(fitted[:, ::-1], target, 5), 2 / 3
        )

    def test_lid_balance_is_symmetric_and_leaves_axis_fixed(self):
        from workflow.domains.modeling_studio import replay_lid_fit as lid

        pivot = np.array([0.03365, 0.82939, 0.0456])
        points = np.array(
            [[0.021, 0.826, 0.069], [-0.021, 0.826, 0.069], [0, 0.83, 0.08]]
        )
        delta = lid.inner_adjustment(points, pivot)
        self.assertGreater(np.linalg.norm(delta[0]), 0)
        np.testing.assert_allclose(delta[1], delta[0] * [-1, 1, 1])
        np.testing.assert_array_equal(delta[2], 0)
        self.assertIs(replay_review.RECIPES["lidBalance"][0], lid.balanced_from_reviews)

    def test_brow_review_reports_local_regressions_when_average_improves(self):
        from scripts import review_modeling_eye_opening as review

        eyes = [dict(before=dict(iou=0.8), after=dict(iou=0.9)) for _ in range(6)]
        corners = [(0.7, 0.8)] * 5 + [(0.9, 0.85)]
        skin = [
            dict(
                before=dict(depthMm=1, slopeMmPerPx=0.1),
                after=dict(depthMm=0.5, slopeMmPerPx=0.11),
            )
        ]
        issues = review.regressions(eyes, corners, dict(skin=skin))
        self.assertEqual(
            [row["metric"] for row in issues], ["cornerIoU", "slopeMmPerPx"]
        )
        with self.assertRaises(ValueError):
            review.regressions(eyes[:-1], corners, dict(skin=skin))

    def test_lid_offsets_revalidate_input_and_isolate_modes(self):
        from hashlib import sha256
        from unittest.mock import patch
        from workflow.domains.modeling_studio import replay_lid_fit as lid

        source, camera = b"head", b"[]"
        lid.clear_offsets()
        self.addCleanup(lid.clear_offsets)
        with (
            patch.object(lid, "DIGEST", sha256(source).hexdigest()),
            patch.object(lid, "CAMERA_HASH", sha256(camera).hexdigest()),
            patch.object(lid.geometry, "parse_binary_model"),
            patch.object(
                lid, "fit_offsets", side_effect=[np.ones(3), np.zeros(3)]
            ) as fit,
        ):
            offsets = lid._verified_offsets(source, camera, True)
            self.assertFalse(offsets.flags.writeable)
            self.assertIs(lid._verified_offsets(source, camera, True), offsets)
            self.assertFalse(lid._verified_offsets(source, camera, False).any())
            for blob, views in [(source, b"[1]"), (b"other", camera)]:
                with self.assertRaises(ValueError):
                    lid._verified_offsets(blob, views, True)
            self.assertEqual(fit.call_count, 2)

    def test_batch_rejects_invalid_values_and_registration(self):
        from workflow.domains.modeling_studio import replay_lid_fit as lid

        for values in [
            [],
            [0.25, 0.25],
            [0, 1, 0.25, 0.75, 0.5],
            [True],
            [float("nan")],
        ]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                lid.batch_from_reviews(None, values)
        for stage, options in [
            ("eyeSpacing", {}),
            ("lidFit", dict(reviewRevision="r27.1")),
            ("lidBalance", dict(browStrength=1)),
        ]:
            with self.assertRaises(ValueError):
                replay_review.run(None, dict(stage=stage, eyeStrength=[1], **options))

    def test_lid_batch_reports_failures_without_registering(self):
        from pathlib import Path
        from unittest.mock import patch

        candidates = [(b"a", dict(eyeStrength=0.25)), (b"b", dict(eyeStrength=1))]
        request = dict(stage="lidBalance", eyeStrength=[0.25, 1])
        with (
            patch.object(replay_review, "_fingerprints", return_value={}) as hashes,
            patch.object(
                replay_review.replay_lid_fit,
                "batch_from_reviews",
                return_value=candidates,
            ),
            patch.object(
                replay_review.trial,
                "compare",
                side_effect=[([v] * 8, b"") for v in (0.95, 0.97, 0.95, 0.97)],
            ),
            patch.object(Path, "read_text", return_value="[]"),
            patch.object(opening, "compare_openings", return_value=[]),
            patch.object(replay_review.work_review, "register") as register,
        ):
            result = replay_review.run(Path(), request)
            self.assertFalse(result["registered"])
            self.assertEqual(
                [r["silhouettePassed"] for r in result["candidates"]], [False, True]
            )
            hashes.side_effect = [{}, {"reference": "new"}]
            with self.assertRaises(ValueError):
                replay_review.run(Path(), request)
            register.assert_not_called()

    def test_invalid_eye_metrics_are_not_a_clean_regression_report(self):
        from workflow.domains.modeling_studio import eye_regressions as audit

        eyes = [dict(before=dict(iou=0.8), after=dict(iou=0.9)) for _ in opening.CROPS]
        corners = [(0.7, 0.8)] * len(eyes)
        for bad in (float("nan"), float("inf"), -0.1):
            with self.assertRaises(ValueError):
                audit.regressions(eyes, [(bad, 0.8), *corners[1:]], {})
            with self.assertRaises(ValueError):
                audit.regressions(
                    eyes,
                    corners,
                    dict(skin=[dict(before=dict(depthMm=1), after=dict(depthMm=bad))]),
                )

    def test_lid_baseline_is_only_for_nonregistering_batch(self):
        for options in [
            dict(eyeStrength=1),
            dict(eyeStrength=[1], reviewRevision="r27.1"),
        ]:
            with self.assertRaises(ValueError):
                replay_review.run(
                    None, dict(stage="lidBalance", comparisonReviewId="base", **options)
                )

    def test_lid_regression_rejects_swapped_eyes(self):
        from workflow.domains.modeling_studio import eye_regressions as audit

        eyes = [
            dict(slot=slot, centerX=center, cornerIoU=0.8)
            for slot, center in opening.CROPS
        ]
        with self.assertRaisesRegex(ValueError, "눈 위치"):
            audit.compare(
                (None, eyes, "hash"), None, [eyes[1], eyes[0], *eyes[2:]], None, None
            )
