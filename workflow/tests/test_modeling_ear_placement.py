import unittest
import numpy as np
from workflow.domains.modeling_studio.ear_placement import compare_placement


class EarPlacementTest(unittest.TestCase):
    def test_translation_does_not_change_shape(self):
        ref = np.array([[0, 0], [4, 0], [4, 12], [0, 12]])
        candidate = ref + [21, -3]
        report = compare_placement(ref, candidate)
        self.assertEqual(report["offsetPx"], [-21, 3])
        self.assertAlmostEqual(report["centeredMeanPx"], 0)
        self.assertGreater(report["fixedMeanPx"], 15)
        self.assertEqual(report["tiltDeltaDegrees"], 0)
        np.testing.assert_array_equal(candidate, ref + [21, -3])

    def test_shape_difference_remains(self):
        ref = [[0, 0], [4, 0], [4, 4], [0, 4]]
        report = compare_placement(ref, [[0, 0], [6, 0], [6, 12], [0, 12]])
        self.assertIsNone(report["tiltDeltaDegrees"])
        self.assertEqual(report["sizeDeltaPx"], [-2, -8])
        self.assertGreater(report["centeredMeanPx"], 1)


class DepthTest(unittest.TestCase):
    def test_subpixel_near_occlusion(self):
        from workflow.domains.modeling_studio.ear_placement import align_depth

        data = np.tile(np.arange(8), (8, 1))
        aligned, valid = align_depth(data, data != 3, [0.5, 0])
        self.assertAlmostEqual(aligned[2, 2], 1.5)
        self.assertFalse(valid[:, [0, 3, 4]].any())

    def test_common_mask_and_depth_bias(self):
        from workflow.domains.modeling_studio.ear_placement import relative_errors

        source = np.zeros((10, 10))
        other = source + 5
        other[:3] += 2
        other[:, 0] = np.nan
        rows = relative_errors(
            source, [source, other], [np.indices(source.shape)[0] < 3, source > 0]
        )
        self.assertEqual(rows[0]["samples"], 27)
        self.assertEqual(rows[0]["meanAbsolute"], [0, 2])
        self.assertEqual(rows[0]["signedMedian"], [0, -2])
        self.assertIsNone(rows[1])


class DeformationTest(unittest.TestCase):
    def test_single_view_and_conflicting_depth(self):
        from workflow.domains.modeling_studio.ear_placement import deformation_weights

        gains = [[10, 2, 2, 0], [0, 2, 2, 0], [0, -1, 0, 0]]
        strict = deformation_weights(gains, penalty=4)
        mild = deformation_weights(gains, penalty=1)
        self.assertEqual(strict.tolist()[:2], [0, 0])
        self.assertGreater(mild[1], strict[1])
        self.assertGreater(strict[2], 0)
        self.assertEqual(strict[3], 0)
        with self.assertRaises(ValueError):
            deformation_weights([[1]], penalty=1)


class LockedDepthTest(unittest.TestCase):
    def test_edit_does_not_move_baseline_of_unchanged_region(self):
        from workflow.domains.modeling_studio.ear_placement import relative_errors

        reference = np.zeros((10, 10))
        original = reference + 3
        edited = original.copy()
        edited[:6] += 2
        fixed = original == edited
        rows = relative_errors(
            reference, [original, edited], [fixed, ~fixed], lock_baseline=True
        )
        self.assertEqual(rows[0]["meanAbsolute"], [0, 0])
        self.assertEqual(rows[1]["meanAbsolute"], [0, 2])


class DepthGuardTest(unittest.TestCase):
    def test_occluder_and_occluded_faces_are_both_locked(self):
        from workflow.domains.modeling_studio.ear_placement import depth_guard_vertices

        before = np.arange(15).reshape(1, 5, 3)
        after = before + 15
        after[0, 1] = -1
        mask = np.array([[True, True, True, False, True]])
        args = (before, after, np.zeros((1, 5)), [[3, 8, np.nan, 9, 2]], mask)
        ids = depth_guard_vertices(*args, threshold_mm=2)
        self.assertEqual(ids.tolist(), [0, 1, 2, 15, 16, 17])
        self.assertEqual(depth_guard_vertices(*args, threshold_mm=4).size, 0)
        with self.assertRaises(ValueError):
            depth_guard_vertices(*args, threshold_mm=-1)
