import unittest
from types import SimpleNamespace

from scripts import head_expression_preview as preview


class ExpressionPreviewTests(unittest.TestCase):
    def test_existing_lash_channels_must_follow_head_order(self):
        mesh = {"extras": {"targetNames": ["Blink_L", "Blink_R"]}, "weights": [0, 0]}
        model = SimpleNamespace(
            names={"UpperLash_L": 0}, nodes=[{"mesh": 0}], meshes=[mesh]
        )
        preview.validate_track(model, "UpperLash_L", preview.BLINK_NAMES)
        with self.assertRaises(ValueError):
            preview.validate_track(model, "UpperLash_R", preview.BLINK_NAMES)
        mesh["extras"]["targetNames"].reverse()
        with self.assertRaises(ValueError):
            preview.validate_track(model, "UpperLash_L", preview.BLINK_NAMES)
        mesh["extras"]["targetNames"].reverse()
        mesh["weights"].pop()
        with self.assertRaises(ValueError):
            preview.validate_track(model, "UpperLash_L", preview.BLINK_NAMES)

    def test_partial_head_and_drift_fail(self):
        row = {"frame": 0, "earDriftMm": 0, "fullHead": True}
        preview.check_motion([row])
        for invalid in [{"earDriftMm": 0.1}, {"fullHead": False}]:
            with self.assertRaises(ValueError):
                preview.check_motion([row, row | invalid])
