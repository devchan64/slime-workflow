import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from workflow.common import video_sam2 as sam


class SamTrackingTests(unittest.TestCase):
    def test_prompt_padding_and_validation(self):
        points, labels = sam.point_inputs([[[0, 0, 1]], [[2, 1, 1], [0, 1, 0]]], (3, 2))
        self.assertEqual(labels, [[[1, -1], [1, 0]]])
        self.assertEqual(points[0][1][0], [2, 1])
        for invalid in ([], [[]], [[[3, 1, 1]]], [[[0, 2, 1]]], [[[0, 0, 0]]]):
            with self.assertRaises(ValueError):
                sam.point_inputs(invalid, (3, 2))

    @patch.object(sam, 'track_masks')
    @patch.object(sam, 'read_frames')
    def test_union_and_incomplete_track(self, read, track):
        frame = np.full((2, 3, 3), 77, dtype=np.uint8)
        read.return_value = [frame, frame]
        masks = np.zeros((2, 2, 3), dtype=bool)
        masks[0, 0, 0] = masks[1, 1, 2] = True
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'model.safetensors').touch()
            output = root / 'result'
            args = root / 'preview.mp4', root, 2, [[[0, 0, 1]], [[2, 1, 1]]], output
            track.return_value = [masks]
            with self.assertRaises(ValueError):
                sam.extract(*args)
            self.assertFalse(output.exists())
            track.return_value = [masks, masks]
            sam.extract(*args)
            with Image.open(output / 'output-001.png') as result:
                self.assertEqual(result.getpixel((2, 1)), (77, 77, 77, 255))
                self.assertEqual(result.getpixel((1, 1)), (0, 0, 0, 0))
                self.assertEqual(result.getpixel((0, 0))[3], 255)
            self.assertEqual(json.loads((output / 'tracking.json').read_text())['areas'], [[1, 1]] * 2)
            with self.assertRaises(ValueError):
                sam.extract(*args)
