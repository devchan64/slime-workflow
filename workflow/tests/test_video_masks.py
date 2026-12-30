import base64
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from workflow.common.video_masks import composite, merge_frames, regions
from workflow.domains.minimax_h3_ref2va.input_restore import load_saved_input
from workflow.generators.minimax_h3_ref2va.contracts import validate_request


def png(values):
    buffer = io.BytesIO()
    Image.fromarray(values).save(buffer, format='PNG')
    return base64.b64encode(buffer.getvalue()).decode()


class VideoMaskTest(unittest.TestCase):
    def setUp(self):
        self.source = np.zeros((5, 5, 3), np.uint8)
        self.white = np.full_like(self.source, 255)
        target = np.zeros((5, 5), np.uint8)
        target[1:4, 1:4] = 255
        self.frame = {'weapon': png(target), 'protect': png(np.eye(5, dtype=np.uint8) * 255)}

    def test_inward_feather_and_protection_after_dilation(self):
        area, guide = regions(self.frame, (5, 5), 1)
        self.assertEqual((area.sum(), guide.sum()), (6, 20))
        self.assertFalse(guide.diagonal().any())
        merged = composite(self.source, self.white, area, 2)
        self.assertTrue((merged[area == 0] == 0).all())
        self.assertTrue((merged[area == 1] == 188).all())

    def test_empty_full_and_missing(self):
        for value in (0, 1):
            result = composite(self.source, self.white, np.full((5, 5), value, np.uint8), 3)
            self.assertTrue((result == value * 255).all())
        with self.assertRaises(ValueError):
            list(merge_frames([self.source], [], {'layers': [{}], 'feather': 0}))


class RetiredEditTest(unittest.TestCase):
    def test_rejects_old_requests_before_decode_or_gpu_load(self):
        from workflow.generators.minimax_h3_ref2va.worker import validate
        for request in ({'mask_edit': {}}, {'mask_method': 'person'}, {'mask_sha256': 'old'}):
            for check in (validate_request, validate):
                with self.assertRaisesRegex(ValueError, '폐기'):
                    check(request)

    def test_restoring_old_input_cannot_fall_back_to_general_editing(self):
        with tempfile.TemporaryDirectory() as temp:
            job = '2026-12-30_00-00-00-12345678'
            directory = Path(temp) / job
            directory.mkdir()
            path = directory / 'request.json'
            path.write_text(json.dumps({'mask_method': 'inpaint'}))
            with self.assertRaisesRegex(ValueError, '폐기'):
                load_saved_input(temp, job)
            self.assertTrue(path.exists())


class TrackingTest(unittest.TestCase):
    def test_both_directions_keep_manual_frames(self):
        from workflow.common.video_mask_tracking import fill_interval
        gray = [np.zeros((32, 32), np.uint8) for _ in range(4)]
        manual = png(np.eye(32, dtype=np.uint8)*255)
        seed = png(np.full((32, 32), 255, np.uint8))
        edit = {'layers': [{}, {'weapon':seed}, {'weapon':manual}, {}]}
        for end in (0, 3):
            fill_interval(edit, gray, (32, 32), 'weapon', 1, end)
        self.assertEqual(edit['layers'][2]['weapon'], manual)
        for index, expected in ((0,1024), (3,32)):
            self.assertEqual(regions(edit['layers'][index], (32,32), 0)[0].sum(), expected)
