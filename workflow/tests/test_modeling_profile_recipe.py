import unittest
from unittest.mock import patch

from workflow.domains.modeling_studio import eye_opening, service
from workflow.domains.modeling_studio import profile_recipe as recipe


class ProfileTests(unittest.TestCase):
    def test_oblique_lid_tolerance(self):
        from scripts.head_lid_refit import review_changes

        base = [[0.9] * 3] * 6
        row = base.copy()
        row[0] = [0.899, 0.9, 0.9]
        row[2] = [0.888, 0.86, 0.89]
        row[5] = [0.887, 0.859, 0.889]
        result = review_changes(row, base)
        self.assertEqual(result["warnings"], [[2, 0], [2, 1], [2, 2]])
        self.assertEqual(result["review"], [[0, 0]])
        self.assertEqual(result["mappingRequired"], [[5, 0], [5, 1], [5, 2]])
        with self.assertRaises(ValueError):
            review_changes(row[:2], base[:2])

    def test_catalog(self):
        caps = service.execute_studio_command(
            "studio-list", {"commandsOnly": True, "includeCapabilities": True}
        )
        self.assertEqual(
            {v["stage"] for v in caps["profileStages"]},
            {
                "profileChin",
                "profileLowerLip",
                "profileHelix",
                "profileHelixArc",
                "profileHelixRoll",
                "profileHelixCrown",
                "profileHelixLobe",
                "profileInnerEar",
                "profileEarFork",
                "profileEarSweep",
                "profileEarTilt",
                "profileEarBalance",
                "profileConcha",
                "profileConchaBase",
                "profileTragus",
                "profileNeckBase",
                "profileNeckTransition",
                "profileIrisTone",
                "profileEyeSpacing",
                "profileLidRefit",
                "profileLashRefit",
                "profileLowerRim",
                "profileLowerArc",
                "profileFrontLiner",
                "profileCanthus",
                "profileCornerArc",
                "profileInnerDepth",
                "profileSocketTrial",
                "profileLashDepth",
                "profileConchaSequence",
                "profileEarFront",
                "profileEarPosterior",
                "profileEarSequence",
                "profileHelixSequence",
                "profileSocketDepth",
                "profileLidSeal",
                "profileLidCrease",
                "profileCheek",
                "profileEyeSequence",
                "profileInnerCorner",
                "profileLinerHeight",
                "profileGlobe",
                "profileCornerDepth",
                "profileEyeRefineSequence",
            },
        )

    def test_refine_does_not_mutate_defaults(self):
        from unittest.mock import patch

        from scripts import head_eye_balance as balance

        original = balance.EXPANDED_FIT.copy()
        with patch.object(balance, "build", side_effect=lambda blob, c: c):
            shifted = recipe.build_eyes(b"", recipe.REFINE, -0.5)
            neutral = recipe.build_eyes(b"", recipe.REFINE, 0)
        self.assertAlmostEqual(shifted[20], original[20] - 0.5)
        self.assertEqual(neutral.tolist(), original.tolist())
        for stage, value in [(recipe.FULL, -0.56), (recipe.GLOBE, 0)]:
            with self.assertRaises(ValueError):
                recipe.options({"stage": stage, "amountMm": value})

    def test_ranges(self):
        for key, value in [
            (recipe.CHIN, 4),
            (recipe.HELIX, 19),
            (recipe.LIP, 6),
            (recipe.LIP, True),
            (recipe.LIP, float("nan")),
        ]:
            with self.assertRaises(ValueError):
                recipe.options({"stage": key, "amountMm": value})

    def test_unrelated_or_missing_fields(self):
        for args in [
            {"path": "outside"},
            {"fairRim": True},
            {"reviewRevision": "r27.3"},
            {"previewHash": "wrong"},
            {"reviewRevision": "../x", "previewHash": "wrong"},
        ]:
            with self.assertRaises(ValueError):
                recipe.options(dict(stage=recipe.CHIN, **args))
        with self.assertRaises(ValueError):
            recipe.options({"stage": recipe.HELIX})

    def test_default_parameters(self):
        self.assertEqual(recipe.options({"stage": recipe.LIP}), (3.5, False, None))
        self.assertEqual(
            recipe.options({"stage": recipe.HELIX, "fairRim": True}), (0, True, None)
        )

    def test_eye_sources_and_ranges(self):
        sources = {v["stage"]: v.get("resumeReviewId") for v in recipe.capabilities()}
        self.assertEqual(sources["profileEyeSequence"], "head-profile-r27.217")
        self.assertEqual(sources["profileLidCrease"], "head-profile-r27.221")
        for stage, limit in [
            (recipe.SEAL, 0.1),
            (recipe.CREASE, 1.5),
            (recipe.SOCKET, 3),
            (recipe.CHEEK, 2),
            (recipe.EYE_CHAIN, 2),
            (recipe.CORNER, 0.25),
            (recipe.GLOBE, 1.5),
            (recipe.REFINE, 2.4),
            (recipe.FULL, 2.4),
            (recipe.LINER_HEIGHT, 0.4),
        ]:
            with self.assertRaises(ValueError):
                recipe.options({"stage": stage, "amountMm": limit + 0.01})

    def test_per_eye_regression_visible_when_average_improves(self):
        before = [
            {"slot": 1, "centerX": 214, "iou": 0.8},
            {"slot": 1, "centerX": 333, "iou": 0.7},
        ]
        after = [
            {"slot": 1, "centerX": 214, "iou": 0.79},
            {"slot": 1, "centerX": 333, "iou": 0.9},
        ]
        for row in before + after:
            row.update(cornerIoU=0.8, noLashesIoU=0.7)
        after[1]["cornerIoU"] = 0.75
        with (
            patch.object(eye_opening, "compare_openings", side_effect=[before, after]),
            patch.object(eye_opening, "closed_exposure", return_value=[]),
        ):
            report = recipe.inspect_eyes(b"a", b"b", [])
        self.assertEqual(report["lowerIoU"], [{"slot": 1, "centerX": 214}])

        self.assertEqual(report["lowerCornerIoU"], [{"slot": 1, "centerX": 333}])
        self.assertEqual(report["lowerNoLashesIoU"], [])
        with self.assertRaises(ValueError):
            recipe.eye_losses(before, after[::-1], recipe.OPEN_IOU)


class EyeReuseTests(unittest.TestCase):
    def test_prefix_is_keyed_by_model_and_stage(self):
        from scripts import head_upper_arch

        recipe.eye_prefix.cache_clear()
        self.addCleanup(recipe.eye_prefix.cache_clear)
        with (
            patch.object(
                head_upper_arch, "build", side_effect=lambda blob, amount: blob
            ) as arch,
            patch.object(
                recipe,
                "build_eyes",
                side_effect=lambda blob, stage, amount: blob + b"x",
            ),
        ):
            self.assertEqual(recipe.eye_prefix(b"a", recipe.FULL), b"axxxxxx")
            self.assertEqual(recipe.eye_prefix(b"a", recipe.FULL), b"axxxxxx")
            self.assertEqual(arch.call_count, 1)
            self.assertEqual(recipe.eye_prefix(b"a", recipe.EYE_CHAIN), b"axxx")
            self.assertEqual(recipe.eye_prefix(b"b", recipe.EYE_CHAIN), b"bxxx")
            self.assertEqual(arch.call_count, 3)
            self.assertEqual(recipe.eye_prefix.cache_info().currsize, 1)

    def test_crop_matches_bounds_for_crossings_and_edges(self):
        import numpy as np

        from scripts.benchmark_eye_sequence import reference_crop

        rng = np.random.default_rng(228)
        w, h = (
            eye_opening.WIDTH * eye_opening.ZOOM,
            eye_opening.HEIGHT * eye_opening.ZOOM,
        )
        points = np.vstack(
            [
                [[0, 0], [w, h], [-10, 4], [w + 1, 4], [32, -1], [0, h], [w, 0]],
                rng.uniform(-500, 500, (1000, 2)),
            ]
        )
        faces = np.vstack(
            [
                [[2, 3, 4], [1, 5, 5], [1, 6, 6], [0, 0, 0]],
                rng.integers(0, len(points), (5000, 3)),
            ]
        )
        actual = eye_opening.crop_triangles(points, faces)
        np.testing.assert_array_equal(actual[:4], [True, False, False, True])
        np.testing.assert_array_equal(actual, reference_crop(points, faces))
        points[0, 0] = np.nan
        with self.assertRaises(ValueError):
            eye_opening.crop_triangles(points, faces)

    def test_preview_waits_for_eye_result_and_propagates_errors(self):
        from threading import Event
        from unittest.mock import Mock

        started = Event()
        inspected = Event()
        register = Mock()

        def eyes(*args):
            started.set()
            self.assertTrue(inspected.wait(3))
            raise ValueError("눈 표본 누락")

        def inspect(*args):
            self.assertTrue(started.wait(3))
            inspected.set()

        register.inspect_candidate.side_effect = inspect
        with (
            patch.object(recipe, "inspect_eyes", eyes),
            self.assertRaisesRegex(ValueError, "눈 표본 누락"),
        ):
            recipe.inspect_preview(register, None, None, None, b"", None, 1, b"", [])
        register.inspect_candidate.assert_called_once()


class HelixSequenceTests(unittest.TestCase):
    def test_reuses_only_identical_inputs(self):
        from scripts import (
            head_helix_arc,
            head_helix_crown,
            head_helix_lobe,
            head_helix_roll,
        )

        recipe.helix_prefix.cache_clear()
        self.addCleanup(recipe.helix_prefix.cache_clear)
        with (
            patch.object(head_helix_arc, "build", return_value=b"arc") as arc,
            patch.object(head_helix_roll, "build", return_value=b"roll") as roll,
            patch.object(head_helix_crown, "build", return_value=b"crown") as crown,
            patch.object(head_helix_lobe, "build", return_value=b"lobe") as lobe,
        ):
            for amount in (2, 3):
                self.assertEqual(recipe.build_helix_sequence(b"input", amount), b"lobe")
                lobe.assert_called_with(b"crown", amount)
            arc.assert_called_once_with(b"input", 1)
            roll.assert_called_once_with(b"arc", 2)
            crown.assert_called_once_with(b"roll", 3)
            recipe.build_helix_sequence(b"changed", 3)
            self.assertEqual(arc.call_count, 2)

    def test_ear_sequence_uses_registered_defaults_before_custom_sigma(self):
        with (
            patch(
                "scripts.head_ear_balance.build", return_value=b"balanced"
            ) as balance,
            patch("scripts.head_ear_front.build", return_value=b"front") as front,
            patch("scripts.head_ear_posterior.build", return_value=b"rear") as rear,
        ):
            result = recipe.refine_ear(b"input", None, [], recipe.EAR_SEQUENCE, 2)
            self.assertEqual(result, b"rear")
            balance.assert_called_once_with(b"input", 4)
            front.assert_called_once_with(b"balanced", None, [], setback_mm=0.65)
            rear.assert_called_once_with(b"front", [], sigma=2)
        for stage, amount in [
            (recipe.EAR_SEQUENCE, 0.9),
            (recipe.EAR_FRONT, 1.4),
            (recipe.EAR_BALANCE, 6),
        ]:
            with self.assertRaises(ValueError):
                recipe.options({"stage": stage, "amountMm": amount})

    def test_concha_sequence_reuses_only_unchanged_input(self):
        recipe.concha_prefix.cache_clear()
        self.addCleanup(recipe.concha_prefix.cache_clear)
        with (
            patch("scripts.head_concha.build", return_value=b"ridge") as ridge,
            patch("scripts.head_concha_base.build", return_value=b"floor") as floor,
            patch("scripts.head_tragus.build", return_value=b"done") as tragus,
        ):
            for amount in (4, 2):
                self.assertEqual(
                    recipe.build_concha_sequence(b"source", amount), b"done"
                )
                tragus.assert_called_with(b"floor", amount)
            ridge.assert_called_once_with(b"source", 3)
            floor.assert_called_once_with(b"ridge", 4)
            recipe.build_concha_sequence(b"changed", 4)
            self.assertEqual(ridge.call_count, 2)

    def test_neck_base_preserves_upper_head_and_counts_missing_columns(self):
        import numpy as np

        from scripts import head_neck_base as neck

        points = (
            np.array(
                [
                    [41.0, 706.0, -14.0],
                    [-41.0, 706.0, -14.0],
                    [0.0, 706.0, -14.0],
                    [0.0, 735.0, 66.0],
                ]
            )
            * 0.001
        )
        result = neck.round_base(points, 5)
        np.testing.assert_allclose(result[0], result[1] * [-1, 1, 1])
        np.testing.assert_array_equal(result[-1], points[-1])
        self.assertGreater(result[0, 1], result[2, 1])
        a = np.zeros((46, 2), bool)
        a[20, :] = True
        b = a.copy()
        b[:, 0] = False
        self.assertEqual(neck.score(a, b), 10.5)

    def test_unfold_restores_downward_projected_face_symmetrically(self):
        import numpy as np

        from scripts import head_neck_transition as neck

        points = (
            np.array(
                [
                    [-1.0, 735.0, 37.0],
                    [1.0, 735.0, 37.0],
                    [0.0, 735.0, 36.9],
                    [0.0, 810.0, 40.0],
                ]
            )
            * 0.001
        )
        faces = np.array([[0, 1, 2]])
        result = neck.unfold(points, faces, np.array([1, 0, 2, 3]))
        a, b, c = result[:3]
        self.assertLess(np.cross(b - a, c - a)[1], 0)
        np.testing.assert_allclose(a, b * [-1, 1, 1])
        np.testing.assert_array_equal(points[3], result[3])
        with self.assertRaises(ValueError):
            neck.build(b"invalid", 1.5)

    def test_iris_color_preserves_reflections_and_back(self):
        import numpy as np

        from scripts import head_iris as iris

        offset = np.array(
            [
                [0.005, 0.002, 0.018],
                [-0.005, 0.002, 0.018],
                [0.0, 0.0, -0.019],
                [0.0, 0.0, 0.019],
            ]
        )
        original = np.full((4, 3), 0.15)
        original[-1] = 1
        result = iris.colors(offset, original, 10)
        np.testing.assert_allclose(result[0], result[1])
        np.testing.assert_allclose(result[2:], original[2:])
        self.assertFalse(np.allclose(result[0], original[0]))
        with self.assertRaises(ValueError):
            recipe.options({"stage": recipe.IRIS_TONE, "amountMm": 11.1})

    def test_eye_spacing_keeps_globes_rigid_and_face_center_fixed(self):
        import numpy as np

        from scripts import head_eye_spacing as spacing

        p = (
            np.array(
                [
                    [30.0, 830.0, 60.0],
                    [33.0, 830.0, 65.0],
                    [0.0, 830.0, 67.0],
                    [33.0, 745.0, 60.0],
                ]
            )
            * 0.001
        )
        q = spacing.shift(p, 0.8, 1.2, False)
        np.testing.assert_allclose(q[1] - q[0], p[1] - p[0])
        skin = spacing.shift(p, 0.8, 1.2, True)
        np.testing.assert_array_equal(skin[2:], p[2:])
        mirror = np.array([-1, 1, 1])
        np.testing.assert_allclose(
            spacing.shift(p * mirror, 0.8, 1.2, True), skin * mirror
        )
        self.assertLess(skin[0, 0], q[0, 0])

    def test_lid_refit_rotates_skin_without_moving_eye_centers(self):
        import numpy as np

        from scripts import head_eye_balance as balance

        p = np.array([[0.0343, 0.838, 0.065], [-0.0343, 0.838, 0.065]])
        c = np.full(20, 0.12)
        for j in (1, 2):
            np.testing.assert_array_equal(
                balance.move(j, p, c, balance.SPACING_PIVOT), p
            )
        moved = balance.move(0, p, c, balance.SPACING_PIVOT)
        np.testing.assert_allclose(moved[0], moved[1] * [-1, 1, 1])
        pivot = np.array([0.0343, 0.8298, 0.04755])
        self.assertAlmostEqual(
            np.linalg.norm(moved[0] - pivot), np.linalg.norm(p[0] - pivot)
        )


class InnerDepthRecipeTests(unittest.TestCase):
    def test_review_sources_and_safe_limits(self):
        stages = {row["stage"]: row for row in recipe.capabilities()}
        for stage, source, maximum in (
            ("profileInnerDepth", "head-profile-r27.265", 0.25),
            ("profileSocketTrial", "head-profile-r27.269", 0.3),
        ):
            self.assertEqual(stages[stage]["resumeReviewId"], source)
            self.assertEqual(recipe.options({"stage": stage})[0], maximum)
            for value in (0, True, maximum + 0.001, float("nan")):
                with self.assertRaises(ValueError):
                    recipe.options({"stage": stage, "amountMm": value})
