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
