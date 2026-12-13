import unittest,json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from hashlib import sha256
from PIL import Image
from workflow.domains.character_animation import sprite_sheet_editor as editor
class BaselineSearchTests(unittest.TestCase):
    def test_search_load_and_hash_validation(self):
        with TemporaryDirectory() as current_temp_directory:
            current_root_path=Path(current_temp_directory)
            current_image_path=current_root_path/'rest.png'
            Image.new('RGB',(40,60),'white').save(current_image_path)
            current_sidecar_path=current_image_path.with_suffix('.yaml')
            current_sidecar_path.write_text('description: 기본 휴식\nlayout: {columns: 4, rows: 6}\n')
            with patch.object(editor,'SPRITE_BASELINE_ROOT',current_root_path):
                current_result_record=editor.execute_sprite_asset_command('sheet-search',{'query':'기본 휴식','source':'baseline'})
                self.assertEqual(len(current_result_record['items']),1)
                current_loaded_record=editor.execute_sprite_asset_command('sheet-image',{'path':'rest.png','source':'baseline'})
                self.assertEqual(current_loaded_record['layout'],{'columns':4,'rows':6})
                with self.assertRaises(ValueError):
                    editor.execute_sprite_asset_command('sheet-image',{'path':'../rest.png','source':'baseline'})
                current_sidecar_path.write_text(current_sidecar_path.read_text()+'coordinates: rest.json\n')
                current_coordinate_record={'sha256':sha256(current_image_path.read_bytes()).hexdigest(),'frames':[]}
                (current_root_path/'rest.json').write_text(json.dumps(current_coordinate_record))
                self.assertEqual(editor.execute_sprite_asset_command('sheet-image',{'path':'rest.png','source':'baseline'})['animation'],current_coordinate_record)
                current_coordinate_record['sha256']='invalid'
                (current_root_path/'rest.json').write_text(json.dumps(current_coordinate_record))
                with self.assertRaises(ValueError):
                    editor.execute_sprite_asset_command('sheet-image',{'path':'rest.png','source':'baseline'})
    def test_thumbnail_uses_registered_source_and_preserves_aspect_ratio(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            Image.new('RGB', (400, 200)).save(root / 'rest.png')
            (root / 'rest.yaml').write_text('layout: {columns: 4, rows: 2}')
            with patch.object(editor, 'SPRITE_BASELINE_ROOT', root):
                with Image.open(BytesIO(editor.sprite_sheet_thumbnail('baseline', 'rest.png'))) as preview:
                    self.assertEqual(preview.size, (160, 80))
                with self.assertRaises(ValueError):
                    editor.sprite_sheet_thumbnail('baseline', '../rest.png')

    def test_unknown_source_rejected(self):
        with self.assertRaises(ValueError):
            editor.execute_sprite_asset_command('sheet-search',{'query':'','source':'unknown'})

    def test_head_reference_round_trip_and_validation(self):
        from workflow.common.management_gateway import execute_management_command
        with TemporaryDirectory() as directory:
            root = Path(directory)
            Image.new('RGBA', (12, 10), 'white').save(root / 'walk.png')
            (root / 'walk.yaml').write_text('layout: {columns: 2, rows: 1}\n')
            with patch.object(editor, 'SPRITE_BASELINE_ROOT', root), patch.object(editor, 'SPRITE_SHEET_JOB_ROOT', root / 'jobs'):
                target = {'source': 'baseline', 'path': 'walk.png'}
                def load():
                    return execute_management_command('character-animation', 'sheet-image', target)
                def save(record, anchor=(3, 9), **changes):
                    payload = {'image': record['image'], 'columns': 2, 'frames': [
                        {'x': x, 'y': 0, 'width': 6, 'height': 10, 'anchorX': anchor[0], 'anchorY': anchor[1]}
                        for x in (0, 6)]}
                    return execute_management_command('character-animation', 'sheet-update', {
                        **target, 'metadataSha256': record['metadataSha256'], 'payload': payload, 'confirm': True, **changes})
                save(load(), bodyReference={'frame': 2, 'headY': 1.5})
                result = load()
                expected = {'frameId': result['animation']['frames'][1]['frameId'], 'headY': 1.5}
                self.assertEqual(result['runtimeDimensions']['bodyReference'], expected)
                save(result, gameBodyHeight=80)
                result = load()
                self.assertEqual(result['runtimeDimensions'], {'gameBodyHeight': 80, 'bodyReference': expected})
                for frame, head in [(0, 1), (3, 1), (1, -1), (2, 9), (1, True)]:
                    with self.assertRaisesRegex(ValueError, '머리 기준'):
                        save(result, bodyReference={'frame': frame, 'headY': head})
                self.assertEqual(load()['metadataSha256'], result['metadataSha256'])
                save(result, anchor=(2, 8), bodyReference={'frame': 1, 'headY': 0})
                self.assertEqual(load()['animation']['frames'][0]['anchor'], {'x': 2, 'y': 8})
                self.assertEqual(load()['runtimeDimensions']['bodyReference'], {'frameId': 'frame.0', 'headY': 0})
