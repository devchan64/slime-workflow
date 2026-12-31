"""실제 직렬화한 GLB에서 키 구간, 관통 발생·회복 및 웨이트를 확인한다."""

import unittest

import numpy as np

from workflow.domains.modeling_studio import (
    animation,
    geometry,
    mannequin,
    modeling,
    motion_review,
)


class MotionReviewTests(unittest.TestCase):
    def clip(self):
        model = geometry.StudioBinaryModel()
        for name, points in (
            ("Base", [[0, 0, 0], [1, 0, 0], [0, 1, 0]]),
            ("Moving", [[0.2, 0.2, 1], [0.2, 0.2, 3], [0.7, 0.7, 2]]),
        ):
            modeling.append_mesh_geometry(
                model, name, np.array(points), np.array([[0, 1, 2]]), [1, 1, 1, 1]
            )
        pos, rot = (
            np.repeat(x[None], 3, axis=0) for x in model.default_local_transforms()
        )
        pos[1, 1, 2] = -2
        animation.append_animation_clip(model, "test", pos, rot, [1])
        return geometry.parse_binary_model(model.serialize_binary_model())

    def test_collision_only_on_middle_key(self):
        result = motion_review.review(self.clip(), {})
        self.assertEqual(result["flaggedKeys"], [1])
        self.assertEqual(result["uniquePoses"], 2)
        self.assertEqual(result["frames"][1]["newPenetrations"][0]["parts"], [0, 1])
        self.assertEqual(result["frames"][2]["key"], 2)
        self.assertFalse(result["frames"][2]["newPenetrations"])

    def test_linear_bounds_and_unsupported_sampler(self):
        model = self.clip()
        sampler = model.document["animations"][0]["samplers"][0]
        sampler["interpolation"] = "LINEAR"
        result = motion_review.review(model, {"start": 1, "end": 2})
        self.assertFalse(result["completeClip"])
        self.assertEqual(result["flaggedKeys"], [1])
        for request in ({"start": -1}, {"end": 4}, {"clip": -1}):
            with self.assertRaises(ValueError):
                motion_review.review(model, request)
        sampler["interpolation"] = "CUBICSPLINE"
        with self.assertRaises(ValueError):
            motion_review.review(model, {})

    def test_bend_returns_and_anchors_feet(self):
        model = modeling.create_humanoid_model()
        mannequin.append_bend(model, 90)
        _, _, pos, rot = motion_review.sample_clip(model, {})
        matrices = model.calculate_world_transforms(pos, rot)
        foot = matrices[:, model.names["LeftFoot"], :3, 3]
        np.testing.assert_allclose(
            foot, np.broadcast_to(foot[0], foot.shape), atol=1e-6
        )
        np.testing.assert_allclose(matrices[0], matrices[-1], atol=1e-6)
        with self.assertRaises(ValueError):
            mannequin.bind(model, {})

    def test_deformation_and_normalization(self):
        v = np.eye(3)
        f = np.array([[0, 1, 2]])
        self.assertIsNone(motion_review.deformation(v, v + 1, f))
        self.assertEqual(motion_review.deformation(v, 2 * v, f)["strainedFaces"], 1)
        for name in ["Thigh_L", "UpperArm_R", "Forearm_R", "Shin_L"]:
            _, weights = mannequin.weights_for_part(
                name, v, modeling.DEFAULT_BODY_JOINTS
            )
            np.testing.assert_allclose(weights.sum(1), 1)
            self.assertTrue(np.all(weights >= 0))
