import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from workflow.generators.qwen_image_layered.manual_composite import create_manual_candidate, remove_floor_shadow


class ManualCompositeTests(unittest.TestCase):
    def test_shadow_cleanup_preserves_body_and_near_edge(self):
        pixels=np.zeros((100,100,4),dtype=np.uint8)
        pixels[10:90,40:60]=[80,50,30,255]
        pixels[85,60]=[80,50,30,60]
        pixels[85,80]=[100,100,100,30]
        pixels[85,20]=[90,90,90,0]
        result,count=remove_floor_shadow(Image.fromarray(pixels)); out=np.asarray(result)
        self.assertEqual(count,1)
        self.assertEqual(out[85,80,3],0)
        self.assertEqual(out[85,60,3],60)
        self.assertEqual(out[85,50].tolist(),[80,50,30,255])
        self.assertEqual(out[85,20].tolist(),[0,0,0,0])

    def test_supplements_only_near_existing_foreground(self):
        with tempfile.TemporaryDirectory() as tmp:
            job=Path(tmp)/'job'; attempt=job/'attempts'/'a'; attempt.mkdir(parents=True)
            (attempt/'result.json').write_text(json.dumps({'layers':4}))
            Image.new('RGB',(32,32),(100,100,100)).save(job/'reference-1.png')
            base=np.zeros((32,32,4),dtype=np.uint8);base[10:20,10:20]=[120,60,40,255]
            extra=np.zeros_like(base);extra[12,20]=[10,20,30,255];extra[2,2]=[10,20,30,255];extra[12,12]=[0,0,0,255]
            Image.fromarray(base).save(attempt/'output-001.png');Image.fromarray(extra).save(attempt/'output-002.png')
            with patch('workflow.generators.qwen_image_layered.manual_composite.merge_source_edges',side_effect=lambda source,layer,report:layer):
                result=create_manual_candidate(attempt,1,[2])
            out=np.asarray(Image.open(attempt/'output-009.png'))
            self.assertEqual(result['index'],9)
            self.assertEqual(out[12,20,3],255)
            self.assertEqual(out[2,2,3],0)
            self.assertEqual(out[12,12,:3].tolist(),[120,60,40])
            with self.assertRaises(ValueError):create_manual_candidate(attempt,1,[1])
