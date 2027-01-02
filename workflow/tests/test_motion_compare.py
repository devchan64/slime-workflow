import base64
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image

from workflow.domains.character_animation.motion_compare import compare_motion
from workflow.common.management_gateway import resolve_management_command

PATH = 'assets/characters/trace/animations/ready/ready-main.png'
SIDE = dict(path=PATH, clipId='ready.down_right', cell=1)
READER = 'workflow.domains.character_animation.sprite_sheet_editor.execute_sprite_asset_command'


def sample_sheet(command, payload):
    image = io.BytesIO()
    Image.new('RGBA', (4, 8), 'red').save(image, 'PNG')
    frame = dict(frameId='first', rect=dict(x=0, y=0, width=4, height=8), anchor=dict(x=2, y=8))
    action = payload['path'].split('/')[-2]
    clip = dict(clipId=action+'.down_right', action=action, frames=[dict(frameId='first', durationMs=167)])
    return dict(image=base64.b64encode(image.getvalue()).decode(), imageSha256='abc', metadataSha256='def',
                animation=dict(animationId='character.trace.'+action, frames=[frame], clips=[clip]))


class MotionCompareTest(unittest.TestCase):
    @patch(READER, side_effect=sample_sheet)
    def test_compare_both_directions(self, reader):
        payload = dict(previous=SIDE, following=dict(SIDE, cellX=1))
        self.assertEqual(resolve_management_command('character-animation', 'motion-compare', payload),
                         ('POST', '/character-animation/motion/compare'))
        result = compare_motion(payload)
        reader.assert_called_once()
        left, right = (result['directions'][key] for key in ('left', 'right'))
        self.assertEqual(left['registered']['center'], 0)
        self.assertGreater(left['experiment']['center'], 0)
        self.assertEqual(left['experiment']['center'], -right['experiment']['center'])

    @patch(READER, side_effect=sample_sheet)
    def test_reject_mixed_or_stale_cells(self, reader):
        for side in [dict(SIDE, cell=0), dict(SIDE, cell=2), dict(SIDE, height=True),
                     dict(SIDE, imageSha256='old'), dict(SIDE, path=PATH.replace('trace', 'another')),
                     dict(SIDE, path=PATH.replace('ready', 'idle'), clipId='idle.down_right')]:
            with self.subTest(side=side), self.assertRaises(ValueError):
                compare_motion(dict(previous=SIDE, following=side))


class SheetCatalogTest(unittest.TestCase):
    def test_reject_publication_during_parallel_read(self):
        from workflow.domains.character_animation import sprite_sheet_editor as editor

        with TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / 'ledger/manifest.yaml'
            manifest.parent.mkdir()
            manifest.write_bytes(b'first')
            with patch.object(editor, 'resolve_registry_root', return_value=root), \
                    patch.object(editor, 'prepare_animation_index', side_effect=lambda *_: manifest.write_bytes(b'next')), \
                    patch('workflow.common.map_tile_assets.load_registered_tiles', return_value=(root, {})):
                with self.assertRaisesRegex(ValueError, '세대 변경'):
                    editor.load_sheet_catalog(None)
