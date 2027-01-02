import unittest

import numpy as np

from scripts import head_profile_register as review


class ReviewGateTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "meanIoU": 0.97,
            "views": [{"slot": i, "iou": 0.97, "closedPx": [0, 0]} for i in range(8)],
        }
        self.poses = [
            {
                "frame": i / 2,
                "self": 0,
                "contacts": [],
                "earDriftMm": 0.0,
                "fullHead": True,
            }
            for i in range(15)
        ]

    def test_complete_review(self):
        self.assertAlmostEqual(review.validate(self.report, self.poses), 0.97)

    def test_drift_in_between_keys(self):
        for value in [0.001, float("nan"), float("inf"), -1, None, False]:
            self.poses[3]["earDriftMm"] = value
            with self.assertRaisesRegex(ValueError, "귀 고정"):
                review.validate(self.report, self.poses)

    def test_no_partial_or_legacy_report(self):
        for key in ("earDriftMm", "fullHead"):
            poses = [row.copy() for row in self.poses]
            del poses[-1][key]
            with self.assertRaises(ValueError):
                review.validate(self.report, poses)

    def test_neutral_indices_remain_fixed(self):
        neutral = np.array([[-0.08, 0.81, -0.04], [0.08, 0.81, -0.04], [0, 0.8, 0.08]])
        posed = neutral.copy()
        posed[2, 1] += 0.02
        self.assertEqual(review.expression.ear_drift(neutral, posed), 0)
        posed[0, 0] = -0.07
        self.assertAlmostEqual(review.expression.ear_drift(neutral, posed), 10)
        with self.assertRaises(ValueError):
            review.expression.ear_drift(neutral[1:], posed[1:])

    def test_missing_middle_frame(self):
        del self.poses[3]
        with self.assertRaises(ValueError):
            review.validate(self.report, self.poses)

    def test_eye_exposure(self):
        self.report["views"][1]["closedPx"][0] = 1
        with self.assertRaises(ValueError):
            review.validate(self.report, self.poses)

    def test_no_duplicate_slot(self):
        self.report["views"][1]["slot"] = 0
        with self.assertRaises(ValueError):
            review.validate(self.report, self.poses)

    def test_contact(self):
        self.poses[5]["contacts"] = [1]
        with self.assertRaises(ValueError):
            review.validate(self.report, self.poses)


class ExpressionBatchTests(unittest.TestCase):
    def test_every_frame_once_in_order(self):
        for workers in range(1, 5):
            groups = review.expression.batches(workers)
            self.assertEqual(len(groups), workers)
            self.assertEqual([i for group in groups for i in group], list(range(15)))

    def test_invalid_worker_count(self):
        for workers in (True, 0, -1, 5, 1.5):
            with self.assertRaises(ValueError):
                review.expression.batches(workers)

    def test_benchmark_rejects_changed_image(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from scripts import head_review_benchmark as bench

        def inspect(root, source, before, data, temp, workers):
            (temp / "preview.png").write_bytes(bytes([workers]))
            return 0.97

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(review, "inspect_candidate", inspect),
        ):
            root = Path(folder)
            (root / review.stage.MODEL).write_bytes(b"model")
            with self.assertRaisesRegex(ValueError, "병렬"):
                bench.benchmark(root, root, root, root, 4)
            self.assertEqual(list(root.iterdir()), [root / review.stage.MODEL])


class RestoredEarTests(unittest.TestCase):
    def test_protect_restored_vertices_roots_and_faces(self):
        base = np.array([[0.06, 0.81, 0.02], [-0.07, 0.80, -0.02], [0, 0.82, 0.08]])
        edited = base.copy()
        edited[0, 1] += 0.001
        faces = np.array([[0, 1, 2]])

        def check(points, triangles=faces):
            return review.verify_restored_ears(
                base, edited, (base, faces), (points, triangles)
            )

        candidate = base.copy()
        candidate[2, 1] += 0.01
        self.assertEqual(check(candidate), 2)
        for index in (0, 1):
            candidate = base.copy()
            candidate[index, 0] = 0
            with self.assertRaisesRegex(ValueError, "복원 귀 정점"):
                check(candidate)
        with self.assertRaisesRegex(ValueError, "연결 면"):
            check(base, faces[:, ::-1])
        with self.assertRaisesRegex(ValueError, "대응"):
            check(base[:-1])
