"""제작 중간 검수의 재현성과 대칭 편집의 실패 조건."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import animation, modeling, production, surface


class ProductionTests(unittest.TestCase):
    def test_positive_side_and_center_are_replayed_without_changing_input(self):
        points = np.array([[1., 2., 3.], [-1., 2., 3.], [0., 1., 0.]])
        candidate = points.copy()
        candidate[0] += [.01, .02, .03]
        candidate[2, 1] += .02
        result = surface.mirror_offsets(points, candidate)
        np.testing.assert_allclose(result[1], [-1.01, 2.02, 3.03])
        np.testing.assert_allclose(result[2], candidate[2])
        np.testing.assert_array_equal(candidate[1], points[1])

    def test_center_crossing_ambiguous_and_unpaired_edits_fail(self):
        for x, index, value in [
            ([1., -1.], 0, -.1), ([0.], 0, .1), ([1., -1.], 1, -.9),
            ([1., -1., -1.], 0, 1.1), ([1., -2.], 0, 1.1)
        ]:
            points = np.zeros((len(x), 3))
            points[:, 0] = x
            edited = points.copy()
            edited[index, 0] = value
            with self.assertRaises(ValueError):
                surface.mirror_offsets(points, edited)

    def test_motion_windows_cover_tail_and_limit_preview(self):
        model = modeling.create_humanoid_model()
        pos, rot = (np.repeat(v[None], 65, axis=0) for v in model.default_local_transforms())
        animation.append_animation_clip(model, "sample", pos, rot, [1])
        plan = production.motion_plan(model)[0]
        self.assertEqual([(w["start"], w["end"]) for w in plan["windows"]], [(0, 32), (32, 64), (64, 65)])
        with self.assertRaises(ValueError):
            production.check_poses(model, [dict(clip=0, key=1)] * 4)

    def test_revision_pair_uses_one_alignment_and_reports_missing_outline(self):
        source = modeling.create_humanoid_model().serialize_binary_model()
        previous = modeling.create_humanoid_model()
        previous.document["extras"] = {"version": 2}
        old = dict(mean=.96, views=[dict(view=0, iou=.96, regions=dict(arm=dict(meanAbsPx=2), ear=None))])
        new = dict(mean=.95, views=[dict(view=0, iou=.95, regions=dict(arm=dict(meanAbsPx=1), ear=None))])
        with TemporaryDirectory() as directory, patch.object(
            production.frozen_review, "aligned_masks", return_value=[]
        ) as align, patch.object(production.frozen_review, "measure", side_effect=[new, old]):
            result = production.review(Path(directory), source, dict(baseline=1), 2,
                                       lambda root, rev: previous.serialize_binary_model(), lambda root, rev: (source, b"png", []))
        align.assert_called_once()
        self.assertEqual(result["compareTo"], 2)
        self.assertFalse(result["silhouetteFloorMet"])
        self.assertEqual(result["regions"][0]["deltaPx"], -1)
        self.assertIsNone(result["regions"][1]["deltaPx"])

    def test_isolated_edit_rejects_body_and_animation_changes(self):
        import copy

        before = modeling.create_humanoid_model()
        after = copy.deepcopy(before)
        production.verify_isolated_edit(before, after, 0)
        after.document["animations"] = [{"channels": []}]
        with self.assertRaises(ValueError):
            production.verify_isolated_edit(before, after, 0)
        after = copy.deepcopy(before)
        after.binary[0] ^= 1
        with self.assertRaises(ValueError):
            production.verify_isolated_edit(before, after, 0)
        after = copy.deepcopy(before)
        after.document["meshes"][1]["primitives"][0]["material"] = 999
        with self.assertRaises(ValueError):
            production.verify_isolated_edit(before, after, 0)

    def test_face_window_iou_is_independent_of_body(self):
        ref = np.zeros((40, 40), bool)
        ref[5:15, 5:15] = True
        candidate = ref.copy()
        candidate[5:15, 14] = False
        candidate[22:38, 5:35] = True
        result = production.frozen_review.region_errors(candidate, ref, dict(face=[0, 0, 20, 20]))
        self.assertAlmostEqual(result["face"]["iou"], .9)
