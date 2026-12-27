"""발행된 캐릭터 원장을 복제해 편집기에서 워커로 넘기는 실제 등록 행을 검사한다."""
from base64 import b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
import yaml
from workflow.domains.character_animation import sprite_sheet_editor
from workflow.domains.character_animation.sprite_sheet_editor import validate_animation_lock_pair
from unittest.mock import patch

from workflow.common.actor_ledger import read_asset_bytes
from workflow.common.asset_registrations import SERVICE_ROOT
from workflow.domains.character_animation.anchor_assets import apply_registered_anchor_document


class RegistrationDeliveryTests(unittest.TestCase):
    @unittest.skipUnless((SERVICE_ROOT/'ledger/manifest.yaml').exists()
                         and (SERVICE_ROOT.parent/'slime-frontend/sprite-assets.lock.yaml').exists(),
                         '공개 에셋 원장과 소비자 잠금이 필요합니다.')
    def test_anchor_delivery_uses_only_the_registered_sheet(self):
        for animation_asset_prefix in (
            'assets/characters/garam/animations/light-leather/boxing/boxing-v1',
            'assets/sprites/monsters/standing-v1/down-left-v1/beast-idle-v1',
            'assets/sprites/effects/waypoint/waypoint-guide-v1',
            'assets/sprites/monsters/registered/slime/attack-v1/sheet',
        ):
            with self.subTest(animation=animation_asset_prefix):
                self.check_registered_delivery(animation_asset_prefix)

    def check_registered_delivery(self, animation_asset_prefix):
        with TemporaryDirectory() as temp:
            root = Path(temp)/'slime-assets'
            shutil.copytree(SERVICE_ROOT/'ledger', root/'ledger')
            frontend = root.parent/'slime-frontend'
            frontend.mkdir()
            shutil.copy2(SERVICE_ROOT.parent/'slime-frontend/sprite-assets.lock.yaml', frontend)
            image = Path(animation_asset_prefix + '.png')
            (root/image).parent.mkdir(parents=True)
            shutil.copy2(SERVICE_ROOT/image, root/image)
            metadata = image.with_suffix('.animation.json')
            record = json.loads(read_asset_bytes(root/metadata))
            source = {'metadataPath':str(metadata), 'metadataSha256':sha256(read_asset_bytes(root/metadata)).hexdigest(),
                      'animationId':record['animationId'], 'animationVersion':record['version'],
                      'sheets':[{'image':image.name, 'sha256':sha256((root/image).read_bytes()).hexdigest()}]}
            record['frames'][0]['anchor']['x'] += 1
            history = root.parent/'history'
            history.mkdir()
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT':str(root)}):
                if animation_asset_prefix.endswith('/sheet'):
                    current_edit_frames = [dict(**frame['rect'], anchorX=frame['anchor']['x'], anchorY=frame['anchor']['y'])
                                           for frame in record['frames']]
                    current_edit_payload = {'image': b64encode((root/image).read_bytes()).decode(), 'frames': current_edit_frames,
                                            'columns': record['sheet']['width'] // record['frames'][0]['rect']['width'], 'fps': 6}
                    with patch.object(sprite_sheet_editor, 'SPRITE_SHEET_JOB_ROOT', history), patch.object(
                            sprite_sheet_editor.card_preview, 'describe'):
                        sprite_sheet_editor.update_registered_sprite_sheet({
                            'path': str(image), 'metadataSha256': source['metadataSha256'],
                            'payload': current_edit_payload, 'confirm': True})
                    self.assertEqual((root/'assets/versions'/(source['sheets'][0]['sha256']+'.png')).read_bytes(),
                                     (SERVICE_ROOT/image).read_bytes())
                else:
                    apply_registered_anchor_document(
                        {'source':source, 'coordinateMode':'anchor', 'frames':record['frames']}, history)
            delivery = json.loads((root/'.local/content-ledger/sprite-ready.json').read_bytes())
            confirmed_animation_data = json.loads(delivery['animationText'])
            self.assertEqual(confirmed_animation_data['version'], 'v1')
            self.assertEqual(confirmed_animation_data['frames'], record['frames'])
            self.assertEqual(confirmed_animation_data['clips'], record['clips'])
            self.assertEqual(confirmed_animation_data.get('markers'), record.get('markers'))
            self.assertEqual({entry['version'] for entry in delivery['registrations']}, {'v1'})
            updated_sprite_locks = yaml.safe_load((frontend/'sprite-assets.lock.yaml').read_bytes())['files']
            for current_sheet_entry in delivery['registrations']:
                selected_sheet_lock, = [entry for entry in updated_sprite_locks if entry['source_path'] == current_sheet_entry['path']]
                self.assertEqual(selected_sheet_lock['sha256'], current_sheet_entry['sha256'])
            if 'effects' in image.parts:
                effect_metadata_entry, = [entry for entry in delivery['registrations'] if entry['path'] == str(metadata)]
                previous_effect_edit = effect_metadata_entry['source']['editHistory'][-1]
                self.assertEqual(previous_effect_edit['animationData'], json.loads(read_asset_bytes(root/metadata)))
                self.assertCountEqual(previous_effect_edit['previousRegistrations'], delivery['previousRegistrations'])
            else:
                self.assertNotEqual(confirmed_animation_data['historyId'], record.get('historyId'))
                self.assertEqual(delivery['sourceMetadata']['previousRegistrations'], delivery['previousRegistrations'])
                for confirmed_sheet_entry in delivery['registrations']:
                    self.assertEqual(confirmed_sheet_entry['source']['sheetHistoryId'], confirmed_animation_data['historyId'])
            for field in ('registrations', 'previousRegistrations'):
                self.assertCountEqual([entry['path'] for entry in delivery[field]], [str(image),str(metadata)])
            self.assertFalse((root/metadata).exists())
            if not animation_asset_prefix.endswith('/sheet'):
                self.assertEqual(len(json.loads((history/'before/paths.json').read_bytes())), 2)

    def test_logical_animation_lock_rejects_wrong_image_and_duplicate_path(self):
        current_lock_entries = [
            {'path':'assets/structures/guide.png', 'source_path':'assets/effects/guide.png'},
            {'path':'assets/structures/guide.animation.json', 'source_path':'assets/effects/guide.animation.json'}]
        metadata_source_path = current_lock_entries[1]['source_path']
        validate_animation_lock_pair(current_lock_entries, metadata_source_path)
        with self.assertRaises(ValueError):
            validate_animation_lock_pair(current_lock_entries + [dict(current_lock_entries[0], source_path='other.png')], metadata_source_path)
        current_lock_entries[0]['path'] = 'assets/structures/other.png'
        with self.assertRaises(ValueError):
            validate_animation_lock_pair(current_lock_entries, metadata_source_path)


# 두 등록 시트의 원장 복사와 발행 검증에는 일반 단위 검사보다 긴 시간이 필요하다.
RegistrationDeliveryTests.test_anchor_delivery_uses_only_the_registered_sheet.regression_timeout_seconds = 150
