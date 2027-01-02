import tempfile
import unittest
from pathlib import Path

import numpy as np

from workflow.domains.modeling_studio import garam_jaw, jaw_review, service


class GaramJawTests(unittest.TestCase):
    def test_rejects_wrong_source_and_invalid_revision(self):
        with self.assertRaises(ValueError):
            garam_jaw.build(b"unknown", {})
        with self.assertRaises(ValueError):
            jaw_review.run(Path("."), "../r27.20")
        commands = service.studio_capabilities()
        self.assertEqual(commands["faceInspection"]["jawReplay"]["stage"], "garamJaw")

    def test_registration_preserves_existing_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "reviews/r27.17"
            folder.mkdir(parents=True)
            with self.assertRaises(ValueError):
                jaw_review.register(root, "r27.17", {}, b"", b"", {})
            self.assertTrue(folder.exists())

    def test_skin_preserves_unaffected_vertices_and_moves_both_angles(self):
        points = np.array([[0, 1.65, 0], [0, 1.43, .09], [.052, 1.45, .03], [-.052, 1.45, .03]])
        joints = np.tile([15, 12, 0, 0], (4, 1))
        weights = np.tile([.85, .15, 0, 0], (4, 1))
        slots, result = garam_jaw.jaw_weights(points, joints, weights, 15, 52)
        np.testing.assert_array_equal(slots[0], joints[0])
        np.testing.assert_array_equal(result[0], weights[0])
        np.testing.assert_allclose(result.sum(axis=1), 1)
        for i in range(1, 4):
            self.assertIn(52 + i, slots[i][result[i] > 0])
            self.assertIn(52, slots[i][result[i] > 0])
