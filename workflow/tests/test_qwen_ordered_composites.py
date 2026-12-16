import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from workflow.generators.qwen_image_layered.ordered_composites import create_ordered_candidates, is_background_layer, is_ground_shadow_layer


class OrderedCompositeTests(unittest.TestCase):
    def test_seven_layer_selected_output_avoids_legacy_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            job=Path(tmp)/'job';attempt=job/'attempts'/'a';attempt.mkdir(parents=True)
            (attempt/'result.json').write_text(json.dumps({'attempt':'a','layers':7}))
            Image.new('RGB',(40,40),'white').save(job/'reference-1.png')
            for i in range(7):
                a=np.zeros((40,40,4),dtype=np.uint8);a[10:30,10:30]=[100,50,20,255]
                Image.fromarray(a).save(attempt/f'output-{i:03d}.png')
            with patch('workflow.generators.qwen_image_layered.ordered_composites.merge_source_edges',side_effect=lambda source,image,metrics:image):
                self.assertEqual(create_ordered_candidates(attempt)[0]['layers'],[7,6])
                selected=create_ordered_candidates(attempt,selected_layers=[7,6,5])[0]
            self.assertEqual((selected['index'],selected['layers']),(16,[7,6,5]))
            self.assertTrue((attempt/'output-016.png').is_file())

            (attempt/'result.json').write_text(json.dumps({'attempt':'a','layers':8}))
            Image.fromarray(a).save(attempt/'output-007.png')
            with patch('workflow.generators.qwen_image_layered.ordered_composites.merge_source_edges',side_effect=lambda source,image,metrics:image):
                self.assertEqual(create_ordered_candidates(attempt)[0]['layers'],[8,7])
                selected=create_ordered_candidates(attempt,selected_layers=[8,7,6])[0]
            self.assertEqual((selected['index'],selected['layers']),(18,[8,7,6]))
            self.assertTrue((attempt/'output-018.png').is_file())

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
            self.assertEqual([row['layers'] for row in rows], [[5, 4]])
            self.assertTrue((attempt / 'output-011.png').is_file())
            with patch('workflow.generators.qwen_image_layered.ordered_composites.merge_source_edges', side_effect=lambda source, image, metrics: image):
                selected=create_ordered_candidates(attempt,selected_layers=[3,5,4])
            self.assertEqual(selected[0]['layers'],[5,4,3])
            self.assertEqual(selected[0]['index'],15)
            self.assertTrue((attempt / 'output-015.png').is_file())
            with self.assertRaises(ValueError): create_ordered_candidates(attempt,selected_layers=[5,5])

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
                rows=create_ordered_candidates(attempt,selected_layers=[4,3,2])
            self.assertEqual([x['layers'] for x in rows],[[4,3,2]])
            self.assertEqual(rows[0]['excluded_background'],[2])
            self.assertEqual((attempt/'output-001.png').read_bytes(),original)
            self.assertTrue((attempt/'output-015.png').is_file())
