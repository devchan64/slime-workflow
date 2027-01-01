import unittest
from workflow.domains.modeling_studio.outline_distance import compare_outlines


class OutlineTest(unittest.TestCase):
    square = [[0, 0], [8, 0], [8, 8], [0, 8]]

    def test_repeat_and_density(self):
        self.assertEqual(
            compare_outlines(self.square, [[0, 0], [2, 0], *self.square[1:], [0, 0]])[
                "meanPx"
            ],
            0,
        )

    def test_missing_lobe(self):
        extended = [*self.square[:3], [4, 11], [0, 8]]
        score = compare_outlines(extended, self.square)
        self.assertEqual(score["referenceToMesh"]["maxPx"], 3)
        self.assertEqual(score["referenceToMesh"]["point"], [4, 11])
        self.assertLess(score["meshToReference"]["maxPx"], 3)

    def test_invalid(self):
        for bad in [
            [],
            [[0, 0]] * 3,
            [[0, 0], [1, 1], [2, 2]],
            [[0, 0], [0, 1], [1, float("nan")]],
        ]:
            with self.assertRaises(ValueError):
                compare_outlines(bad, self.square)


class VisibilityTest(unittest.TestCase):
    def test_foreground_blocks_region(self):
        from workflow.domains.modeling_studio.outline_distance import visible_outline
        import numpy as np

        faces = np.full((12, 12), -1)
        faces[2:10, 2:10] = 1
        faces[:, 6:] = 0
        curve = visible_outline(faces, [False, True], 2)
        self.assertEqual(curve[:, 0].max(), 2.5)
        self.assertEqual(curve[:, 1].min(), 1)
        for invalid in [faces[:5], faces + 2, faces * 0]:
            with self.assertRaises(ValueError):
                visible_outline(invalid, [False, True])
