import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from workflow.domains.modeling_studio import geometry, modeling, ocular_rig


class OcularRigTests(unittest.TestCase):
    def setUp(self):
        model = geometry.StudioBinaryModel()
        globe = np.vstack([np.eye(3), -np.eye(3)])
        faces = np.array(
            [
                [0, 1, 2],
                [0, 2, 4],
                [0, 4, 5],
                [0, 5, 1],
                [3, 2, 1],
                [3, 4, 2],
                [3, 5, 4],
                [3, 1, 5],
            ]
        )
        for name, scale in [
            ("Head", 0.3),
            ("EyePositiveX", 0.02),
            ("EyeNegativeX", 0.02),
        ]:
            modeling.append_mesh_geometry(model, name, globe * scale, faces, [1] * 4)
        self.source = model.serialize_binary_model()
        self.parameters = ([0.035, 0, 0.04], 0.018, 0.009)

    def test_independent_rotation_and_neutral(self):
        data = ocular_rig.build(self.source, *self.parameters)
        model = geometry.parse_binary_model(data)
        parts = list(model.collect_mesh_parts())
        tr, rot = model.default_local_transforms()
        rot[model.names["Eye_L"]] = Rotation.from_euler(
            "y", 12, degrees=True
        ).as_matrix()
        world = model.calculate_world_transforms(tr, rot)
        for i, (node, prim, points, _) in enumerate(parts[1:]):
            transforms = model.calculate_vertex_matrices(node, prim, world)
            moved = (transforms[:, :3, :3] @ points[:, :, None])[:, :, 0] + transforms[
                :, :3, 3
            ]
            center = np.array([0.035 * (-1) ** i, 0, 0.04])
            np.testing.assert_allclose(
                np.linalg.norm(moved - center, axis=1), 0.018, atol=1e-7
            )
            if i:
                np.testing.assert_allclose(moved, points, atol=1e-7)
            else:
                self.assertGreater(moved[2, 0] - points[2, 0], 0.003)
        with self.assertRaises(ValueError):
            ocular_rig.build(data, *self.parameters)

    def test_invalid_sizes(self):
        for radius in [0.009, 0.04, float("nan")]:
            with self.assertRaises(ValueError):
                ocular_rig.build(self.source, [0.035, 0, 0.04], radius, 0.009)

    def test_preserve_socket_with_existing_spheres(self):
        model = geometry.parse_binary_model(self.source)
        for index, sign in enumerate((1, -1), 1):
            model.nodes[index][geometry.NODE_POSITION_FIELD] = [0.035 * sign, 0, 0.04]
        source = model.serialize_binary_model()
        data = ocular_rig.bind_existing_globes(source, 0.009)
        saved = geometry.parse_binary_model(data)
        np.testing.assert_array_equal(
            ocular_rig.surface.read_part(model, 0)[2],
            ocular_rig.surface.read_part(saved, 0)[2],
        )
        model.nodes[2][geometry.NODE_POSITION_FIELD][0] = -0.04
        with self.assertRaises(ValueError):
            ocular_rig.bind_existing_globes(model.serialize_binary_model(), 0.009)

    def test_refit_keeps_neutral_skin_matrices_at_identity(self):
        from scripts import head_blink_preview as blink

        source = ocular_rig.build(self.source, *self.parameters)
        model = geometry.parse_binary_model(source)
        p, f = ocular_rig.surface.read_part(model, 0)[2:4]
        blink.refit_globes(model, p, p.copy(), f, 52, 19)
        saved = geometry.parse_binary_model(model.serialize_binary_model())
        world = saved.calculate_world_transforms()
        for index, (node, prim, points, _) in enumerate(
            list(saved.collect_mesh_parts())[1:]
        ):
            matrices = saved.calculate_vertex_matrices(node, prim, world)
            np.testing.assert_allclose(
                matrices, np.broadcast_to(np.eye(4), matrices.shape), atol=1e-7
            )
            center = np.array([0.035 * (-1) ** index, 0, 0.052])
            np.testing.assert_allclose(
                np.linalg.norm(points - center, axis=1), 0.019, atol=1e-7
            )

    def test_existing_lashes_remain_static_and_paired(self):
        model = geometry.parse_binary_model(self.source)
        for index, sign in enumerate((1, -1), 1):
            model.nodes[index][geometry.NODE_POSITION_FIELD] = [0.035 * sign, 0, 0.04]
        points = np.eye(3) * 0.01
        for i, name in enumerate(ocular_rig.LASH_NAMES):
            modeling.append_mesh_geometry(
                model, name, points, np.array([[0, 1, 2]]), [1] * 4
            )
            if i == 0:
                with self.assertRaises(ValueError):
                    ocular_rig.bind_existing_globes(
                        model.serialize_binary_model(), 0.009
                    )
        data = ocular_rig.bind_existing_globes(model.serialize_binary_model(), 0.009)
        saved = geometry.parse_binary_model(data)
        for node, _, vertices, _ in list(saved.collect_mesh_parts())[3:]:
            self.assertNotIn(ocular_rig.SKIN, saved.nodes[node])
            np.testing.assert_allclose(vertices, points)
