import unittest
from unittest.mock import patch

import numpy as np

from scripts import rebuild_front_head as fresh


class SideProtectionTests(unittest.TestCase):
    def setUp(self):
        self.points = np.zeros((2, 3))
        self.mask = {slot: np.ones((8, 8), bool) for slot in fresh.review.VIEWS}
        self.bad = {slot: mask.copy() for slot, mask in self.mask.items()}
        self.bad[fresh.review.REAR][0] = False

    def apply(self, frames):
        with (
            patch.object(fresh, "silhouettes", side_effect=frames),
            patch.object(fresh, "interior_weights", return_value=np.ones(2)),
            patch.object(fresh, "contour_fit", return_value=self.points + 1) as fit,
        ):
            result, stats = fresh.guarded_contours(
                self.points, None, None, None, self.mask, None, None, self.mask
            )
            return result, stats, fit

    def test_weak_rear_stops_before_depth_fit(self):
        result, stats, fit = self.apply([self.bad, self.mask])
        fit.assert_not_called()
        np.testing.assert_array_equal(result, self.points)
        self.assertFalse(stats["trials"])

    def test_mapped_regression_retries_from_original(self):
        result, stats, _ = self.apply(
            [self.mask, self.mask, self.mask, self.bad, self.mask, self.mask]
        )
        np.testing.assert_array_equal(result, self.points + 0.5)
        self.assertEqual(stats["strength"], 0.5)

    def test_raw_regression_rolls_back(self):
        result, stats, _ = self.apply(
            [self.mask, self.mask] + [self.bad, self.mask] * 3
        )
        np.testing.assert_array_equal(result, self.points)
        self.assertEqual(stats["strength"], 0)

    def test_all_eight_views_count_once_without_changing_primary_scores(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        trial = fresh.review.trial
        with TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
            archive.parent.mkdir(parents=True)
            np.savez(
                archive,
                **{
                    trial.RGB: np.zeros((8, 8, 8, 3), np.uint8),
                    trial.MASK: np.ones((8, 8, 8), bool),
                },
            )

            def render(parts, views, slot):
                return np.full((8, 8), 0 if slot == 7 else 100, np.uint8)

            with patch.object(fresh, "render", side_effect=render) as renderer:
                primary = fresh.draw(root, [], [], root)
                self.assertEqual(
                    [call.args[-1] for call in renderer.call_args_list], [0, 4, 2]
                )
                self.assertEqual(set(primary), {"iou"})
                self.assertFalse((root / fresh.EIGHT_CHART).exists())
                stats = fresh.draw(root, [], [], root, eight_views=True)
            self.assertEqual(stats["iou"], {0: 1, 4: 1, 2: 1})
            self.assertEqual(stats["eightViewIou"][7], 0)
            self.assertEqual(stats["meanEightViewIou"], 7 / 8)
            self.assertTrue((root / fresh.EIGHT_CHART).is_file())


class PrimaryOutlineTests(unittest.TestCase):
    def test_better_total_cannot_cancel_a_new_front_mismatch(self):
        from scripts.head_primary_outline import regressions

        target = np.array([True, False, True, False])
        before = np.array([False, True, True, False])
        after = np.array([True, False, False, False])
        np.testing.assert_array_equal(
            regressions(target, before, after), [False, False, True, False]
        )

    def test_empty_columns_have_no_neck_height(self):
        from scripts.head_primary_outline import lower_edge

        mask = np.array([[False, True, True], [False, False, True]])
        np.testing.assert_array_equal(lower_edge(mask), [-1, 0, 1])
