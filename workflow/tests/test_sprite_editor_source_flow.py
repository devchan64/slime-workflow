"""검색 선택과 편집 원본 분리 및 교체 확인을 검증한다."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


class SpriteEditorSourceFlowTests(unittest.TestCase):

    def test_asset_search_indexes_verified_animation_identifier(self):
        import json,hashlib
        from workflow.domains.character_animation.sprite_sheet_editor import execute_sprite_asset_command
        with TemporaryDirectory() as current_temp_directory:
            current_root_path=Path(current_temp_directory)
            current_image_name='assets/characters/default/animations/rest/sheet.png'
            current_metadata_name='assets/characters/default/animations/rest/sheet.animation.json'
            current_metadata_path=current_root_path/current_metadata_name
            current_metadata_path.parent.mkdir(parents=True)
            current_metadata_path.write_text(json.dumps({'animationId':'character.rest'}))
            current_registry_records={current_image_name:{'source':{},'sha256':'a'*64,'managementId':'image.rest'},current_metadata_name:{'source':{},'sha256':hashlib.sha256(current_metadata_path.read_bytes()).hexdigest()}}
            second_image=current_image_name.replace('sheet.png','other.png')
            second_metadata=current_metadata_name.replace('sheet.animation','other.animation')
            second_bytes=json.dumps({'animationId':'character.other'}).encode()
            (current_root_path/second_metadata).write_bytes(second_bytes)
            current_registry_records[second_image]={'source':{},'sha256':'b'*64,'managementId':'image.other'}
            current_registry_records[second_metadata]={'source':{},'sha256':hashlib.sha256(second_bytes).hexdigest()}
            with patch('workflow.common.map_tile_assets.load_registered_tiles',return_value=(current_root_path,current_registry_records)):
                current_search_result=execute_sprite_asset_command('sheet-search',{'query':'character.rest'})
                self.assertEqual([item['path'] for item in current_search_result['items']],[current_image_name])
                self.assertEqual(current_search_result['items'][0]['animationIds'],['character.rest'])
                ui=current_root_path/'assets/ui'
                ui.mkdir()
                (ui/'animation-labels.yaml').write_text('animations:\n- animationId: character.mire.idle\n  displayNameKo: 미레 · 대기\n')
                current_metadata_path.write_text(json.dumps({'animationId':'character.mire.attack'}))
                current_registry_records[current_metadata_name]['sha256']=hashlib.sha256(current_metadata_path.read_bytes()).hexdigest()
                matches=execute_sprite_asset_command('sheet-search',{'query':'미레 공격'})['items']
                self.assertEqual([item['path'] for item in matches],[current_image_name])
                current_metadata_path.write_text('{}')
                with self.assertRaises(ValueError):execute_sprite_asset_command('sheet-search',{'query':'character.rest'})
