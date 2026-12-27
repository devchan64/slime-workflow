import unittest
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch
from workflow.tests.baseline_fixture import baseline_sheet
from PIL import Image
from workflow.domains.character_animation import sprite_sheet_editor as editor
class BaselineSearchTests(unittest.TestCase):
    def test_monster_catalog_name_is_shown_as_well_as_searchable(self):
        path = 'assets/sprites/monsters/registered/spore-snail/release-main/sheet.png'
        names = ['독갓달팽이 · 포자 방출']
        self.assertEqual(editor.sheet_result_label(path, names, 'sheet'), names[0])
        self.assertEqual(editor.sheet_result_label(path, [], 'sheet'), 'sheet')
        self.assertEqual(editor.sheet_result_label('assets/characters/a/idle.png', ['가람'], 'idle'),
                         '가람 · idle')

    def test_frame_sizes_follow_selected_texture(self):
        animation = {'sheets': [{'image': name} for name in ('a.png', 'b.png')],
                     'frames': [{'texture': name, 'rect': {'width': width, 'height': 64}}
                                for name, width in [('a.png', 32), ('b.png', 48)]]}
        self.assertEqual(editor.sheet_frame_sizes(animation, 'b.png'), [[48, 64]])
        self.assertEqual(editor.sheet_frame_sizes(animation, 'other.png'), [])

    def test_search_load_and_hash_validation(self):
        with TemporaryDirectory() as current_temp_directory:
            current_root_path, key = baseline_sheet(current_temp_directory, 'rest.png', (40,60), 4, 6, description='기본 휴식')
            with patch.object(editor,'SPRITE_BASELINE_ROOT',current_root_path):
                current_result_record=editor.execute_sprite_asset_command('sheet-search',{'query':'기본 휴식','source':'baseline'})
                self.assertEqual(len(current_result_record['items']),1)
                current_loaded_record=editor.execute_sprite_asset_command('sheet-image',{'path':key,'source':'baseline'})
                self.assertEqual(current_loaded_record['layout'],{'columns':4,'rows':6,'frame_count':24})
                with self.assertRaises(ValueError):
                    editor.execute_sprite_asset_command('sheet-image',{'path':'../rest.png','source':'baseline'})
                self.assertEqual(len(current_loaded_record['animation']['frames']), 24)
                (current_root_path / key).write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    editor.execute_sprite_asset_command('sheet-image',{'path':key,'source':'baseline'})
    def test_thumbnail_uses_registered_source_and_preserves_aspect_ratio(self):
        with TemporaryDirectory() as directory:
            root, key = baseline_sheet(directory, 'rest.png', (400,200), 4, 2)
            with patch.object(editor, 'SPRITE_BASELINE_ROOT', root):
                with Image.open(BytesIO(editor.sprite_sheet_thumbnail('baseline', key))) as preview:
                    self.assertEqual(preview.size, (160, 80))
                with self.assertRaises(ValueError):
                    editor.sprite_sheet_thumbnail('baseline', '../rest.png')

    def test_unknown_source_rejected(self):
        with self.assertRaises(ValueError):
            editor.execute_sprite_asset_command('sheet-search',{'query':'','source':'unknown'})

    def test_head_reference_round_trip_and_validation(self):
        from workflow.common.management_gateway import execute_management_command
        with TemporaryDirectory() as directory:
            root, key = baseline_sheet(directory, 'walk.png', (12,10), 2, 1)
            with patch.object(editor, 'SPRITE_BASELINE_ROOT', root), patch.object(editor, 'SPRITE_SHEET_JOB_ROOT', root / 'jobs'):
                target = {'source': 'baseline', 'path': key}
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


class SheetLabelTests(unittest.TestCase):
    def test_label_search_conflict_and_reset(self):
        from workflow.common.management_gateway import execute_management_command
        from workflow.domains.character_animation import sheet_labels
        with TemporaryDirectory() as directory:
            root, key = baseline_sheet(directory, 'rest.png', (40,60), 4, 6, description='기본 휴식')
            with patch.object(editor,'SPRITE_BASELINE_ROOT',root), patch.object(sheet_labels,'DATABASE',root/'test.sqlite'):
                def run(command, **args):
                    return execute_management_command('character-animation',command,dict(source='baseline',**args))
                item = run('sheet-search',query='휴식')['items'][0]
                target = dict(path=key,sha256=item['sha256'])
                run('sheet-label',**target,previous='',label='새 이름')
                for query in ('새 이름','휴식'):
                    self.assertEqual(run('sheet-search',query=query)['items'][0]['displayLabel'],'새 이름')
                for previous,label in [('', '충돌'),('새 이름',' '),('새 이름','줄\n바꿈')]:
                    with self.assertRaises(ValueError):
                        run('sheet-label',**target,previous=previous,label=label)
                run('sheet-label',**target,previous='새 이름',label='')
                self.assertEqual(run('sheet-search',query='새 이름')['items'],[])
                self.assertEqual(run('sheet-search',query='휴식')['items'],[item])
