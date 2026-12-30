import base64
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from workflow.common.video_masks import MASK_FILE, composite, merge_frames, regions, read_snapshot
from workflow.domains.minimax_h3_ref2va.input_restore import load_saved_input
from workflow.generators.minimax_h3_ref2va.contracts import save_video_input, validate_request
from workflow.generators.minimax_h3_ref2va.masked import prepare_inputs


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

    def test_guides_do_not_repaint_source(self):
        video = SimpleNamespace(frames=np.stack([self.source, self.source]), fps=24)
        edit = dict(method='person', expand=1, layers=[{}, self.frame])
        refs, extra = prepare_inputs(video, [], edit, SimpleNamespace, SimpleNamespace)
        self.assertEqual(extra, {})
        self.assertEqual(refs[1].frames[1, 1, 2].tolist(), [0, 255, 0])
        self.assertFalse(refs[1].frames[1, 1, 1].any())
        refs, extra = prepare_inputs(video, [], dict(edit, method='inpaint'), SimpleNamespace, SimpleNamespace)
        self.assertEqual(len(refs), 1)
        self.assertEqual(extra['mask'].sum(), 20)
        self.assertFalse(video.frames.any())
        video.fps = 12
        with self.assertRaises(ValueError):
            prepare_inputs(video, [], edit, SimpleNamespace, SimpleNamespace)


class MaskContractTest(unittest.TestCase):
    def setUp(self):
        video = b'0000ftypisomTEST'
        self.edit = dict(method='inpaint', source=hashlib.sha256(video).hexdigest(),
                         expand=5, feather=0, layers=[{} for _ in range(39)])
        self.edit['layers'][1] = {'effect': png(np.full((512, 512), 255, np.uint8))}
        self.request = dict(action='generate', prompt='Remove sparks', images=[], width=512, height=512,
                            edit_video=base64.b64encode(video).decode(), steps=13, turbo=False, seed=0,
                            frames=39, mask_edit=self.edit)
        decoder = patch('workflow.generators.minimax_h3_ref2va.contracts.validate_video_content',
                        return_value=(512, 512, 39, 24))
        decoder.start()
        self.addCleanup(decoder.stop)

    def test_snapshot_restore_and_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            job = '2026-12-30_00-00-00-12345678'
            directory = Path(temp) / job
            directory.mkdir()
            saved = save_video_input(directory, validate_request(self.request))
            saved.update(references=[], reference_sha256=[])
            (directory / 'request.json').write_text(json.dumps(saved))
            self.assertNotIn('mask_edit', saved)
            self.assertEqual(load_saved_input(temp, job)['request']['mask_edit'], self.edit)
            (directory / MASK_FILE).write_text('{}')
            with self.assertRaises(ValueError):
                read_snapshot(directory, saved)
            with self.assertRaises(ValueError):
                load_saved_input(temp, job)

    def test_rejects_time_source_layer_and_adapter_errors(self):
        for fields in [dict(turbo=True, steps=8), dict(vanish_weight=1), dict(motion_repair_weight=.3),
                       dict(width=768), dict(frames=56)]:
            with self.assertRaises(ValueError):
                validate_request({**self.request, **fields})
        for changes in [dict(source='wrong'), dict(layers=[{}]*39), dict(method='invalid'),
                        dict(layers=[self.edit['layers'][1]]*39), dict(layers=[{}]*38),
                        dict(layers=[{'other':'xxx'}]*39), dict(expand=33), dict(feather=-1)]:
            with self.assertRaises(ValueError):
                validate_request(dict(self.request, mask_edit={**self.edit, **changes}))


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
