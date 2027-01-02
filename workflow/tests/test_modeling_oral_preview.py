import unittest

import numpy as np

from scripts import head_oral_preview as oral


class OralPreviewTests(unittest.TestCase):
    def test_cut_reuses_outer_border_and_caps_throat(self):
        angle = np.arange(48) * np.pi / 24
        ring = np.c_[
            26 * np.cos(angle), oral.CENTER + 8 * np.sin(angle), np.full(48, 83)
        ]
        points = np.vstack([ring, [0, oral.CENTER, 85]])
        ids = np.arange(48)
        faces = np.c_[ids, np.roll(ids, -1), np.full(48, 48)]
        p, f, weights, used = oral.cavity(points, faces)
        self.assertNotIn(48, used)
        np.testing.assert_allclose(p[:48] * 1000, ring)
        self.assertTrue(((0 <= weights) & (weights <= 1)).all())
        edges = f[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        unique, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
        self.assertEqual((counts == 1).sum(), 48)
        self.assertTrue((unique[counts == 1] < 48).all())
        self.assertEqual(len(np.unique(edges, axis=0)), len(edges))
        self.assertEqual(len(p) - len(unique) + len(f), 1)

    def test_colors_follow_cut_indices_and_preserve_alpha(self):
        rim = np.arange(4)
        for channels in (3, 4):
            colors = np.linspace(0, 1, 5 * channels).reshape(5, channels)
            start = len(colors)
            inside = start + oral.LIP_ROWS * len(rim)
            used = np.array(
                [3, 0, start + 1, inside, inside + len(oral.mouth.SECTIONS) * len(rim)]
            )
            result = oral.cavity_colors(colors, used, rim)
            self.assertEqual(result.shape, (len(used), channels))
            np.testing.assert_array_equal(result[:2], colors[[3, 0]])
            self.assertEqual(result[2, 0], colors[1, 0])
            np.testing.assert_allclose(result[-1, :3], oral.INNER_COLOR)
            np.testing.assert_array_equal(result[-2], result[-1])
            if channels == 4:
                self.assertEqual(result[2, 3], colors[1, 3])
        with self.assertRaises(ValueError):
            oral.cavity_colors(np.zeros((5, 2)), used, rim)

    def test_stale_color_or_blink_is_rejected(self):
        from unittest.mock import Mock

        model = Mock()
        model.read_accessor_values.side_effect = lambda size: np.zeros((size, 3))
        attrs = {"POSITION": 10, "COLOR_0": 10}
        blink = {"POSITION": 10}
        primitive = {"attributes": attrs, "targets": [blink]}
        model.collect_mesh_parts.return_value = [
            (0, primitive, np.zeros((10, 3)), None)
        ]
        oral.check_vertex_counts(model)
        for group, field in ((attrs, "COLOR_0"), (blink, "POSITION")):
            group[field] = 9
            with self.assertRaisesRegex(ValueError, field):
                oral.check_vertex_counts(model)
            group[field] = 10

    def test_lips_follow_skin_without_moving_deep_cavity(self):
        angle = np.arange(48) * np.pi / 24
        ring = np.c_[
            26 * np.cos(angle), oral.CENTER + 8 * np.sin(angle), np.full(48, 83)
        ]
        points = np.vstack([ring, [0, oral.CENTER, 83]])
        ids = np.arange(48)
        faces = np.c_[ids, np.roll(ids, -1), np.full(48, 48)]
        original = oral.cavity(points, faces)
        fitted = oral._cut_cavity(points, faces, (21.6, 0.5, 0.5))
        for before, after in zip(original[1:], fitted[1:4], strict=True):
            np.testing.assert_array_equal(before, after)
        vertices = fitted[0] * 1000
        np.testing.assert_allclose(vertices[:48], ring)
        seam = vertices[48 * oral.LIP_ROWS : 48 * (oral.LIP_ROWS + 1)]
        np.testing.assert_allclose(seam[:, 2], 82.5)
        self.assertAlmostEqual(np.ptp(seam[:, 0]), 43.2)
        np.testing.assert_array_equal(original[0][-97:], fitted[0][-97:])
        with self.assertRaises(ValueError):
            oral._cut_cavity(points, faces, (26, 0.5, 0.5))
