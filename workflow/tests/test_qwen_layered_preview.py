import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from workflow.generators.qwen_image_layered.preview import history_preview


class LayeredPreviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.record = self.directory / 'result.json'
        self.record.write_text(json.dumps({'attempt': self.directory.name, 'layers': 2, 'merged_indices': [0]}))
        for index, color in enumerate([(255, 0, 0, 255), (0, 0, 255, 128), (0, 255, 0, 255)]):
            Image.new('RGBA', (4, 2), color).save(self.directory / f'output-{index:03d}.png')

    def test_forward_composite_excludes_derived_image(self):
        with Image.open(io.BytesIO(history_preview(self.directory))) as preview:
            self.assertEqual(preview.getpixel((0, 0)), (127, 0, 128, 255))

    def test_missing_original_cannot_be_replaced_by_derived_image(self):
        (self.directory / 'output-001.png').unlink()
        with self.assertRaises(FileNotFoundError):
            history_preview(self.directory)

    def test_wrong_attempt(self):
        self.record.write_text(json.dumps({'attempt': 'other', 'layers': 2}))
        with self.assertRaises(ValueError):
            history_preview(self.directory)
