import unittest

import numpy as np

from scripts import head_blink_preview as blink


class BlinkPreviewTests(unittest.TestCase):
    def test_contact_preserves_thickness_and_narrows_aperture(self):
        angle = np.arange(112) * np.pi / 56
        rim = np.column_stack(
            (36 + 17 * np.cos(angle), 829 + 8 * np.sin(angle), 65 - 9 * np.cos(angle))
        )
        closed = blink.rows(rim, 1).reshape(31, 112, 3)
        opened = blink.rows(rim, 0.16).reshape(31, 112, 3)
        for layers in (closed, opened):
            np.testing.assert_allclose(layers[15, :, 2] - layers[16, :, 2], 0.45)
            np.testing.assert_allclose(layers[15, :, :2], layers[16, :, :2])
        gap = closed[15, 28, 1] - closed[15, 84, 1]
        self.assertGreater(gap, 0)
        self.assertLess(gap, 0.02)
        self.assertGreater(opened[15, 28, 1] - opened[15, 84, 1], 10)

    def test_missing_socket_fails_before_patch(self):
        with self.assertRaisesRegex(ValueError, "안와 경계"):
            blink.connect(np.eye(3), np.array([[0, 1, 2]]))

    def test_combined_gaze_returns_to_neutral_after_four_blinks(self):
        model = blink.geometry.StudioBinaryModel()
        head = model.append_model_node("Head")
        for name in blink.rig.BONES:
            model.append_model_node(name)
        model = blink.geometry.parse_binary_model(model.serialize_binary_model())
        clip = blink.combined_clip(model, head)
        rotations, weights = [
            model.read_accessor_values(s["output"]) for s in clip["samplers"]
        ]
        weights = weights.reshape(-1, 2)
        self.assertEqual(len(rotations), len(weights))
        np.testing.assert_allclose(rotations[[0, -1]], [[0, 0, 0, 1]] * 2)
        np.testing.assert_array_equal(weights[[0, -1]], np.zeros((2, 2)))
        closed = (weights == 1).all(1)
        self.assertEqual(closed.sum(), 4)
        self.assertEqual(len(np.unique(rotations[closed], axis=0)), 4)
