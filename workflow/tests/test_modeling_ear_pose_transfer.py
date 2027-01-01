import unittest

import numpy as np

from scripts.check_ear_pose_transfer import displacement_error


class EarPoseTransferTest(unittest.TestCase):
    def test_separate_neutral_sculpt_from_motion(self):
        points = np.eye(3)
        faces = np.array([[0, 1, 2]])
        neutral = [(points, faces)]
        posed = [(points + 0.5, faces)]
        base = [(points + 1, faces)]
        moved = points + 1.5
        self.assertEqual(
            displacement_error(neutral, posed, base, [(moved, faces)]), [0]
        )
        moved[1, 0] += 0.002
        self.assertAlmostEqual(
            displacement_error(neutral, posed, base, [(moved, faces)])[0], 2
        )
        with self.assertRaises(ValueError):
            displacement_error(neutral, posed, base, [(moved, faces[:, ::-1])])
