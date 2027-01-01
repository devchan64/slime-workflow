import hashlib
import unittest

import numpy as np

from workflow.domains.modeling_studio import candidate_batch, shape_evidence
from workflow.domains.modeling_studio.geometry import StudioBinaryModel
from workflow.domains.modeling_studio.modeling import append_mesh_geometry
from workflow.tests.test_modeling_surface import sheet


class CandidateBatchTests(unittest.TestCase):
    def setUp(self):
        model = StudioBinaryModel()
        p, f = sheet()
        append_mesh_geometry(model, "Face", p, f, [1] * 4)
        self.source = model.serialize_binary_model()
        self.request = dict(part=0, sourceHash=hashlib.sha256(self.source).hexdigest())
        self.edit = dict(
            part=0,
            operation="arapDeform",
            regionCorrespondence=dict(indices=[144], positions=[[0, 0, 0]]),
            radius=0.04,
        )

    def test_failed_trial_does_not_poison_next(self):
        other = dict(
            self.edit,
            regionCorrespondence=dict(indices=[144], positions=[[0.001, 0, 0]]),
        )
        trials = dict(first=self.edit, bad=dict(self.edit, radius=-1), second=other)
        result = candidate_batch.screen(
            self.source, dict(self.request, candidateBatch=trials)
        )
        self.assertEqual(result["systemPreparations"], 1)
        self.assertIn("error", result["candidates"]["bad"])
        self.assertFalse(result["safeToApply"])
        self.assertNotIn("candidateHash", result)
        for key in ("second", "first"):
            single = candidate_batch.screen(
                self.source, dict(self.request, candidateBatch={key: trials[key]})
            )
            self.assertEqual(result["candidates"][key], single["candidates"][key])

    def test_rebuild_and_source_protection(self):
        trials = dict(first=self.edit, second=dict(self.edit, radius=0.03))
        request = dict(self.request, candidateBatch=trials)
        result = candidate_batch.screen(self.source, request)
        self.assertEqual(result["systemPreparations"], 2)
        for changed in (dict(sourceHash="mismatch"), dict(edits=[self.edit])):
            with self.assertRaises(ValueError):
                candidate_batch.screen(self.source, dict(request, **changed))

    def test_flat_painted_stripe_is_not_a_groove(self):
        mask = np.ones((5, 6), bool)
        depth = np.zeros(mask.shape)
        normals = np.zeros((*mask.shape, 3))
        normals[:, :, 2] = 1
        corners = np.repeat(np.arange(mask.size)[:, None], 3, axis=1)
        weights = np.ones_like(corners) / 3
        colors = np.zeros((5, 6, 3))
        colors[:, 3:] = 200
        projection = (depth, mask, normals, None, corners, weights)
        _, flags = shape_evidence.color_edges(colors.reshape(-1, 3), projection)
        self.assertTrue(flags[:, 2:4].all())
        self.assertFalse(flags[:, 0].any())
        depth[:, 3:] = 5
        _, flags = shape_evidence.color_edges(colors.reshape(-1, 3), projection)
        self.assertFalse(flags.any())


class RegionTrialTests(unittest.TestCase):
    def setUp(self):
        from workflow.domains.modeling_studio.region_trial import RegionTrial

        self.points = np.array(
            [
                [0.08, 0.81, 0],
                [-0.08, 0.81, 0],
                [0, 0.74, 0.06],
                [0.07, 0.82, 0],
                [-0.07, 0.82, 0],
            ]
        )
        self.trial = RegionTrial(
            self.points,
            sourceHash="hash",
            bounds=[[0.06, 0.78, -0.04], [0.1, 0.85, 0.01]],
            protected=[3],
            edit=dict(
                regionCorrespondence=dict(indices=[0], positions=[[0.082, 0.81, 0]])
            ),
        )

    def test_reject_jaw_and_locked_partner_motion(self):
        for index in [2, 3, 4]:
            changed = self.points.copy()
            changed[index, 1] += 0.001
            with self.assertRaisesRegex(ValueError, "보호 영역"):
                self.trial.verify(changed)

    def test_reject_unilateral_and_allow_bilateral(self):
        changed = self.points.copy()
        changed[0, 0] += 0.001
        with self.assertRaisesRegex(ValueError, "대칭"):
            self.trial.verify(changed)
        changed[1, 0] -= 0.001
        self.trial.verify(changed)

    def test_strength_relative_to_baseline(self):
        for bad in [True, -1, 2.01, np.nan]:
            with self.assertRaises(ValueError):
                self.trial.expand(dict(strength=bad))
        for strength in [1.25, 0, 0.5]:
            pair = self.trial.expand(dict(strength=strength))["regionCorrespondence"]
            self.assertAlmostEqual(pair["positions"][0][0], 0.08 + strength * 0.002)
