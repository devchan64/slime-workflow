"""초기 이륜과 후기 이륜의 입력 해시가 서로 덮이지 않는지 확인한다."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from workflow.domains.modeling_studio import head_replay, mannequin_pinna as pinna


class HeadReplayTest(unittest.TestCase):
    def test_distinct_helix_inputs(self):
        early = "4ae5d820b3f99b678d996d6614af24b979c2c40522c0f7387fd00f6340752078"
        late = "bdf8b04d1b007f014eaf6e35418c373879cecccc524d4c1f73f131902f7e599d"
        self.assertIs(pinna.SCULPT_BY_HASH[early], pinna.define_antihelix)
        self.assertEqual(pinna.HELIX_HASH, late)
        self.assertNotIn(late, pinna.SCULPT_BY_HASH)

    def test_wrong_reference_stops_before_loading_archive(self):
        with TemporaryDirectory() as folder:
            reference = Path(folder) / "reference.png"
            reference.write_bytes(b"other")
            with self.assertRaisesRegex(ValueError, "원화"):
                head_replay.rebuild(reference, Path(folder) / "missing.npz")

    def test_reject_unrelated_draft_before_model_edit(self):
        with self.assertRaises(ValueError):
            head_replay._apply_draft(
                b"", {"edits": [{"part": 0, "operation": "other"}]}
            )


class ReplayLidTest(unittest.TestCase):
    def test_unrecognized_rig_stops_before_indexing_socket(self):
        from unittest.mock import patch
        from workflow.domains.modeling_studio import replay_lids

        with patch.object(replay_lids.ocular_rig, "build", return_value=b"other"):
            with self.assertRaisesRegex(ValueError, "안와"):
                replay_lids.build(b"other")

    def test_contact_rows_close_without_collapsing_depth(self):
        from workflow.domains.modeling_studio import replay_lids
        import numpy as np

        rim = np.array(
            [[20, 829, 70], [35, 838, 69], [50, 831, 65], [35, 821, 68]], float
        )
        original = rim.copy()
        opened, closed = [
            replay_lids._layers(rim, w).reshape(31, 4, 3)
            for w in (replay_lids.NEUTRAL, 1)
        ]
        self.assertLess(np.ptp(closed[15, [1, 3], 1]), np.ptp(opened[15, [1, 3], 1]))
        self.assertTrue((closed[15, :, 2] > closed[16, :, 2]).all())
        np.testing.assert_array_equal(original, rim)


class ReplayMouthTest(unittest.TestCase):
    def test_wrong_source_is_rejected_before_cut(self):
        from workflow.domains.modeling_studio import replay_mouth

        with self.assertRaisesRegex(ValueError, "입술 경계"):
            replay_mouth.build(b"wrong mesh")

    def test_jaw_influence_separates_lips_and_preserves_eyes(self):
        import numpy as np
        from workflow.domains.modeling_studio import replay_mouth as mouth

        points = np.tile([0.0, 830.0, 64.0], (mouth.SEAM_CENTER + mouth.STRIDE * 19, 1))
        rim = np.array([mouth.SEAM_CENTER, len(points) - 1])
        weights = mouth._jaw_weights(points, rim, np.array([1.0, -1.0]))
        self.assertEqual(weights[0], 0)
        np.testing.assert_allclose(weights[rim], [0.03, 0.97])
        self.assertTrue(np.all((0 <= weights) & (weights <= 1)))

    def test_closed_tongue_and_teeth(self):
        from workflow.domains.modeling_studio import replay_mouth, dentition, surface

        parts = dentition.arch_parts()
        self.assertEqual(
            set(parts), {"UpperTeeth", "LowerTeeth", "UpperGums", "LowerGums"}
        )
        for points, faces in [*parts.values(), replay_mouth._tongue()]:
            metrics = surface.surface_data(points / 1000, faces)[0]
            for field in ("boundary", "winding", "nonManifold", "badFaces"):
                self.assertEqual(metrics[field], 0)


class GazeReplayTest(unittest.TestCase):
    def test_reject_unverified_rig(self):
        from workflow.domains.modeling_studio import replay_gaze

        with self.assertRaises(ValueError):
            replay_gaze.build(b"wrong rig")

    def test_reject_invalid_geometry_before_parsing(self):
        import hashlib
        from unittest.mock import patch
        from workflow.domains.modeling_studio import replay_gaze

        source = b"fixture"
        with patch.object(replay_gaze, "SOURCE_HASH", hashlib.sha256(source).hexdigest()):
            for kwargs in (dict(radius=0), dict(center=(0, 0, 0)), dict(iris_radius=1)):
                with self.assertRaises(ValueError):
                    replay_gaze.build(source, **kwargs)
