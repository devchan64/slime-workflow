import unittest

import numpy as np

from workflow.domains.modeling_studio import paired_shell as shell


class PairedShellTest(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((18, 9))
        self.xy = np.dstack([x, y])
        self.depth = x + y

    def test_open_root_and_depth_only(self):
        v, f, a, b = shell.join(self.xy, self.depth, -self.depth, 8)
        self.assertEqual(np.sum(a == b), 34)
        self.assertTrue(np.all(v[a[1:-1, 1:], 2] > v[b[1:-1, 1:], 2]))
        ids = np.hstack([a, b])
        target = np.tile([100, 120], (18, 1))
        p = shell.place_profile(v, ids, target)
        np.testing.assert_array_equal(p[:, :2], v[:, :2])
        self.assertEqual(shell.serialize(p, f)[1], 34)
        self.assertTrue(np.all(p[a[1:-1, 1:], 2] > p[b[1:-1, 1:], 2]))
        with self.assertRaises(ValueError):
            shell.place_profile(v, ids, target[:, ::-1])

    def test_invalid_inputs(self):
        for xy, span in [(self.xy, 0), (self.xy[:, ::-1], 8)]:
            with self.assertRaises(ValueError):
                shell.join(xy, self.depth, self.depth, span)
        with self.assertRaises(ValueError):
            shell.relief(np.full((18, 9), np.nan))

    def test_side_volume_preserves_projected_order(self):
        from scripts.ear_side_volume import adjust, visible_depth

        v, _, a, b = shell.join(self.xy, self.depth, -self.depth, 8)
        ids = np.stack([a, b], axis=1)
        p = shell.place_profile(v, np.hstack([a, b]), np.tile([100, 120], (18, 1)))
        rows = p[ids, 2]
        z = np.linspace(rows.min((1, 2)), rows.max((1, 2)), 41, axis=1)
        q = adjust(p, ids, z, 100 * np.sin(z))
        np.testing.assert_allclose(q[ids[:, :, [0, -1]]], p[ids[:, :, [0, -1]]])
        np.testing.assert_array_equal(q[:, 1:], p[:, 1:])
        self.assertGreaterEqual(np.diff(q[ids, 0], axis=2).min(), 0.249999)
        self.assertTrue(np.isfinite(visible_depth(q, ids, z)).all())

    def test_roll_keeps_three_outlines(self):
        from scripts.ear_rim_arc import roll

        v, _, a, b = shell.join(self.xy, self.depth, -self.depth, 8)
        ids = np.stack([a, b], axis=1)
        p = shell.place_profile(v, np.hstack([a, b]), np.tile([100, 160], (18, 1)))
        q = roll(p, ids, 0.85, 0.75)
        np.testing.assert_array_equal(q[:, :2], p[:, :2])
        for op in (np.min, np.max):
            np.testing.assert_allclose(
                op(q[ids, 2], axis=(1, 2)), op(p[ids, 2], axis=(1, 2))
            )
        self.assertGreater(abs(p - q).max(), 1)

    def test_primary_review_reads_only_front_rear_side(self):
        from scripts.ear_primary_review import VIEWS, world

        self.assertEqual(tuple(VIEWS), (0, 4, 2))
        views = {
            slot: {"yaw": yaw, "elevation": 0, "scale": 4, "offsetX": 0, "offsetY": 0}
            for slot, yaw in [(0, 0), (4, 180), (2, 90)]
        }
        from scripts.map_ear_pairs import camera

        points = np.array([[65.0, 180.0, 145.0], [74.0, 196.0, 163.0]])
        model = world(points, views)
        for slot, columns in [(0, [0, 1]), (2, [2])]:
            origin, axes = camera(slot, views)
            np.testing.assert_allclose(
                (model @ axes.T + origin)[:, : len(columns)], points[:, columns]
            )

    def test_rear_level_distance(self):
        from scripts.ear_rear_levels import distance, levels

        field = np.indices((60, 60))[1].astype(float)
        mask = np.ones_like(field, dtype=bool)
        mask[[0, -1]] = False
        mask[:, [0, -1]] = False
        _, lines = levels(field, mask)
        np.testing.assert_allclose(distance(lines, lines), 0)
        shifted = [np.roll(line, 2, axis=1) for line in lines]
        np.testing.assert_allclose(distance(lines, shifted), 2)
        with self.assertRaises(ValueError):
            levels(np.zeros_like(field), mask)

    def test_rear_only_preserves_shared_vertices(self):
        from scripts.ear_rear_refine import deform

        v, _, a, b = shell.join(self.xy, self.depth, -self.depth, 20)
        ids = np.stack([a, b], axis=1)
        q = deform(v, ids, np.ones_like(a, dtype=float), 0.0)
        np.testing.assert_array_equal(q[a], v[a])
        np.testing.assert_array_equal(q[:, :2], v[:, :2])
        self.assertGreater(abs(v - q).max(), 0)

    def test_primary_deformations(self):
        from scripts.ear_balance_outline import balance
        from scripts.ear_side_detail import deform

        v, _, a, b = shell.join(self.xy, self.depth, -self.depth, 20)
        ids = np.stack([a, b], axis=1)
        q = deform(v, ids, np.ones_like(a, dtype=float), 1.0)
        np.testing.assert_array_equal(q[b], v[b])
        self.assertTrue(np.all(np.diff(q[a, 0], axis=1) > 0))
        moved = balance(v, ids, np.ones(len(ids)), 0.5, 5)
        np.testing.assert_allclose(moved[a[:, 0], 0], v[a[:, 0], 0] + 0.5)
        np.testing.assert_allclose(moved[a[:, -1]], v[a[:, -1]])
        with self.assertRaises(ValueError):
            balance(v, ids, np.ones(len(ids)), 2, 5)

    def test_reference_mapping_preserves_front(self):
        from scripts.ear_primary_review import FRONT, REAR, SIDE
        from scripts.head_front_mapping import remap

        mask = np.zeros((414, 414), bool)
        mask[20:389, 90:324] = True
        mask[171:269, 60:354] = True
        depth = np.indices(mask.shape)[1].astype(float)
        field, valid, *_ = remap(mask, mask, depth, FRONT)
        np.testing.assert_array_equal(valid, mask)
        np.testing.assert_allclose(field[valid], depth[valid])
        _, _, sx, sy, *_ = remap(mask, mask, depth, SIDE)
        np.testing.assert_array_equal(sx, depth)
        self.assertEqual(sy[171, 100], 164)
        rear = mask.copy()
        rear[171:269, 55:359] = True
        _, _, sx, _, *_ = remap(mask, rear, depth, REAR)
        self.assertEqual(sx[200, 60], 55)
        self.assertEqual(sx[200, 353], 358)

    def test_cut_mirror_removes_cap_and_shares_center(self):
        from scripts.head_front_cut import mirror_half
        from workflow.domains.modeling_studio import surface

        p = np.array(
            [[0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]
        )
        f = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]])
        q, g = mirror_half(p, f)
        self.assertEqual((len(q), len(g)), (5, 6))
        _, counts, wrong = surface.edge_table(g)
        self.assertFalse(wrong)
        self.assertTrue(np.all(counts == 2))
