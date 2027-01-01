import unittest

import numpy as np

from workflow.domains.modeling_studio import head_sheet, mannequin_head


class HeadSheetTests(unittest.TestCase):
    def test_odd_sheet_keeps_slot_order_and_fills_eye_holes(self):
        image = np.full((201, 401, 3), 255, dtype=np.uint8)
        for slot in range(8):
            row, col = divmod(slot, 4)
            tile = image[row * 100 : row * 100 + 100, col * 100 : col * 100 + 100]
            tile[15:85, 15:85] = [210 + slot, 156, 117]
            tile[45:55, 45:55] = 255
        colors, masks = head_sheet.split_sheet(image)
        self.assertEqual(colors[:, 120, 120, 0].tolist(), list(range(210, 218)))
        self.assertTrue(masks[:, 207, 207].all())
        self.assertFalse(masks[:, 0, 0].any())

    def test_missing_views_stop_generation(self):
        with self.assertRaises(ValueError):
            head_sheet.split_sheet(np.full((80, 160, 3), 255, dtype=np.uint8))

    def test_front_layers_ignore_background_and_average_valid_sides(self):
        mask = np.zeros((80, 80), dtype=bool)
        mask[5:75, 5:75] = True
        depth = np.where(np.indices(mask.shape)[1] < 40, -0.5, -0.7)
        rows = np.array([[40.0]])
        distances = np.array([[20.0, 38.0]])
        levels = mannequin_head.front_layers(depth, mask, rows, distances, 40, 100)
        self.assertAlmostEqual(levels[0, 0], -60)
        self.assertTrue(np.isnan(levels[0, 1]))
        mask[:, :40] = False
        levels = mannequin_head.front_layers(depth, mask, rows, distances, 40, 100)
        self.assertAlmostEqual(levels[0, 0], -70)

    def test_overlay_marks_common_edges_and_excludes_background(self):
        from workflow.domains.modeling_studio import head_overlay

        mask = np.zeros((24, 24), bool)
        mask[3:21, 3:21] = True
        field = np.indices(mask.shape)[1].astype(float)
        image = head_overlay.overlay(field, field, mask, 4)
        self.assertEqual(image[10, 8].tolist(), [255, 255, 255])
        self.assertEqual(image[1, 8].tolist(), [0, 0, 0])
        different = head_overlay.overlay(field, field + 1, mask, 4)
        self.assertNotEqual(different[10, 7].tolist(), different[10, 8].tolist())


class VertexColorTests(unittest.TestCase):
    def test_displacement_can_reproject_only_explicit_vertices(self):
        from workflow.domains.modeling_studio import (
            appearance,
            geometry,
            modeling,
            surface,
        )

        model = geometry.StudioBinaryModel()
        vertices = np.array([[0, 0, 0], [0.1, 0, 0], [0, 0.1, 0]], float)
        modeling.append_mesh_geometry(
            model, "sample", vertices, np.array([[0, 1, 2]]), [1] * 4
        )
        primitive = model.meshes[0]["primitives"][0]
        attrs = primitive["attributes"]
        field = appearance.VERTEX_COLOR_FIELD
        attrs[field] = model.append_accessor_values(
            np.ones((3, 3)), geometry.GLB_VECTOR_FORMAT
        )
        edit = {
            "operation": surface.DISPLACE,
            "part": 0,
            "indices": [1],
            "offsets": [[0, 0, 0.001]],
            "linearColors": [[0.5, 0, 0.25]],
        }
        surface.apply_step(model, edit)
        np.testing.assert_array_equal(
            model.read_accessor_values(attrs[field]),
            [[1, 1, 1], [0.5, 0, 0.25], [1, 1, 1]],
        )
        for bad in [
            {"linearColors": [[2, 0, 0]]},
            {"linearColors": []},
            {"mirrorOffsets": True},
        ]:
            with self.assertRaises(ValueError):
                surface.apply_step(model, {**edit, **bad})


class HelixTests(unittest.TestCase):
    def test_fixed_chart_rejects_another_revision_before_reading_geometry(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        with self.assertRaisesRegex(ValueError, "정점 순서"):
            mannequin_pinna.draft(b"unrelated", None)

    def test_helix_edit_preserves_caps_and_reflects_both_attributes(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        rows, cols = np.indices((328, 480))
        chart = np.stack([130 * np.sin(cols * np.pi / 240), rows, -cols * 0.3], axis=2)
        points = np.pad(chart.reshape(-1, 3), ((1, 1), (0, 0)))
        colors = np.full_like(points, 150)
        result, painted = mannequin_pinna.define_helix(points, colors)
        edited = result[1:-1].reshape(chart.shape)
        rgb = painted[1:-1].reshape(chart.shape)
        np.testing.assert_allclose(edited[:, 241:], edited[:, 239:0:-1] * [-1, 1, 1])
        np.testing.assert_allclose(rgb[:, 241:], rgb[:, 239:0:-1])
        np.testing.assert_allclose(edited[192, 131, :2], chart[192, 131, :2])
        self.assertGreater(edited[220, 161, 2], chart[220, 161, 2])
        self.assertTrue(np.all(colors == 150))


class OrbitTests(unittest.TestCase):
    def test_depth_only_edit_preserves_bridge_ears_and_symmetry(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        base = np.array(
            [
                [55, 193, 116],
                [-55, 193, 116],
                [0, 193, 124],
                [124, 215, -27],
                [67, 154, 110],
                [69, 240, 105],
            ],
            dtype=float,
        )
        edited = mannequin_pinna.shape_orbit(base)
        np.testing.assert_array_equal(edited[:, :2], base[:, :2])
        np.testing.assert_array_equal(edited[2:4], base[2:4])
        self.assertAlmostEqual(edited[0, 2], edited[1, 2])
        self.assertLess(edited[0, 2], base[0, 2])
        self.assertTrue(np.all(edited[4:, 2] > base[4:, 2]))


class MultiviewFitTests(unittest.TestCase):
    def test_solver_requires_all_views_to_improve_or_hold(self):
        from workflow.domains.modeling_studio.multiview_fit import fit_depth_weights

        def shared(t):
            return (np.arange(8) + 2 - t[0]) ** 2

        def conflicting(t):
            return np.abs(np.array([1] * 7 + [-1]) - t[0])

        self.assertTrue(np.all(shared(fit_depth_weights(shared, 1)) < shared([0])))
        np.testing.assert_array_equal(fit_depth_weights(conflicting, 1), [0])
        with self.assertRaises(ValueError):
            fit_depth_weights(lambda t: [np.nan] * 8, 1)


class EarSectionTests(unittest.TestCase):
    def test_opening_moves_rim_back_symmetrically_without_widening_edge(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        size = mannequin_pinna.RING_SIZE
        source = np.zeros((328 * size + 2, 3))
        rings = source[1:-1].reshape(-1, size, 3)
        rings[:, :, 0] = 125 * np.sin(2 * np.pi * np.arange(size) / size)
        rings[:, :, 1] = np.arange(len(rings))[:, None]
        edited = mannequin_pinna.open_concha(source)[1:-1].reshape(rings.shape)
        self.assertLess(edited[217, 143, 2], rings[217, 143, 2] - 6)
        np.testing.assert_array_equal(edited[:, 143, :2], rings[:, 143, :2])
        np.testing.assert_array_equal(edited[:, :90], rings[:, :90])
        np.testing.assert_allclose(
            edited[:, 1:240], edited[:, :240:-1] * [-1, 1, 1], atol=1e-10
        )

    def test_restore_ear_ends_keeps_open_middle(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        prior = np.array([[110.0, y, -20.0] for y in (173, 185, 217, 251, 265)])
        opened = prior + 1
        result = mannequin_pinna.preserve_ear_ends(opened, prior)
        np.testing.assert_array_equal(result[[0, 1, 3, 4]], prior[[0, 1, 3, 4]])
        np.testing.assert_array_equal(result[2], opened[2])

    def test_concha_visibility_rejects_incomplete_chart_and_cameras(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        for count, slots in [(100, 8), (157442, 7)]:
            with self.assertRaises(ValueError):
                mannequin_pinna.concha_visibility(
                    np.zeros((count, 3)), [], [{}] * slots
                )


class ProfileFitTests(unittest.TestCase):
    def test_profile_moves_nose_symmetrically_and_preserves_chin(self):
        from unittest.mock import patch

        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.array(
            [[5.0, 242.0, 145.0], [-5.0, 242.0, 145.0], [0.0, 316.0, 125.0]]
        )
        errors = np.full((2, 414), 4.0)
        with patch.object(mannequin_pinna, "profile_errors", return_value=errors):
            adjusted = mannequin_pinna.profile_fit(points, None, None, None)
        self.assertGreater(adjusted[0, 2], points[0, 2])
        self.assertEqual(adjusted[0, 2], adjusted[1, 2])
        np.testing.assert_array_equal(adjusted[2], points[2])
        np.testing.assert_array_equal(adjusted[:, :2], points[:, :2])

    def test_incomplete_profile_inputs_fail_before_rasterization(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        with self.assertRaises(ValueError):
            mannequin_pinna.profile_errors(None, None, [], None)

    def test_rim_section_preserves_front_coordinates(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.zeros((157442, 3))
        rings = points[1:-1].reshape(328, 480, 3)
        rings[:, :, 1] = np.arange(328)[:, None]
        adjusted, _ = mannequin_pinna.round_rim_section(points, np.zeros_like(points))
        np.testing.assert_array_equal(adjusted[:, :2], points[:, :2])
        self.assertGreater(np.max(np.abs(adjusted[:, 2])), 1.0)


class VisibleEyeTests(unittest.TestCase):
    def test_curve_keeps_front_projection_and_avoids_nose_and_rear(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.array(
            [
                [45.0, 193.0, 106.0],
                [-45.0, 193.0, 106.0],
                [0.0, 193.0, 133.0],
                [45.0, 193.0, -100.0],
            ]
        )
        result = mannequin_pinna.curve_visible_eye(points)
        np.testing.assert_array_equal(result[:, :2], points[:, :2])
        np.testing.assert_array_equal(result[2:], points[2:])
        self.assertEqual(result[0, 2], result[1, 2])
        self.assertGreater(result[0, 2], points[0, 2])


class EyeDomeTests(unittest.TestCase):
    def test_iris_surface_is_convex_and_has_mirrored_depth(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        heights = np.arange(-6, 7, dtype=float)
        points = np.column_stack((np.full(13, 55.0), 193 + heights, np.full(13, 105.0)))
        paired = np.vstack((points, points * [-1, 1, 1]))
        output = mannequin_pinna.fit_eye_dome(paired)
        np.testing.assert_array_equal(output[:, :2], paired[:, :2])
        np.testing.assert_array_equal(output[:13, 2], output[13:, 2])
        self.assertTrue(np.all(np.diff(output[:13, 2], n=2) < 0))


class TragusTests(unittest.TestCase):
    def test_concha_depth_and_tragus_move_opposite_directions(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        source = np.zeros((157442, 3))
        rings = source[1:-1].reshape(328, 480, 3)
        rings[220, 124] = [114, 222, -11]
        rings[220, 118] = [114, 217, 1]
        result, _ = mannequin_pinna.align_concha_and_tragus(
            source, np.zeros_like(source)
        )
        changed = result[1:-1].reshape(rings.shape)
        self.assertLess(changed[220, 124, 0], 114)
        self.assertGreater(changed[220, 118, 0], 114)
        np.testing.assert_array_equal(
            changed[220, -124], changed[220, 124] * [-1, 1, 1]
        )


class EarSectionAngleTests(unittest.TestCase):
    def test_mirrored_helix_is_measured_without_including_lobule(self):
        from unittest.mock import patch

        from workflow.domains.modeling_studio import mannequin_pinna

        normals = np.zeros((157442, 3))
        normals[:, 2] = 1
        chart = normals[1:-1].reshape(328, 480, 3)
        chart[220, -144] = [1, 0, 0]
        with patch.object(
            mannequin_pinna.modeling, "calculate_vertex_normals", return_value=normals
        ):
            result = mannequin_pinna.ear_section_angles(normals, None)
        self.assertEqual(result["helix"]["max"], 90)
        self.assertEqual(result["lobule"]["max"], 0)


class InnerFoldTests(unittest.TestCase):
    def test_symmetric_shift_keeps_eye_vertices_and_colors(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.zeros((482, 3))
        points[121] = [112, 219, -16]
        points[361] = [-112, 219, -16]
        points[39] = [54, 193, 107]
        colors = np.full_like(points, 172.0)
        adjusted, painted = mannequin_pinna.align_inner_fold(points, colors)
        np.testing.assert_array_equal(adjusted[39], points[39])
        np.testing.assert_array_equal(painted[39], colors[39])
        np.testing.assert_allclose(adjusted[121], adjusted[361] * [-1, 1, 1])
        np.testing.assert_allclose(painted[121], painted[361])
        self.assertLess(adjusted[121, 2], points[121, 2])


class EarRedistributionTests(unittest.TestCase):
    def test_bent_strip_preserves_endpoints_and_color_correspondence(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        strip = np.zeros((70, 56, 3))
        strip[:, :, 0] = np.arange(56)
        strip[:, :, 1] = np.abs(np.arange(56) - 25)
        before = strip.copy()
        tint = strip.copy()
        skin = np.zeros((328, 480, 3))
        other = skin[189:259, 371:315:-1]
        other[:] = strip + 10
        mannequin_pinna.redistribute_ear_sections(strip, tint, skin)
        np.testing.assert_allclose(strip[:, [0, -1]], before[:, [0, -1]])
        self.assertGreater(np.max(np.abs(strip - before)), 0.1)
        np.testing.assert_allclose(strip, tint)
        np.testing.assert_allclose(strip + 10, other)

    def test_collapsed_strip_fails_before_mutating_colors(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.zeros((70, 56, 3))
        tint = np.ones_like(points)
        with self.assertRaises(ValueError):
            mannequin_pinna.redistribute_ear_sections(points, tint, None)
        np.testing.assert_array_equal(tint, np.ones_like(points))


class EarFoldProjectionTests(unittest.TestCase):
    def test_projection_color_cannot_change_ear_geometry(self):
        from unittest.mock import patch

        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.zeros((157442, 3))
        projected = np.broadcast_to([90.0, 320.0, 1.0], points.shape)
        images = np.zeros((8, 414, 414, 3), dtype=np.uint8)
        with patch.object(mannequin_pinna.dc, "project", return_value=projected):
            a, dark = mannequin_pinna.refine_ear_folds(points, points, images, [{}] * 8)
            b, light = mannequin_pinna.refine_ear_folds(
                points, points, images + 240, [{}] * 8
            )
        np.testing.assert_array_equal(a, b)
        self.assertFalse(np.array_equal(dark, light))


class EarLayerTests(unittest.TestCase):
    def test_reference_layers_move_separate_axes_and_keep_mirror(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.zeros((157442, 3))
        rings = points[1:-1].reshape(328, 480, 3)
        rings[:, 110:150] = [130, 220, -30]
        rings[:, 331:371] = [-130, 220, -30]
        depths = np.zeros((8, 414, 414))
        images = np.zeros((*depths.shape, 3), dtype=np.uint8)
        with self.assertRaises(ValueError):
            mannequin_pinna.fit_ear_layers(points, points, images, depths[:7])

        def sample():
            result, _ = mannequin_pinna.fit_ear_layers(points, points, images, depths)
            chart = result[1:-1].reshape(rings.shape)
            np.testing.assert_allclose(chart[:, 125] * [-1, 1, 1], chart[:, -125])
            np.testing.assert_array_equal(chart[:, :100], rings[:, :100])
            return chart[220, 125]

        baseline = sample()
        depths[0, 218:223, 334:339] = 0.05
        front = sample()
        self.assertGreater(front[2], baseline[2])
        self.assertEqual(front[0], baseline[0])
        depths[2, 218:223, 170:175] = 0.05
        side = sample()
        self.assertGreater(side[0], front[0])
        self.assertEqual(side[2], front[2])


class ConchaPatchTests(unittest.TestCase):
    def test_disk_is_symmetric_and_does_not_edit_the_shell_outside_it(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.zeros((157442, 3))
        chart = points[1:-1].reshape(328, 480, 3)
        chart[:, 1:240, 0] = 111
        chart[:, 241:, 0] = -111
        depth = np.zeros((8, 414, 414))
        rgb = np.full((*depth.shape, 3), 128, dtype=np.uint8)
        original = points.copy()
        result, tint = mannequin_pinna.rebuild_concha(points, points, rgb, depth)
        np.testing.assert_array_equal(original, points)
        edited = result[1:-1].reshape(chart.shape)
        np.testing.assert_allclose(edited[:, 241:], edited[:, 239:0:-1] * [-1, 1, 1])
        np.testing.assert_array_equal(edited[:, 150:330], chart[:, 150:330])
        np.testing.assert_array_equal(edited[:180], chart[:180])
        self.assertGreater(edited[217, 129, 0], 120)
        self.assertGreater(tint[1 + 217 * 480 + 129, 0], 111)

    def test_missing_views_cannot_repaint_a_patch(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        with self.assertRaises(ValueError):
            mannequin_pinna.blend_ear_views(None, None, None, [], None, None)


class OuterEarLayerTests(unittest.TestCase):
    def test_both_depth_layers_contribute_without_moving_the_midline(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.zeros((157442, 3))
        chart = points[1:-1].reshape(328, 480, 3)
        chart[:, :, 1] = np.arange(328)[:, None]
        chart[:, 1:240, 0] = 128
        chart[:, 241:, 0] = -128
        masks = np.zeros((8, 414, 414), dtype=bool)
        masks[:, :, 61:353] = True
        depth = np.zeros(masks.shape)

        def layered():
            result = mannequin_pinna.layer_outer_ear(points, points, depth, masks)
            rings = result[1:-1].reshape(chart.shape)
            np.testing.assert_array_equal(rings[:, :105], chart[:, :105])
            np.testing.assert_allclose(rings[:, 241:], rings[:, 239:0:-1] * [-1, 1, 1])
            return rings

        flat = layered()
        depth[0, 211:220, 67:90] = 0.04
        front = layered()
        depth[4, 216:230, 63:81] = 0.06
        rear = layered()
        self.assertGreater(np.max(abs(front - flat)), 0.01)
        self.assertGreater(np.max(abs(rear - front)), 0.01)


class HeadFlowTests(unittest.TestCase):
    def test_reflected_point_observations_keep_centerline_and_reverse_x_only(self):
        from workflow.domains.modeling_studio import head_flow

        equations = np.zeros((328 * 480 + 2, 3, 4))
        equations[1:3, :, :3] = np.eye(3)
        equations[1:3, :, 3] = [2, 3, 4]
        shift = head_flow.displacement(equations)
        self.assertEqual(shift[0, 0, 0], 0)
        self.assertGreater(shift[0, 1, 0], 0)
        np.testing.assert_allclose(shift[0, -1], shift[0, 1] * [-1, 1, 1])
        np.testing.assert_array_equal(shift[1:], 0)

    def test_calibration_requires_all_eight_views(self):
        from workflow.domains.modeling_studio import head_flow

        with self.assertRaises(ValueError):
            head_flow.view_equations(None, None, None, [{}] * 7, None)


class ProfileDomeTests(unittest.TestCase):
    def test_profile_shape_keeps_front_and_does_not_move_hidden_side(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        points = np.array(
            [
                [55.0, 193, 104],
                [-55, 193, 104],
                [0, 193, 130],
                [55, 193, -100],
                [50, 270, 112],
                [124, 180, -10],
            ]
        )
        original = points.copy()
        shaped = mannequin_pinna.fit_profile_dome(points)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(shaped[:, :2], points[:, :2])
        np.testing.assert_array_equal(shaped[2:], points[2:])
        self.assertNotEqual(shaped[0, 2], points[0, 2])
        self.assertEqual(shaped[0, 2], shaped[1, 2])


class LidShapeTests(unittest.TestCase):
    def test_outer_corner_motion_preserves_pupil_color_and_position(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        xyz = np.zeros((328 * 480 + 2, 3))
        xyz[1:4] = [[55, 193, 103], [82, 192, 90], [-82, 192, 90]]
        rgb = np.full_like(xyz, 210)
        rgb[1] = [45, 25, 15]
        edited, color = mannequin_pinna.refine_lid_and_sclera(xyz, rgb)
        np.testing.assert_array_equal(color[1], rgb[1])
        np.testing.assert_allclose(edited[1], xyz[1], atol=1e-8)
        np.testing.assert_array_equal(edited[:, :2], xyz[:, :2])
        self.assertLess(edited[2, 2], xyz[2, 2])
        self.assertEqual(edited[2, 2], edited[3, 2])


class HelixShapeTests(unittest.TestCase):
    def test_rim_relief_is_symmetric_and_leaves_face_unchanged(self):
        from workflow.domains.modeling_studio import mannequin_pinna

        xyz = np.zeros((328 * 480 + 2, 3))
        middle = 1 + 220 * 480
        pair = [middle + 136, middle + 344]
        xyz[pair] = [[132, 220, -45], [-132, 220, -45]]
        rgb = np.full_like(xyz, 180)
        edited, color = mannequin_pinna.sculpt_helix(xyz, rgb)
        self.assertNotEqual(edited[pair[0], 2], xyz[pair[0], 2])
        np.testing.assert_allclose(edited[pair[0]], edited[pair[1]] * [-1, 1, 1])
        np.testing.assert_array_equal(color[pair[0]], color[pair[1]])
        np.testing.assert_allclose(edited[middle], xyz[middle], atol=1e-10)
        np.testing.assert_array_equal(color[middle], rgb[middle])


class VisibleEarLayerTests(unittest.TestCase):
    def test_only_visible_front_samples_move_symmetric_pair(self):
        from unittest.mock import patch

        from workflow.domains.modeling_studio import mannequin_pinna as pin

        xyz = np.zeros((328 * 480 + 2, 3))
        middle = 1 + 220 * 480
        pair = [middle + 130, middle + 350]
        depths = np.zeros((8, 414, 414))
        masks = np.zeros_like(depths, dtype=bool)
        masks[0, 200:220, 60:80] = True
        actual = np.zeros((620, 414))
        visible = np.zeros_like(actual, dtype=bool)
        visible[303:323, 60:80] = True
        ids = np.full((400, 3), pair[0])
        samples = actual, visible, ids, np.full(ids.shape, 1 / 3)
        with patch.object(pin.dc, "rasterize", return_value=samples):
            result = pin.trace_ear_layers(xyz, None, depths, masks, [{}] * 8)
        self.assertGreater(result[pair[0], 2], 0)
        np.testing.assert_allclose(result[pair[0]], result[pair[1]])
        np.testing.assert_array_equal(result[:, :2], xyz[:, :2])
        np.testing.assert_array_equal(result[middle], xyz[middle])


class ConchaTraceTests(unittest.TestCase):
    def test_dark_line_stays_inside_each_registered_window(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        sheet = np.full((8, 414, 414, 3), 200, dtype=np.uint8)
        for slot, (start, end) in pin.GROOVE_WINDOWS.items():
            sheet[slot, :, start + 4, 1] = 48
            sheet[slot, :, end, 1] = 0
        lines = pin.groove_lines(sheet)
        self.assertEqual(set(lines), {0, 1, 2, 6, 7})
        for slot, values in lines.items():
            self.assertEqual(values.shape, (45,))
            np.testing.assert_allclose(values, pin.GROOVE_WINDOWS[slot][0] + 4)


class NoseLipProfileTests(unittest.TestCase):
    def test_symmetric_wings_and_lower_lip_preserve_nose_tip_and_ears(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        points = np.array(
            [
                [0, 245, 159],
                [16, 249, 146],
                [-16, 249, 146],
                [0, 298, 132],
                [135, 222, -44],
                [0, 288, -140],
            ],
            dtype=float,
        )
        colors = np.full_like(points, 180)
        result, tint = pin.refine_nose_lips(points, colors)
        np.testing.assert_array_equal(result[:, :2], points[:, :2])
        np.testing.assert_array_equal(result[[0, 4, 5]], points[[0, 4, 5]])
        np.testing.assert_array_equal(tint[4:], colors[4:])
        self.assertGreater(result[1, 2], points[1, 2])
        self.assertEqual(result[1, 2], result[2, 2])
        self.assertGreater(result[3, 2], points[3, 2])


class LipFoldTests(unittest.TestCase):
    def test_lip_walls_stay_ordered_and_back_of_head_is_locked(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        xyz = np.zeros((328 * 480 + 2, 3))
        grid = xyz[1:-1].reshape(328, 480, 3)
        grid[:, 0, 1] = 286.5 + (np.arange(328) - 273) * 1.33
        grid[:, 0, 2] = 136
        grid[:, 240, 2] = -130
        sheet = np.full((8, 414, 414, 3), 180, dtype=np.uint8)
        sheet[0, 287, :, 1] = 70
        result, colors = pin.fold_lip_seam(xyz, np.full_like(xyz, 150), sheet)
        edited = result[1:-1].reshape(grid.shape)
        self.assertTrue(np.all(np.diff(edited[:, 0, 1]) > 0))
        self.assertLess(edited[273, 0, 2], edited[272, 0, 2])
        self.assertLess(edited[273, 0, 2], edited[274, 0, 2])
        np.testing.assert_array_equal(edited[:, 240], grid[:, 240])
        self.assertLess(colors[1 + 273 * 480, 1], 150)


class PortraitFitTests(unittest.TestCase):
    def test_reject_incomplete_cameras_before_sculpting(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        with self.assertRaises(ValueError):
            pin.refine_portrait(None, None, None, None, [{}] * 7, None)


class EarAttachmentTests(unittest.TestCase):
    def test_rounding_keeps_face_locked_and_both_lobes_mirrored(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        points = np.zeros((328 * 480 + 2, 3))
        grid = points[1:-1].reshape(328, 480, 3)
        grid[:, 1:240, 0] = 120
        grid[:, 241:, 0] = -120
        colors = np.full_like(points, 150)
        edited, tint = pin.round_ear_attachment(points, colors)
        result = edited[1:-1].reshape(grid.shape)
        np.testing.assert_array_equal(result[:, :99], grid[:, :99])
        np.testing.assert_allclose(result[:, 241:], result[:, 239:0:-1] * [-1, 1, 1])
        self.assertNotEqual(result[241, 132, 1], grid[241, 132, 1])
        np.testing.assert_array_equal(tint[:480], colors[:480])


class RearFoldTests(unittest.TestCase):
    def test_rear_fold_and_ear_rim_use_distinct_sources(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        self.assertIs(
            pin.SCULPT_BY_HASH[pin.ROUND_ATTACHMENT_HASH], pin.separate_rear_folds
        )
        self.assertIs(pin.SCULPT_BY_HASH[pin.ATTACHMENT_HASH], pin.round_projected_rim)


class SubmentalCurveTests(unittest.TestCase):
    def test_center_offset_is_local_and_identical_on_both_sides(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        points = np.zeros((328 * 480 + 2, 3))
        grid = points[1:-1].reshape(328, 480, 3)
        grid[:, :, 1:] = [340, 97]
        grid[:, 12, 0] = 14
        grid[:, -12, 0] = -14
        edited, _ = pin.fit_submental_curve(points, points.copy())
        result = edited[1:-1].reshape(grid.shape)
        self.assertGreater(result[312, 0, 1], result[312, 12, 1])
        self.assertEqual(result[312, 12, 1], result[312, -12, 1])
        np.testing.assert_array_equal(result[:270], grid[:270])
        np.testing.assert_array_equal(result[322:], grid[322:])


class BrowArcTests(unittest.TestCase):
    def test_brow_paint_keeps_inner_hairs_eyes_and_surface(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        points = np.zeros((328 * 480 + 2, 3))
        points[1:-1, 1] = np.repeat(np.arange(328), 480)
        colors = np.full_like(points, 190)
        result, tint = pin.brow_arc(points, colors)
        np.testing.assert_array_equal(result, points)
        chart = tint[1:-1].reshape(328, 480, 3)
        np.testing.assert_array_equal(chart[:, :49], 190)
        np.testing.assert_array_equal(chart[170:], 190)
        self.assertLess(chart[151, 70, 1], 105)
        np.testing.assert_allclose(chart[151, 70], chart[151, -70])


class IrisDepthTests(unittest.TestCase):
    def test_eye_profile_preserves_paint_and_frontal_positions(self):
        from workflow.domains.modeling_studio import mannequin_pinna as pin

        source = np.array(
            [[48.0, 180.0, 105.0], [-48.0, 180.0, 105.0], [48.0, 180.0, -90.0]]
        )
        colors = np.full_like(source, 125)
        result, paint = pin.refine_iris_profile(source, colors)
        np.testing.assert_array_equal(source[:, :2], result[:, :2])
        np.testing.assert_array_equal(source[2], result[2])
        self.assertGreater(result[0, 2], source[0, 2])
        self.assertEqual(result[0, 2], result[1, 2])
        np.testing.assert_array_equal(colors, paint)


class IndependentGlobeTests(unittest.TestCase):
    def test_spheres_have_distinct_centers_and_opposite_winding_order(self):
        from workflow.domains.modeling_studio import mannequin_socket as socket

        left, faces, colors = socket.globe(1)
        right, mirrored, tint = socket.globe(-1)
        np.testing.assert_allclose(left * [-1, 1, 1], right)
        np.testing.assert_allclose(
            np.linalg.norm(left - socket.EYE_CENTER, axis=1), socket.EYE_RADIUS
        )
        np.testing.assert_array_equal(faces[:, ::-1], mirrored)
        np.testing.assert_array_equal(colors, tint)
        self.assertGreater(left[:, 0].min(), 0)

    def test_unknown_baseline_is_rejected_before_editing(self):
        from workflow.domains.modeling_studio import mannequin_socket as socket

        with self.assertRaises(ValueError):
            socket.split_eyes(b"")


class GlobeClearanceTests(unittest.TestCase):
    def test_rotation_checks_triangle_interior_and_edges(self):
        from workflow.domains.modeling_studio.mannequin_socket import rotation_clearance

        head = np.array([[-2.0, -2.0, 2.0], [2.0, -2.0, 2.0], [0.0, 2.0, 2.0]])
        faces = np.array([[0, 1, 2]])
        for y, gap in [(0.0, 1.0), (-4.0, np.sqrt(8) - 1)]:
            pivot = np.array([0.0, y, 0.0])
            eye = np.array([[0.0, y, 1.0]])
            self.assertAlmostEqual(rotation_clearance(head, faces, eye, pivot), gap)


class LidCoordinatesTests(unittest.TestCase):
    def test_socket_mask_and_rear_exclusion(self):
        from workflow.domains.modeling_studio import mannequin_socket as socket

        points = np.array(
            [[57.0, 193.0, 100.0], [-57.0, 193.0, 100.0], [57.0, 193.0, -70.0]]
        )
        _, _, signed = socket.lid_coordinates(points)
        np.testing.assert_array_equal(signed, [1, 1, -1])
        with self.assertRaises(ValueError):
            socket.render_eye_details(None, None, None, [{}] * 8, scale=5)


class WholeHeadInputTests(unittest.TestCase):
    def test_inference_uses_full_tiles_and_rejects_replaced_pixels(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        import cv2

        tile = np.full((80, 80, 3), 255, np.uint8)
        tile[5:75, 10:70] = [200, 150, 98]
        tile[35:40, 12:67] = [166, 135, 83]
        image = np.tile(tile, (2, 4, 1))
        expected, _ = head_sheet.split_sheet(image)
        calls = []

        def infer(processor, model, frame, *, device):
            calls.append(frame.copy())
            return frame[:, :, 0].astype(float), None

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "reference.png"
            out = Path(folder) / "depth"
            cv2.imwrite(str(source), image[:, :, ::-1])
            with (
                patch.object(
                    head_sheet.estimator,
                    "prepare_mono_estimator",
                    return_value=(None, None),
                ),
                patch.object(
                    head_sheet.estimator, "infer_mono_depth", side_effect=infer
                ),
            ):
                head_sheet.prepare_sheet(source, out, "cpu")
            np.testing.assert_array_equal(calls, expected)
            with np.load(out / head_sheet.ARCHIVE) as archive:
                head_sheet.validate_full_sheet(source, archive)
                changed = dict(archive)
            changed["rgb"][1, :30] = 0
            with self.assertRaises(ValueError):
                head_sheet.validate_full_sheet(source, changed)
            image[:10, 12:20] = [200, 150, 98]
            with self.assertRaises(ValueError):
                head_sheet.split_sheet(image)
