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

    def test_top_layer_preserves_transparency(self):
        with Image.open(io.BytesIO(history_preview(self.directory))) as preview:
            self.assertEqual(preview.getpixel((0, 0)), (0, 0, 255, 128))

    def test_missing_original_cannot_be_replaced_by_derived_image(self):
        (self.directory / 'output-001.png').unlink()
        with self.assertRaises(ValueError):
            history_preview(self.directory)

    def test_prefer_top_layer_merge(self):
        self.record.write_text(json.dumps({'attempt': self.directory.name, 'layers': 2, 'merged_indices': [1]}))
        Image.new('RGBA', (4, 2), (20, 30, 40, 192)).save(self.directory / 'output-003.png')
        with Image.open(io.BytesIO(history_preview(self.directory))) as preview:
            self.assertEqual(preview.getpixel((0, 0)), (20, 30, 40, 192))

    def test_wrong_attempt(self):
        self.record.write_text(json.dumps({'attempt': 'other', 'layers': 2}))
        with self.assertRaises(ValueError):
            history_preview(self.directory)


class RepresentativeTest(unittest.TestCase):
    def test_foreground_selection_and_restore(self):
        from workflow.generators.qwen_image_layered.quality import layer_quality
        with tempfile.TemporaryDirectory() as root:
            job = Path(root)
            directory = job / 'attempts' / 'test'
            directory.mkdir(parents=True)
            (directory / 'result.json').write_text(json.dumps(dict(attempt='test', layers=2, merged_indices=[0])))
            source = Image.new('RGB', (32, 32), 'white')
            mask = Image.new('L', source.size)
            mask.paste(255, (10, 4, 20, 24))
            mask.paste(255, (4, 10, 26, 16))
            source.paste('black', mask=mask)
            source.save(job / 'reference-1.png')
            source.putalpha(mask)
            source.save(directory / 'output-000.png')
            source.save(directory / 'output-002.png')
            noise = Image.new('RGBA', source.size)
            noise.putpixel((0, 0), (0, 0, 0, 145))
            noise.save(directory / 'output-001.png')
            self.assertEqual(layer_quality(directory)['index'], 2)
            layer_quality(directory, 0, save=True)
            self.assertEqual(layer_quality(directory)['index'], 0)
            with self.assertRaises(ValueError):
                layer_quality(directory, 9, save=True)
            self.assertEqual(layer_quality(directory, None, save=True)['index'], 2)
            for i in (0, 2):
                (directory / f'output-{i:03d}.png').unlink()
            self.assertEqual(layer_quality(directory)['state'], '분리 실패')
            with Image.open(io.BytesIO(history_preview(directory))) as preview:
                self.assertEqual(preview.getpixel((0, 0)), (255, 255, 255))

    def test_four_layer_auto_uses_ordered_composite_and_preserves_manual_choice(self):
        from unittest.mock import patch
        from workflow.generators.qwen_image_layered.quality import layer_quality
        with tempfile.TemporaryDirectory() as root:
            job = Path(root)
            directory = job / 'attempts' / 'test'
            directory.mkdir(parents=True)
            (job / 'reference-1.png').write_bytes(b'reference')
            (directory / 'result.json').write_text(json.dumps(dict(attempt='test', layers=4, merged_indices=[2], merge_edges=True)))
            for index in (0, 1, 2, 3, 6, 11):
                (directory / f'output-{index:03d}.png').write_bytes(b'image')
            (directory / 'ordered-composites.json').write_text(json.dumps({'candidates': [{'index': 11, 'available': True}]}))
            with patch('workflow.generators.qwen_image_layered.quality.assess_layers', return_value={0: .99, 6: .50, 11: .8}):
                self.assertEqual(layer_quality(directory)['index'], 11)
                selected=layer_quality(directory, 6, save=True)
                self.assertEqual((selected['index'],selected['score'],selected['state']), (6,50,'검수 필요'))
                self.assertEqual(layer_quality(directory)['index'], 6)
                self.assertEqual(layer_quality(directory, None, save=True)['index'], 11)
            with patch('workflow.generators.qwen_image_layered.quality.assess_layers', return_value={0: .99, 11: .19}):
                failed=layer_quality(directory)
                self.assertIsNone(failed['index'])
                self.assertEqual((failed['state'],failed['inspection_index']),('분리 실패',11))
            (directory / 'ordered-composites.json').unlink()
            with patch('workflow.generators.qwen_image_layered.quality.assess_layers', return_value={0: .99, 6: .99}):
                quality = layer_quality(directory)
                self.assertIsNone(quality['index'])
                self.assertEqual(quality['state'], '검수 필요')
