import unittest

import numpy as np

from scripts import head_ear_local_fit as local
from scripts import head_ear_panels as panel
from scripts import head_full_panels as full


class PanelTest(unittest.TestCase):
    def test_neck_contour_closes_on_cut_row_and_preserves_hole(self):
        from scripts import head_area_panels as area

        mask = np.zeros((9, 10), bool)
        mask[1:8, 1:9] = True
        mask[3:5, 3:5] = False
        inside, _, paths = next(area.components(mask, cut_row=7))
        self.assertEqual(inside.sum(), mask.sum())
        self.assertEqual(len(paths), 2)
        for path in paths:
            np.testing.assert_array_equal(path[0], path[-1])
        self.assertEqual(sorted(path[:, 1].max() for path in paths), [4.5, 7])
        self.assertGreaterEqual(sum((path[:, 1] == 7).sum() for path in paths), 8)

    def test_cut_does_not_shrink_side_depth(self):
        from scripts import head_side_first as head

        end = int(head.CUT)
        mask = (head.Y > 245) & (head.Y <= end) & (abs(head.X - 180) < 60)
        depth = 100 - abs(head.X - 180)
        width = head.half_width(mask, depth)
        self.assertAlmostEqual(width[end, 180], width[end - 10, 180], places=4)
        self.assertFalse(width[end + 1:].any())
        mask[end + 1:] = True
        depth[end + 1:] = 1e6
        np.testing.assert_array_equal(width, head.half_width(mask, depth))
        mask[end] = False
        with self.assertRaises(ValueError):
            head.half_width(mask, depth)

    def test_neck_fit_preserves_cut_and_rejects_split_levels(self):
        from scripts import head_neck_fit as neck

        width = np.zeros((414, 414))
        width[349:375, 150:220] = 10
        np.testing.assert_array_equal(neck.adjust(width, width, 1), width)
        width[365, 175] = 0
        with self.assertRaises(ValueError):
            neck.adjust(width, width, 1)

    def test_jaw_ray_keeps_front_interval_and_hidden_neck_separate(self):
        from scripts.head_jaw_fit import split_ray

        self.assertIsNone(split_ray([0, 0]))
        self.assertEqual(split_ray([0, 1, 1]), (1, 2, -1))
        self.assertEqual(split_ray([1, 1, 0, 0, 1, 1]), (4, 5, 1))
        self.assertEqual(split_ray([1, 0, 1, 0, 1]), (4, 4, 2))

    def test_only_ear_contour_containing_raw_peak_is_selected(self):
        from scripts.head_peak_alignment import ear_peak

        depth = np.zeros((12, 12))
        depth[3, 3] = 1
        valid = np.ones_like(depth, dtype=bool)
        ear = np.zeros_like(valid)
        ear[:6, :6] = True
        ring = np.array([[9, 1, 1], [9, 1, 5], [9, 5, 5], [9, 5, 1], [9, 1, 1]])
        curves = {"S062": ring + [0, 6, 6], "S063": ring}
        self.assertEqual(ear_peak(curves, depth, valid, ear), "S063")
        with self.assertRaises(ValueError):
            ear_peak(dict(curves, S064=ring), depth, valid, ear)
        depth[9, 9] = 2
        with self.assertRaises(ValueError):
            ear_peak(curves, depth, valid, ear)

    def test_distinct_depth_and_width_peaks_block_selection(self):
        from scripts.head_peak_alignment import verify_ear_sources

        field = np.zeros((12, 12))
        field[3, 3] = 1
        mask = np.ones_like(field, dtype=bool)
        ring = np.array([[9, 1, 1], [9, 1, 5], [9, 5, 5], [9, 5, 1], [9, 1, 1]])
        curves = {"S062": ring + [0, 6, 6], "S063": ring}
        evidence = verify_ear_sources(curves, field, field, mask, mask)
        self.assertEqual(evidence["selected"], "S063")
        self.assertEqual(evidence["excluded"], ["S062"])
        with self.assertRaises(ValueError):
            verify_ear_sources(curves, field, np.roll(field, (6, 6), (0, 1)), mask, mask)

    def test_rejected_contour_cannot_touch_silhouette_again(self):
        from scripts.head_peak_spacing import validate_ear_contact

        mask = np.zeros((414, 414), bool)
        mask[144:158, 91:323] = True
        mask[165:200, 71:343] = True
        evidence = {"selected": "S063", "excluded": ["S062"]}
        curves = {"S062": np.array([[114.5, 144, 180]]),
                  "S063": np.array([[135.5, 165, 160]])}
        self.assertEqual(validate_ear_contact(curves, evidence, mask),
                         {"S063": 0.0, "S062": 1.0})
        for rejected, selected in [(115.5, 135.5), (114.5, 134.5), (135.5, 135.5)]:
            curves["S062"][0, 0] = rejected
            curves["S063"][0, 0] = selected
            with self.assertRaises(ValueError):
                validate_ear_contact(curves, evidence, mask)

    def test_peak_bounds_include_rounded_endpoint_and_ear_gap(self):
        from scripts import head_peak_spacing as fit

        mask = np.ones((414, 414), bool)
        mask[223, 347:] = False
        line = panel.Line("F105", panel.FRONT, 1, 1,
                          np.array([[0, 223.43], [1, 258.49]]), None, None)
        self.assertEqual(fit.bounds(line, mask, True)[1], 346)
        mask[:] = True
        mask[163:166, :71] = False
        mask[163:166, 90:92] = False
        line = panel.Line("S061", panel.SIDE, 1, 1,
                          np.array([[135, 163], [145, 165]]), None, None)
        self.assertEqual(fit.bounds(line, mask, False)[1], 114.5)
        with self.assertRaises(ValueError):
            fit.check_masks({"S061": np.array([[115.49, 164, 144]])}, mask, mask)
        self.assertEqual(fit.bounds(line, mask, False, {"S061"}), (117.5, 135.5))
        line.name = "S063"
        self.assertEqual(fit.bounds(line, mask, False)[1], 135.5)

    def test_split_contours_keep_parent_even_when_lines_are_unordered(self):
        from scripts import head_contour_sequence as sequence

        field = np.zeros((7, 11))
        field[1:6, 1:10] = 2
        field[2:5, 2:4] = field[2:5, 7:9] = 4
        lines = [
            panel.Line(name, panel.SIDE, level, level, np.array([[x, 3.0]]), None, None)
            for name, level, x in [("ear", 3, 7), ("root", 1, 1), ("temple", 3, 2)]
        ]
        paths = sequence.lineage(field, field > 0, lines, False, [1, 3])
        self.assertTrue(sequence.related(paths["root"], paths["ear"]))
        self.assertTrue(sequence.related(paths["root"], paths["temple"]))
        self.assertFalse(sequence.related(paths["ear"], paths["temple"]))
        with self.assertRaises(ValueError):
            sequence.lineage(field, field > 0, lines, False, [1])

    def test_spread_keeps_sibling_and_peak_fixed(self):
        from scripts import head_peak_spacing as fit

        names = ["start", "pivot", "tip", "peak", "sibling"]
        paths = dict(zip(names, [(1,), (1, 2), (1, 2, 3), (1, 2, 3, 4), (1, 2, 5)]))
        base = np.array([1., 2., 9., 12., 6.])
        lines = [panel.Line(key, panel.SIDE, i, i, None, None, None)
                 for i, key in enumerate(names)]
        edges = [(0, 1), (1, 2), (2, 3), (1, 4)]
        matrix = np.array([np.eye(5)[i] - np.eye(5)[j] for i, j in edges])
        problem = ([(0, 12)] * 5, matrix, np.full(4, -0.01), edges)
        result = fit.spread_branch(lines, base, problem, paths, *names[:4], 0.1)
        np.testing.assert_array_equal(result[3:], base[3:])
        self.assertGreater(result[0], base[0])
        self.assertLess(result[2] - result[1], 7)
        self.assertAlmostEqual(result[2] - result[1], result[3] - result[2], places=4)

    def test_open_panel_neck_rejects_rounded_or_joined_ends(self):
        from scripts import head_panel_neck as neck

        curve = np.array([[1, 350, 1], [1, 365, 1], [1, 350, 2]], float)
        original = {"S001": curve, "F001": curve[:, [2, 1, 0]]}
        with self.assertRaises(ValueError):
            neck.verify(original)
        def trace(position):
            return position + np.arange(1, 25) * 0.01

        fixed = neck.repair(original, trace)
        self.assertEqual(neck.verify(fixed), {"front": 2, "side": 2})
        self.assertEqual(len(fixed), 4)
        for key, points in neck.repair(fixed, trace).items():
            np.testing.assert_array_equal(points, fixed[key])
        fixed["S001"] = np.vstack([fixed["S001"], fixed.pop("S001_part1")])
        with self.assertRaises(ValueError):
            neck.verify(fixed)

    def lines(self):
        xy = np.array([[4.0, 2.0], [6.0, 4.0]])
        return [
            panel.Line(
                str(i),
                panel.UPPER,
                i,
                10.0 + 4 * i,
                xy,
                np.full(2, 12.0),
                np.full(2, 12.0),
            )
            for i in range(2)
        ]

    def test_one_height_per_connected_curve(self):
        for view, axis in ((panel.FRONT, 2), (panel.SIDE, 0)):
            result = panel.points(view, self.lines()[0], 4.3)
            np.testing.assert_array_equal(result[:, axis], [4.3, 4.3])

    def test_order_requires_slack_even_when_each_line_fits(self):
        lines = self.lines()
        pairs = panel.neighbors(lines)
        self.assertEqual(pairs, [(0, 1)])
        amount, _, _ = panel.minimum_slack(
            lines, np.array([[-1.0, 1.0]]), np.array([4.0])
        )
        self.assertAlmostEqual(amount, 0.6)
        fitted = panel.fit(lines, pairs, strict=True)
        self.assertGreaterEqual(fitted[1] - fitted[0], 1.2 - 1e-6)
        self.assertLessEqual(max(abs(fitted - 12.0)), 1.0)

    def test_impossible_contour_rejected(self):
        lines = self.lines()
        lines[1].lower[:] = 3
        lines[1].upper[:] = 4
        with self.assertRaises(ValueError):
            panel.fit(lines, panel.neighbors(lines), strict=True)

    def test_local_spacing_preserves_remote_height(self):
        lines = self.lines()
        lines.append(
            panel.Line(
                "far",
                panel.ROOT,
                2,
                18.0,
                lines[0].xy + 50,
                np.full(2, 18.0),
                np.full(2, 19.0),
            )
        )
        fitted = local.fit(
            lines, np.array([11.0, 13.0, 18.5]), ("0", "1"), {"0": 1.1, "1": 1.1}
        )
        self.assertGreater(fitted[1] - fitted[0], 2.0)
        self.assertEqual(fitted[2], 18.5)

    def test_local_spacing_rejects_impossible_target(self):
        with self.assertRaises(ValueError):
            local.fit(
                self.lines(), np.array([11.0, 13.0]), ("0", "1"), {"0": 0.2, "1": 0.2}
            )

    def test_frontmost_visible_side_and_missing(self):
        width = np.zeros((414, 414))
        width[100, [130, 320]] = [60, 20]
        target = full.overlap(width, width > 0)
        self.assertEqual(target[100, 206], 320)
        self.assertEqual(target[100, 160], 130)
        self.assertTrue(np.isnan(target[100, 100]))

    def test_local_fit_preserves_order_under_reversed_targets(self):
        result = full.local_fit(
            self.lines(), np.array([10.0, 14.0]), [np.array([22.0]), np.array([9.0])]
        )
        self.assertGreaterEqual(result[1] - result[0], 2.039)

    def test_width_correction_keeps_neck_and_side_outline(self):
        from scripts import head_panel_reach as reach

        side = abs(reach.X - reach.MID) < 100
        front = abs(reach.X - reach.MID) < 120
        width = side.astype(float) * 95
        widened = reach.widen(width, side, front, 1)
        np.testing.assert_array_equal(widened[300:], width[300:])
        np.testing.assert_array_equal(widened[~side], width[~side])
        self.assertGreater(widened[50, 200], width[50, 200])
        self.assertGreater(widened[200, 161], width[200, 161])

    def test_protected_fit_keeps_existing_matches(self):
        from scripts import head_panel_reach as reach

        old = [np.array([10.0, 10.0]), np.array([14.0, 14.0])]
        shifted = [v + 5 for v in old]
        z = np.array([10.0, 14.0])
        result = reach.protected_fit(
            self.lines(), z, old, shifted, np.array([reach.CROWN] * 4)
        )
        np.testing.assert_allclose(result, z)

    def test_sweep_limits_and_review_paths(self):
        from scripts import head_panel_sweep as sweep

        self.assertEqual(
            sweep.inputs({"revision": "r27.31", "radii": [14, 6, 14]}),
            ("r27.28", "r27.31", [6, 14]),
        )
        for bad in (
            {"base": "../r27.30"},
            {"radii": []},
            {"radii": [True]},
            {"radii": [51]},
        ):
            with self.assertRaises(ValueError):
                sweep.inputs(dict(revision="r27.31", **bad))

    def test_locked_spacing_only_accepts_rigid_front_height_changes(self):
        from scripts import head_locked_spacing as lock

        front = np.array([[1., 2., 3.], [4., 5., 3.]])
        side = np.array([[1., 2., 3.], [1., 4., 5.]])
        source = {"F1": front, "S1": side}
        lock.verify(source, dict(source, F1=front + [0, 0, 2]))
        for candidate in (
            dict(source, F1=front[::-1]),
            dict(source, F1=front + [1, 0, 0]),
            dict(source, F1=front + [[0, 0, 0], [0, 0, 1]]),
            dict(source, S1=side + [1, 0, 0]),
            dict(source, S1=side + [0, 0, 1]),
            {"F1": front},
        ):
            with self.assertRaises(ValueError):
                lock.verify(source, candidate)

    def test_shared_scale_rejects_local_edits_and_side_motion(self):
        from scripts import head_locked_spacing as lock

        point = np.array([[31.5, 153.2, 260.]])
        original = {"F1": point, "F2": -point, "S1": point}
        actual = {k: full.CENTER + (v - full.CENTER) * 0.979 if k != "S1" else v.copy()
                  for k, v in original.items()}
        self.assertLess(lock.verify_scale(original, actual, 0.979), 1e-10)
        for name in original:
            changed = actual.copy()
            changed[name] = changed[name] + [0.01, 0, 0]
            with self.assertRaises(ValueError):
                lock.verify_scale(original, changed, 0.979)
        for factor in (0, -1, True, [1, 2], float("nan")):
            with self.assertRaises(ValueError):
                lock.scaled(point, factor, full.CENTER)

    def test_peak_width_ignores_blank_rows_and_keeps_tied_components(self):
        from scripts import head_peak_alignment as peak

        mask = np.zeros((414, 414), bool)
        mask[40:70, 61:353] = True
        extent = peak.half_extent(mask)
        self.assertTrue(np.isnan(extent[0]))
        self.assertEqual(np.nanmax(extent), 145.5)
        lines = {"S1": np.array([[20, 40, 4]]), "S2": np.array([[20, 55, 5]])}
        self.assertEqual(set(peak.extremes(lines, "S", 0)), set(lines))
        scale = peak.scales(145.5, 125.7, 180, 180)
        self.assertAlmostEqual(scale[1] * 145.5, 125.7)

    def test_peak_contact_checks_entire_projected_span(self):
        from scripts import head_peak_alignment as peak

        mask = np.zeros((414, 414), bool)
        mask[40:70, 60:350] = True
        mask[53, 340:] = False
        lines = {"F1": np.array([[0, 42, 349], [0, 56, 349]]), "S1": np.array([[20, 42, 180]])}
        self.assertEqual(peak.contact_offsets(mask, mask, lines, 1, 0)["F1"], -10)

    def test_raw_depth_crossings_and_spacing_only(self):
        from scripts import head_raw_spacing as raw

        depth = np.array([[0., .04], [0., .04]])
        mask = np.ones_like(depth, dtype=bool)
        levels = [.01, .02, .03]
        curves = {k: v for prefix in "FS" for k, v in
                  raw.extract(depth, mask, prefix, levels=levels).items()}
        np.testing.assert_allclose(curves["F01_0"][:, 0], .25)
        np.testing.assert_allclose(curves["S03_0"][:, 2], .75)
        changed = raw.adjust(curves, curves, {"F02_0": .019, "S02_0": .021})
        np.testing.assert_array_equal(changed["F02_0"][:, 2], .019)
        np.testing.assert_array_equal(changed["S02_0"][:, 0], .021)
        for edits in [{"F02_0": .03}, {"S01_0": .011}, {"S02_0": [1]}, {"F001": .02}]:
            with self.assertRaises(ValueError):
                raw.adjust(curves, curves, edits)
        changed["S02_0"][0, 2] += .001
        with self.assertRaises(ValueError):
            raw.adjust(curves, changed, {})

    def test_disjoint_planes_and_hole_edges(self):
        from scripts import head_raw_spacing as raw

        field = np.zeros((10, 18))
        field[1:9, 1:8] = field[1:9, 10:17] = 5
        field[3:6, 3:6] = 0
        mask = np.ones_like(field, dtype=bool)
        levels = [1, 2, 3, 4]
        curves = raw.extract(field, mask, "S", levels=levels)
        plan = raw.LevelPlan([1, 1], np.array(levels), np.array([0., 10., 20., 30.]))
        planes, edges = raw.planes(field, mask, "S", curves, levels, placement=plan)
        self.assertEqual([plan.initial[f"SA02_{i}"] for i in (1, 2)], [10., 10.])
        self.assertEqual(plan.initial["SA04_1"], 30.)
        self.assertEqual(len(planes), 8)
        self.assertEqual(len(edges["SA02_1"]), 2)
        self.assertEqual(np.unpackbits(planes["SA02_1"]).sum(), 47)
        moved = raw.move_planes(curves, curves, edges, {"SA02_1": 3.5})
        for key in edges["SA02_1"]:
            np.testing.assert_array_equal(moved[key][:, 0], 3.5)
        for key in edges["SA02_2"]:
            np.testing.assert_array_equal(moved[key], curves[key])
        with self.assertRaises(ValueError):
            raw.move_planes(curves, curves, edges, {"S02_0": 2.1})

    def test_uniform_spacing_uses_peak_row_not_global_extent(self):
        from scripts import head_raw_spacing as raw

        field = np.zeros((3, 414))
        field[1, 160] = 1
        mask = np.ones_like(field, bool)
        opposite = mask.copy()
        opposite[1] = False
        opposite[1, 76:338] = True
        for front, start, end in [(True, 155, 337), (False, 0, 130.5)]:
            peak, levels = raw.contact(field, mask, opposite, front)
            self.assertEqual(peak, [160, 1])
            self.assertEqual(len(levels), 128)
            self.assertEqual((levels[0], levels[-1]), (start, end))
            np.testing.assert_allclose(np.diff(levels), (end - start) / 127)
        opposite[1] = False
        with self.assertRaises(ValueError):
            raw.contact(field, mask, opposite, False)

    def test_area_edges_include_frame_and_hole(self):
        from scripts import head_plane_outline as outline

        mask = np.ones((8, 9), bool)
        mask[2:5, 3:6] = False
        paths = outline.loops(mask)
        self.assertEqual(len(paths), 2)
        self.assertEqual(min(path[:, 0].min() for path in paths), -.5)
        for path in paths:
            np.testing.assert_array_equal(path[0], path[-1])

    def test_interior_range_only_changes_lower_limit(self):
        from scripts import head_plane_outline as outline

        mask = np.zeros((12, 12), bool)
        mask[1:11, 1:11] = True
        depth = np.full(mask.shape, -.5)
        depth[1:3] = -1.6
        depth[3, 5] = -.7
        before = depth.copy()
        self.assertEqual(outline.interior_minimum(depth, mask), -.7)
        np.testing.assert_array_equal(depth, before)
        self.assertEqual(mask.sum(), 100)

    def test_depth_border_detection_stops_before_interior(self):
        from scripts import head_plane_outline as outline

        mask = np.zeros((32, 32), bool)
        mask[2:-2, 2:-2] = True
        for width in (0, 1, 2, 3, 4):
            field = np.full(mask.shape, -.5)
            for offset in range(width):
                field[2 + offset] = -.5 - (width - offset) * .3
            field[9, 9] = -.55
            before = field.copy()
            result = outline.detect_border(field, mask)
            self.assertEqual(result["insetPx"], width)
            self.assertEqual(result["minimum"], -.55)
            np.testing.assert_array_equal(field, before)
        with self.assertRaises(ValueError):
            outline.detect_border(field, np.zeros_like(mask))

    def test_plane_fit_moves_only_exposed_branch(self):
        from scripts import head_plane_fit as fit

        mask = np.ones((414, 414), bool)
        mask[20, 203:] = False
        initial = {"Fa": 155., "Fb": 205., "Fc": 205., "Fd": 359.}
        positions = initial.copy()
        rows = {key: np.array([20 if key == "Fb" else 100]) for key in initial}
        fit.optimize(initial, positions, {key: [] for key in initial},
                     {"F": mask}, rows, {"F": [155., 359.]})
        self.assertLessEqual(round(positions["Fb"]), 202)
        for key in ("Fa", "Fc", "Fd"):
            self.assertEqual(positions[key], initial[key])

    def test_forehead_join_and_neck_are_separate(self):
        from scripts import head_plane_fit as fit

        mask = np.zeros((414, 414), bool)
        rows = np.array([59, 60, 99, 100, 309, 310, 349, 350])
        counts = fit.counts(mask, rows, np.array([205.]), True, refine=True)
        np.testing.assert_array_equal(counts[0], [2, 2, 1, 1, 2])

    def test_volume_review_front_side_intersection(self):
        from scripts import head_volume_review as volume

        mask = np.zeros((414, 414), bool)
        mask[160, 205:209] = True
        side = np.zeros_like(mask)
        side[160, 155:160] = True
        packed = {"F1": np.packbits(mask, axis=1), "S1": np.packbits(side, axis=1)}
        pos = {"F1": 159., "S1": 1.5}
        stats, slices = volume.metrics(packed, pos, pos, {"F1": [], "S1": []})
        self.assertEqual(stats["common"], 20)
        self.assertEqual(stats["iou"], 1)
        self.assertEqual(slices[160, 205, 0], 3)
        self.assertEqual(volume.ANGLES, (-90, -45, 0, 45, 90))

    def test_volume_guard_prevents_compensating_across_regions(self):
        from scripts.head_volume_review import volume_guard

        base = np.full((414, 10, 10), 3, dtype=np.uint8)
        base[320, 0, 0] = 0
        candidate = base.copy()
        candidate[320, 0, 0] = 3
        self.assertEqual(volume_guard(base, candidate)["join"], 1)
        candidate[315] = 0
        with self.assertRaises(ValueError):
            volume_guard(base, candidate)

    def test_raw_level_count(self):
        from scripts import head_raw_spacing as raw

        field = np.array([[-2., 0.], [-2., 0.]])
        for prefix in "FS":
            curves = raw.extract(field, np.ones_like(field, dtype=bool), prefix)
            self.assertEqual(len(curves), 128)

    def test_reject_legacy_geometry_options(self):
        from scripts import head_panel_sweep as sweep

        for key in ["frontScale", "areaTrial", "radii"]:
            with self.assertRaises(ValueError):
                sweep.run(None, {key: 1})

    def test_historical_panel_fit_default(self):
        from scripts import head_panel_sweep as sweep

        self.assertEqual(sweep.inputs({"revision": "r27.97"}), ("r27.28", "r27.97", [3]))

    def test_sweep_signed_depth(self):
        from scripts import head_panel_sweep as sweep

        result = sweep.measure(
            np.array([10.0]),
            np.array([0, 0, 0]),
            np.array([8.0, 11.0, 0.0]),
            {"sample": np.array([True, True, False])},
        )
        self.assertEqual(result["sample"]["ahead"], 1)
        self.assertEqual(result["sample"]["mean"], 1.5)

    def test_spacing_warning_at_solver_boundary(self):
        from scripts import head_panel_sweep as sweep

        self.assertTrue(sweep.regular_spacing(0.5 - 1e-14))
        self.assertTrue(sweep.regular_spacing(1.75 + 1e-14))
        self.assertFalse(sweep.regular_spacing(0.499))
        self.assertFalse(sweep.regular_spacing(1.751))
        with self.assertRaises(ValueError):
            sweep.spacing_limits({"spacingLimits": [0, 3]})

    def test_area_islands_and_holes(self):
        from scripts import head_area_panels as area

        mask = np.zeros((9, 9), bool)
        mask[1:6, 1:6] = True
        mask[3, 3] = False
        mask[6, 6] = True
        parts = list(area.components(mask))
        self.assertEqual([len(x[2]) for x in parts], [2, 1])
        self.assertEqual([int(x[0].sum()) for x in parts], [24, 1])

    def test_hull_distance_tolerance(self):
        from scripts import head_area_panels as area

        front = np.ones((8, 8), bool)
        side = front.copy()
        side[:, 4:] = False
        for height, expected in ((5.5, area.PASS), (5.51, area.ERROR)):
            rows, packed, _ = area.sections(front * 7, front, [height], panel.FRONT)
            result = area.audit(rows, packed, front, side, None)
            self.assertEqual(result["status"], expected)
            self.assertEqual(result["rawStatus"], area.ERROR)

    def test_section_hull_preserves_internal_gaps(self):
        from scripts import head_section_fit as fit

        a = np.array([[True, False, True]])
        b = np.array([[False, True, True]])
        np.testing.assert_array_equal(
            fit.hull_row(a, b, 0), [[0, 0, 0], [1, 0, 1], [1, 0, 1]]
        )

    def test_inverse_width_and_snapping(self):
        from scripts import head_section_fit as fit

        mask = np.zeros((414, 414), bool)
        mask[100, [200, 205]] = True
        depth = np.zeros_like(mask, float)
        depth[100, [200, 205]] = [211, 222]
        result = fit.reverse_depth(depth, mask)
        np.testing.assert_array_equal(result[100, [210, 212, 223]], [6.5, 1.5, 0])
        np.testing.assert_array_equal(
            fit.snap(np.array([1, 4, 5, 9]), np.array([2, 6, 8])), [2, 2, 6, 8]
        )

    def test_section_clip_splits_disconnected_areas(self):
        from scripts import head_section_fit as fit

        mask = np.ones((7, 7), bool)
        other = mask.copy()
        other[3] = False
        rows, packed, _, count = fit.project_sections(
            mask * 5.0, mask, [2, 4], panel.FRONT, other
        )
        self.assertEqual(count, 14)
        self.assertEqual(len(packed), 4)
        actual = fit.visible(rows, packed, mask.shape)[0]
        np.testing.assert_array_equal(actual, other * 4)

    def test_stack_ignores_unobserved_edges(self):
        from scripts import head_section_stack as stack

        self.assertEqual(stack.jump(np.array([[0, 4, 8], [40, 7, 7]]), 0), (1, 3.0))
        with self.assertRaises(ValueError):
            stack.jump(np.zeros((2, 4)), 0)

    def test_stack_automatic_and_manual_selection(self):
        from scripts import head_section_stack as stack

        field = np.ones((60, 10))
        field[22:] += 10
        selected, scan = stack.inspect((field, field), None)
        self.assertIn(21, [v["y"] for v in selected])
        self.assertEqual(len(scan), 53)
        self.assertEqual(stack.inspect((field, field), [21])[0][0]["depth"]["p95"], 10)
        for bad in ([1], [21, 21], [True], [56], []):
            with self.assertRaises(ValueError):
                stack.inspect((field, field), bad)

    def test_stack_rejects_outside_revision(self):
        from scripts import head_section_stack as stack

        with self.assertRaises(ValueError):
            stack.run(None, {"base": "../r27.54", "revision": "r27.56"})

    def test_ear_polish_is_local_and_symmetric(self):
        from scripts import head_stack_polish as polish

        mask = np.ones((414, 414), bool)
        field = np.full(mask.shape, 100.0)
        reference = np.full(mask.shape, 90.0)
        levels = [np.arange(80.0, 111.0)] * 2
        depth, width = polish.adjust(
            [field, field], [reference, reference], levels, mask, 1.0
        )
        for output in (depth, width):
            np.testing.assert_array_equal(output[:255], field[:255])
            np.testing.assert_array_equal(output[268:], field[268:])
        np.testing.assert_array_equal(depth, depth[:, ::-1])
        self.assertLess(depth[263, 110], 100)
        self.assertLess(width[263, 176], 100)

    def test_cheek_stack_limits_isolated_spike(self):
        from scripts import head_cheek_stack as cheek

        source = np.full(5, 10.0)
        choices = [np.array([10.0]) for _ in source]
        choices[2] = np.array([10.0, 12.0, 16.0])
        target = source.copy()
        target[2] = 16.0
        np.testing.assert_array_equal(cheek.path(source, target, choices), source)
        choices[2] = np.array([0.0])
        source[2] = 0.0
        np.testing.assert_array_equal(cheek.path(source, target, choices), source)

    def test_reference_curvature_does_not_copy_absolute_depth(self):
        from scripts import head_cheek_stack as cheek

        source = np.full(5, 10.0)
        target = source.copy()
        target[2] = 15
        choices = [np.array([10.0]) for _ in source]
        choices[2] = np.array([10.0, 10.5, 11.0])
        flat = cheek.path(source, target, choices, source + 50)
        np.testing.assert_array_equal(flat, source)
        self.assertGreater(cheek.path(source, target, choices)[2], flat[2])

    def test_slice_targets_preserve_endpoints_and_ignore_hidden_rows(self):
        from scripts import head_slice_targets as targets

        source = np.array([4.0, 4.0, 0.0, 4.0, 4.0])
        choices = [np.array([v]) for v in source]
        actual = targets.profile(source, source + 1, choices, np.ones(5), 30)
        np.testing.assert_array_equal(actual, source)
        self.assertEqual(targets.variation([np.ones((414, 414))] * 2), [0, 0])
