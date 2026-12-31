import unittest

import numpy as np

from workflow.domains.modeling_studio import frozen_review, surface


class FixedReviewTests(unittest.TestCase):
    def test_signed_edges_and_missing_contour(self):
        reference = np.zeros((32, 32), bool)
        reference[4:25, 6:17] = True
        candidate = reference.copy()
        candidate[4:25, 17:19] = True
        boxes = dict(right=[12, 9, 24, 20], interior=[9, 9, 12, 20])
        report = frozen_review.region_errors(candidate, reference, boxes)
        self.assertEqual(report["right"]["biasPx"], 2)
        self.assertEqual(report["right"]["meanAbsPx"], 2)
        self.assertIsNone(report["interior"])
        reverse = frozen_review.region_errors(reference, candidate, boxes)
        self.assertEqual(reverse["right"]["biasPx"], -2)
        with self.assertRaises(ValueError):
            frozen_review.region_errors(candidate, reference, dict(invalid=[-1, 0, 5, 5]))

    def test_displacement_is_sparse_and_checked(self):
        points = np.zeros((4, 3))
        edit = dict(indices=[0, 2], offsets=[[0, .01, 0], [.02, 0, 0]])
        result = surface.displace_vertices(points, edit)
        self.assertEqual(result[2, 0], .02)
        self.assertFalse(result[[1, 3]].any())
        self.assertFalse(points.any())
        for indices in ([-1, 2], [0, 0], [2, 1], [1, 4], [False, True], [0]):
            with self.assertRaises(ValueError):
                surface.displace_vertices(points, dict(edit, indices=indices))
        for offset in (.051, np.inf, np.nan):
            with self.assertRaises(ValueError):
                surface.displace_vertices(points, dict(indices=[0], offsets=[[0, 0, offset]]))

    def test_missing_or_changed_baseline_is_rejected(self):
        import hashlib
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = root / "inputs"
            inputs.mkdir()
            with self.assertRaises(ValueError):
                frozen_review.inspect(root, b"", {}, None)
            source = b"baseline"
            metadata = dict(revision=1, modelSHA256=hashlib.sha256(source).hexdigest(),
                            referenceSHA256=hashlib.sha256(b"original").hexdigest())
            (inputs / "baseline.json").write_text(json.dumps(metadata))
            (inputs / "reference.png").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "변경"):
                frozen_review.inspect(root, b"", {}, lambda path, revision: source)
