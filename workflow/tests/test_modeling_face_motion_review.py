import unittest

import numpy as np

from workflow.domains.modeling_studio import face_motion_review as review


class FaceMotionReviewTest(unittest.TestCase):
    def test_cycle_returns_to_neutral_without_duplicate_endpoints(self):
        sequence = list(review.samples())
        self.assertEqual(len(sequence), 28)
        self.assertEqual(len({(k, i) for k, i, _ in sequence}), 28)
        np.testing.assert_allclose(
            sequence[-1][2], np.array(review.POSES["smileBlink"]) / 4
        )
        for count in (True, 0, 11, 2.5):
            with self.assertRaises(ValueError):
                list(review.samples(count))

    def test_rejects_contact_detachment_and_non_finite_values(self):
        valid = {
            "selfHits": 0,
            "contacts": [],
            "clearanceMm": 0.3,
            "rootErrorMm": 0.0005,
        }
        self.assertTrue(review.passed(valid))
        for change in (
            {"selfHits": 1},
            {"contacts": [{}]},
            {"clearanceMm": 0},
            {"clearanceMm": np.nan},
            {"rootErrorMm": 0.002},
        ):
            self.assertFalse(review.passed(valid | change))

    def test_full_head_option_requires_boolean(self):
        with self.assertRaisesRegex(ValueError, "불리언"):
            review.run(None, {"segment": "neutral", "fullHead": "false"})

    def test_full_head_detects_crossing_outside_local_patch(self):
        from unittest.mock import patch

        points = np.array([[0.1, 0.9, 0.1], [0.11, 0.9, 0.1], [0.1, 0.91, 0.1]])
        parts = [(points, np.array([[0, 1, 2]]))] * 8
        parts.extend([(np.tile(points, (4, 1)), np.array([[0, 1, 2]]))] * 2)
        with (
            patch.object(
                review.mannequin_socket, "rotation_clearance", return_value=0.001
            ),
            patch.object(review.replay_lashes, "upper_indices", return_value=[0]),
            patch.object(review.contacts, "inspect", return_value=[]) as pairs,
            patch.object(
                review.topology,
                "self_intersections",
                side_effect=lambda p, f: {"count": len(f)},
            ),
        ):
            report = review.inspect(parts, [points[0]], full_head=True)
            self.assertEqual(report["selfHitsByPart"], [1] * 10)
            self.assertEqual(report["pairCount"], 45)
            pairs.assert_called_once_with(parts, set(range(10)), cross_only=True)

    def test_all_segments_share_one_clean_surface_and_keep_failure(self):
        from unittest.mock import Mock, patch

        from workflow.domains.modeling_studio import work_review

        item = {"model": {"sha256": "fixture"}}
        model = Mock(names={review.replay_mouth.JAW, *review.ocular_rig.BONES})
        valid = {"selfHits": 0, "contacts": [], "clearanceMm": 0.3, "rootErrorMm": 0}
        reports = [valid.copy() for _ in range(28)]
        reports[9]["selfHits"] = 1
        with (
            patch.object(work_review, "entries", return_value={"head": item}),
            patch.object(work_review, "read_asset", return_value=b"fixture"),
            patch.object(review.geometry, "parse_binary_model", return_value=model),
            patch.object(review, "pose", return_value=([], [])),
            patch.object(review, "lash_indices", return_value=[[], []]),
            patch.object(review, "inspect", side_effect=reports) as inspect,
        ):
            result = review.run(
                None, {"reviewId": "head", "segment": "all", "fullHead": True}
            )
        self.assertFalse(result["passed"])
        self.assertFalse(result["samples"][9]["passed"])
        self.assertEqual(
            [(r["segment"], r["step"]) for r in result["samples"]],
            [(name, n) for name, n, _ in review.samples()],
        )
        caches = [call.kwargs["head_cache"] for call in inspect.call_args_list]
        self.assertIsInstance(caches[0], review.topology.CleanSurface)
        self.assertTrue(all(cache is caches[0] for cache in caches))

    def test_studio_pose_does_not_change_stress_samples(self):
        params = np.array([7, 0.4, 0.1, 0, 0, 1, 18, -12])
        limited = review.studio_angles(params)
        np.testing.assert_array_equal(limited[:6], params[:6])
        np.testing.assert_array_equal(limited[6:], [12, -8])
        np.testing.assert_array_equal(params[6:], [18, -12])

    def test_independent_gaze_and_near_focus(self):
        pivots = np.array([[0.034, 0.83, 0.046], [-0.034, 0.83, 0.046]])
        cases = dict(review.gaze_cases(pivots))
        self.assertEqual(len(cases), 10)
        self.assertEqual(cases["leftOnly"][1], (0, 0))
        self.assertEqual(cases["rightOnly"][0], (0, 0))
        for pivot, (yaw, pitch) in zip(pivots, cases["near"][:2], strict=True):
            self.assertAlmostEqual(pivot[0] + 0.3 * np.tan(np.radians(yaw)), 0)
            self.assertAlmostEqual(pitch, 0)
        self.assertEqual(cases["forward"], ((0, 0), (0, 0), (0, 0)))

    def test_wrong_eye_binding_fails_even_when_sphere_still_fits(self):
        axis = np.array([0.0, 0.0, 0.0])
        neutral = np.array([[0.0, 0.0, 0.021]])
        self.assertGreater(review.eye_error_mm(neutral, neutral, axis, (12, 8)), 1)
        self.assertEqual(review.eye_error_mm(neutral, neutral, axis, (0, 0)), 0)

    def test_parallel_limits_and_scope(self):
        from unittest.mock import patch

        from workflow.domains.modeling_studio import work_review

        with patch.object(work_review, "entries", return_value={"head": {}}):
            for value in (0, 5, 2.5, True):
                with self.assertRaisesRegex(ValueError, "작업자"):
                    review.run(
                        None, {"reviewId": "head", "segment": "all", "workers": value}
                    )
            for name, full in [("all", False), ("neutral", True)]:
                with self.assertRaisesRegex(ValueError, "병렬"):
                    review.run(
                        None,
                        {
                            "reviewId": "head",
                            "segment": name,
                            "fullHead": full,
                            "workers": 2,
                        },
                    )

    def test_parallel_partitions_preserve_failure_and_order(self):
        from concurrent.futures import Future
        from unittest.mock import patch

        def submit(function, blob, chunk, name):
            self.assertIs(function, review._worker_checks)
            self.assertEqual(blob, b"same")
            self.assertEqual(name, "all")
            future = Future()
            future.set_result([(i, i != 12) for i in chunk])
            return future

        with patch.object(review, "ProcessPoolExecutor") as pool:
            executor = pool.return_value.__enter__.return_value
            executor.submit.side_effect = submit
            rows = review.parallel_checks(b"same", list(range(28)), "all", 3)
            self.assertEqual(rows, [(i, i != 12) for i in range(28)])
            self.assertEqual(executor.submit.call_count, 3)
            failure = Future()
            failure.set_exception(ValueError("worker failed"))
            executor.submit.side_effect = [
                submit(review._worker_checks, b"same", [1], "all"),
                failure,
            ]
            with self.assertRaisesRegex(ValueError, "worker failed"):
                review.parallel_checks(b"same", [1, 2], "all", 2)

    def test_gaze_worker_only_inspects_assigned_cases(self):
        from unittest.mock import patch

        pivots = np.array([[0.035, 0.83, 0.046], [-0.035, 0.83, 0.046]])
        subset = list(review.gaze_cases(pivots))[2:5]
        with (
            patch.object(review.geometry, "parse_binary_model", return_value="head"),
            patch.object(review, "inspect_gaze", return_value=["checked"]) as check,
        ):
            self.assertEqual(
                review._worker_checks(b"same", subset, "gazeBlink"), ["checked"]
            )
            check.assert_called_once_with("head", True, cases=subset)

    def test_split_seam_requires_all_vertices_and_tight_gap(self):
        valid = {
            "selfHits": 0,
            "contacts": [],
            "clearanceMm": 0.1,
            "rootErrorMm": 0.0004,
        }
        seam = {
            "matched": 1140,
            "earVertices": 1140,
            "headVertices": 1140,
            "gapMm": 0.00002,
        }
        self.assertTrue(review.passed(dict(**valid, earSeam=seam)))
        for invalid in (
            {"matched": 1139},
            {"headVertices": 1141},
            {"gapMm": 0.0042},
            {"gapMm": np.nan},
        ):
            self.assertFalse(review.passed(dict(**valid, earSeam=seam | invalid)))

    def test_reindexed_lash_anchors_need_unique_neutral_correspondence(self):
        points = np.array([[0.01, 0.8, 0.02], [-0.01, 0.8, 0.02]])
        neutral = [(points, None)] * len(review.SPLIT_PART_NAMES)
        for side in (0, 1):
            strip = np.tile(
                points[1 - side] + [0, 0, review.replay_lashes.ROOT_GAP_MM / 1000],
                (12, 1),
            )
            neutral[8 + side] = (strip, None)
        np.testing.assert_array_equal(review.lash_indices(neutral), [[1], [0]])
        np.testing.assert_array_equal(
            review.lash_indices(neutral[: len(review.PART_NAMES)]), [[1], [0]]
        )
        neutral[8] = (np.tile(neutral[8][0], (2, 1)), None)
        with self.assertRaisesRegex(ValueError, "속눈썹"):
            review.lash_indices(neutral)
