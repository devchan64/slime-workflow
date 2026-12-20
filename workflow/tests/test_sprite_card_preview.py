from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image
from workflow.common.map_asset_http import read_map_asset_response
from workflow.domains.character_animation import card_preview


class CardPreviewTests(TestCase):
    def test_animation_cache(self):
        with TemporaryDirectory() as directory, patch.object(card_preview, 'CACHE', Path(directory)/'cards'):
            root = Path(directory)
            path = root / 'sheet.png'
            sheet = Image.new('RGBA', (16, 8), 'red')
            sheet.paste('blue', (8, 0, 16, 8))
            sheet.save(path)
            digest = sha256(path.read_bytes()).hexdigest()
            frames = [dict(frameId=i, rect=dict(x=i*8, y=0, width=8, height=8),
                           anchor=dict(x=4+i, y=8)) for i in range(2)]
            animation = dict(frames=frames, clips=[dict(frames=[
                dict(frameId=1, durationMs=100), dict(frameId=0, durationMs=200)])])
            key = card_preview.describe(root, path.name, digest, animation, warm=True)
            card_preview._worker.submit(lambda: None).result()
            self.assertTrue((card_preview.CACHE / (key+'.img')).exists())
            frames[0]['anchor']['x'] = 5
            self.assertNotEqual(key, card_preview.describe(root, path.name, digest, animation))
            path.unlink()
            data, mime = read_map_asset_response('/management/map-assets/sprite-cards/'+key)
            self.assertEqual(mime, 'image/gif')
            with Image.open(BytesIO(data)) as gif:
                self.assertEqual(gif.n_frames, 2)
                self.assertEqual(gif.info['duration'], 100)
                self.assertEqual(gif.convert('RGBA').getpixel((0, 0)), (0, 0, 255, 255))
                gif.seek(1)
                self.assertEqual(gif.info['duration'], 200)
                self.assertEqual(gif.convert('RGBA').getbbox(), (1, 0, 9, 8))
            with self.assertRaises(ValueError):
                card_preview.read('../sheet.png')
