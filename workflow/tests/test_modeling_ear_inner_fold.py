import unittest
import numpy as np
from scripts.fit_ear_inner_fold import Fold, sculpt, candidates


class EarFoldTest(unittest.TestCase):
    def test_no_off_axis_or_asymmetric_support(self):
        points = np.array(
            [[0.088, 0.806, -0.035], [-0.088, 0.806, -0.035], [0.070, 0.806, -0.035]],
            dtype=np.float32,
        ).astype(float)
        field = (np.full(3, 84), np.zeros(3), np.array([1, 1, 0]), np.ones(3))
        result = sculpt(points, field, Fold(2, 87, 1, 0.9))
        self.assertGreater(result[0, 0], sculpt(points, field, Fold(2, 87, 1))[0, 0])
        np.testing.assert_array_equal(result[0] * [-1, 1, 1], result[1])
        np.testing.assert_array_equal(result[2], points[2])
        np.testing.assert_array_equal(result[:, 1], points[:, 1])

    def test_unknown_input_and_nonfinite(self):
        with self.assertRaises(ValueError):
            next(candidates(b"", b"", []))
        with self.assertRaises(ValueError):
            Fold(2, 87, 1, np.nan)

    def test_local_batch_reuses_field_and_checks_boundary(self):
        from unittest.mock import patch
        from scripts import fit_ear_inner_fold as fit

        points = np.array(
            [
                [0.088, 0.806, -0.035],
                [0.07, 0.806, -0.035],
                [0.07, 0.825, -0.03],
                [0.06, 0.805, -0.03],
            ],
            dtype=np.float32,
        ).astype(float)
        faces = np.array([[0, 1, 2], [1, 2, 3]])
        field = (np.full(4, 84), np.zeros(4), np.array([1, 0, 0, 0]), np.ones(4))
        specs = [Fold(2, 87, 1), Fold(1, 86, 0.5)]
        with (
            patch.object(fit, "fold_field", return_value=field) as shared,
            patch.object(fit, "rim", return_value=points),
            patch.object(fit.lip_profile, "deformation_report") as validation,
        ):
            batch = list(fit.shape_many(points, faces, {}, specs))
        shared.assert_called_once()
        for result, spec in zip(batch, specs, strict=True):
            np.testing.assert_array_equal(result, sculpt(points, field, spec))
        np.testing.assert_array_equal(validation.call_args.args[2], faces[:1])
