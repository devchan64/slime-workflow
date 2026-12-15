import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from workflow.generators.qwen_image_layered.ordered_composites import create_ordered_candidates, is_background_layer, is_ground_shadow_layer


class OrderedCompositeTests(unittest.TestCase):
    def test_five_layer_candidates_use_the_top_three_layers(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp) / 'job'
            attempt = job / 'attempts' / 'a'
            attempt.mkdir(parents=True)
            (attempt / 'result.json').write_text(json.dumps({'attempt': 'a', 'layers': 5}))
            Image.new('RGB', (40, 40), 'white').save(job / 'reference-1.png')
            Image.new('RGBA', (40, 40), 'white').save(attempt / 'output-000.png')
            for i in range(1, 5):
                a = np.zeros((40, 40, 4), dtype=np.uint8)
                a[10:30, 10:30] = [100 + i * 20, 50, 20, 255]
                Image.fromarray(a).save(attempt / f'output-{i:03d}.png')
            with patch('workflow.generators.qwen_image_layered.ordered_composites.merge_source_edges', side_effect=lambda source, image, metrics: image):
                rows = create_ordered_candidates(attempt)
            self.assertEqual([row['layers'] for row in rows], [[5], [5, 4], [5, 4, 3]])
            self.assertTrue((attempt / 'output-011.png').is_file())

    def test_background_and_shadow_detection_keeps_small_colored_character_part(self):
        self.assertTrue(is_background_layer(Image.new('RGBA',(100,100),'white')))
        a=np.zeros((100,100,4),dtype=np.uint8);a[90:94,30:50]=[80,80,80,255]
        self.assertTrue(is_ground_shadow_layer(Image.fromarray(a)))
        a[90:94,30:50]=[160,70,20,255]
        self.assertFalse(is_ground_shadow_layer(Image.fromarray(a)))

    def test_ordered_candidates_exclude_background_and_preserve_source_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            job=Path(tmp)/'job'; attempt=job/'attempts'/'a';attempt.mkdir(parents=True)
            (attempt/'result.json').write_text(json.dumps({'attempt':'a','layers':4}))
            Image.new('RGB',(40,40),'white').save(job/'reference-1.png')
            Image.new('RGBA',(40,40),'white').save(attempt/'output-000.png')
            Image.new('RGBA',(40,40),'white').save(attempt/'output-001.png')
            for i,color in ((2,(200,100,50,255)),(3,(0,0,0,0))):
                a=np.zeros((40,40,4),dtype=np.uint8);a[10:30,10:30]=color
                Image.fromarray(a).save(attempt/f'output-{i:03d}.png')
            original=(attempt/'output-001.png').read_bytes()
            with patch('workflow.generators.qwen_image_layered.ordered_composites.merge_source_edges',side_effect=lambda source,image,metrics:image):
                rows=create_ordered_candidates(attempt)
            self.assertEqual([x['layers'] for x in rows],[[4],[4,3],[4,3,2]])
            self.assertEqual(rows[2]['excluded_background'],[2])
            self.assertEqual((attempt/'output-001.png').read_bytes(),original)
            self.assertTrue((attempt/'output-012.png').is_file())
