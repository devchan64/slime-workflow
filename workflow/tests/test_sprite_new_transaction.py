"""신규 파일이 포함된 스프라이트 저장의 실패 복원을 검증한다."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import os

from workflow.domains.character_animation.sprite_sheet_editor import write_new_sprite_transaction


def write_label_catalog(root):
    catalog = root / 'assets/ui/animation-labels.yaml'
    catalog.parent.mkdir(parents=True)
    catalog.write_text("""schemaVersion: 1
animations:
- {animationId: monster.slime.idle, displayNameKo: 슬라임 · 대기}
- {animationId: monster.slime.attack, displayNameKo: 슬라임 · 공격}
- {animationId: monster.slime.hurt, displayNameKo: 슬라임 · 피격}
- {animationId: monster.slime.ready, displayNameKo: 슬라임 · 전투 준비}
""")


class SpriteNewTransactionTests(TestCase):
    def test_missing_label_blocks_save_but_new_character_can_supply_name(self):
        from workflow.domains.character_animation.sheet_versions import validate_sheet_label
        with TemporaryDirectory() as directory:
            root = Path(directory)
            write_label_catalog(root)
            with self.assertRaisesRegex(ValueError, '한국어 라벨 누락'):
                validate_sheet_label(root, 'monster.unknown.idle', {})
            with self.assertRaisesRegex(ValueError, '한국어 정식명'):
                validate_sheet_label(root, 'character.guest.idle', {'newProfileName': 'guest'})
            validate_sheet_label(root, 'character.guest.idle', {'newProfileName': '손님'})


    def test_static_battle_pose_is_limited_to_approved_actor(self):
        from workflow.domains.character_animation import sprite_sheet_editor as editor

        # 접수 직전의 프레임 수 검사만 실행하고 실파일과 DB는 열지 않는다.
        request = dict(action='attack', version='test', source='imagegen', payload={})
        with patch.object(editor, 'execute_sprite_sheet_export') as export, \
                patch.object(editor, 'hold_sprite_asset_update_lock', side_effect=RuntimeError('접수 직전')):
            cases = [('slime', 1, False), ('slime', 8, True)]
            for approved_actor in ('barden-enemy', 'dren-enemy', 'heavy-escort', 'musketeer', 'orsen-enemy', 'sabel-enemy'):
                cases.extend([(approved_actor, 1, True), (approved_actor, 2, False)])
            for actor, count, allowed in cases:
                frames = [dict(frameId=str(index)) for index in range(count)]
                export.return_value = dict(coordinates=dict(frames=frames, sheet={}), image='')
                for action in ('attack', 'hurt'):
                    with self.subTest(actor=actor, count=count, action=action):
                        error, message = (RuntimeError, '접수 직전') if allowed else (ValueError, '8프레임')
                        with self.assertRaisesRegex(error, message):
                            editor.register_new_monster_sprite(dict(request, monster=actor, action=action))

    def test_new_file_and_registry_are_restored_after_failure(self):
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_new_file = current_root / 'sheet.png'
            current_registry_file = current_root / 'registry.yaml'
            current_registry_file.write_bytes(b'old registry')
            current_marker_file = current_root / 'pending.json'
            current_replace_function = os.replace
            current_call_counter = [0]

            def fail_registry_replacement(current_source_path, current_target_path):
                current_call_counter[0] += 1
                if current_call_counter[0] == 3:
                    raise OSError('injected registry write failure')
                return current_replace_function(current_source_path, current_target_path)

            with patch('os.replace', side_effect=fail_registry_replacement):
                with self.assertRaises(OSError):
                    write_new_sprite_transaction(
                        {current_new_file: b'new sheet', current_registry_file: b'new registry'},
                        current_marker_file, current_root / 'backup',
                    )
            self.assertFalse(current_new_file.exists())
            self.assertEqual(current_registry_file.read_bytes(), b'old registry')
            self.assertFalse(current_marker_file.exists())

    def test_success_writes_new_and_existing_files(self):
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_new_file = current_root / 'sheet.png'
            current_registry_file = current_root / 'registry.yaml'
            current_registry_file.write_bytes(b'old registry')
            current_marker_file = current_root / 'pending.json'
            write_new_sprite_transaction(
                {current_new_file: b'new sheet', current_registry_file: b'new registry'},
                current_marker_file, current_root / 'backup',
            )
            self.assertEqual(current_new_file.read_bytes(), b'new sheet')
            self.assertEqual(current_registry_file.read_bytes(), b'new registry')
            self.assertFalse(current_marker_file.exists())

    def test_registration_and_duplicate_via_gateway(self):
        import base64
        from io import BytesIO
        import yaml
        from PIL import Image
        from workflow.common.management_gateway import execute_management_command, resolve_management_command
        from workflow.domains.character_animation import sprite_sheet_editor
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_assets = current_root / 'slime-assets'
            current_frontend = current_root / 'slime-frontend'
            current_assets.mkdir(); current_frontend.mkdir()
            write_label_catalog(current_assets)
            (current_assets / 'registration-fixture.yaml').write_text('schema_version: 1\nassets: []\n')
            (current_frontend / 'sprite-assets.lock.yaml').write_text('schema_version: 1\nrepository: slime-assets\nfiles: []\n')
            current_buffer = BytesIO(); Image.new('RGBA', (8, 1), 'red').save(current_buffer, format='PNG')
            current_payload = {'image': base64.b64encode(current_buffer.getvalue()).decode(), 'columns': 4,
                'frames': [{'x': index, 'y': 0, 'width': 1, 'height': 1, 'anchorX': 0, 'anchorY': 0} for index in range(8)]}
            current_request = {'monster': 'slime', 'action': 'idle', 'version': 'v1', 'source': 'community', 'rightsConfirmed': True, 'payload': current_payload}
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': str(current_assets)}), patch.object(sprite_sheet_editor, 'SPRITE_SHEET_JOB_ROOT', current_root / 'jobs'):
                self.assertEqual(resolve_management_command('character-animation', 'sheet-register', current_request), ('POST', '/character-animation/sheet/register'))
                current_result = execute_management_command('character-animation', 'sheet-register', current_request)
                self.assertTrue((current_assets / current_result['path']).is_file())
                self.assertFalse(list(current_assets.rglob('sheet.source.yaml')))
                current_registry = yaml.safe_load((current_assets / 'registration-fixture.yaml').read_text())
                current_locks = yaml.safe_load((current_frontend / 'sprite-assets.lock.yaml').read_text())
                self.assertEqual(len(current_registry['assets']), 2)
                self.assertEqual(len(current_locks['files']), 2)
                import hashlib, json
                for current_entry in current_locks['files']:
                    self.assertEqual(hashlib.sha256((current_assets / current_entry['source_path']).read_bytes()).hexdigest(), current_entry['sha256'])
                current_animation = json.loads((current_assets / current_result['metadata']).read_text())
                self.assertEqual(len(current_animation['frames']), 8)
                self.assertEqual(current_animation['frames'][0]['anchor'], {'x': 0, 'y': 0})
                self.assertEqual(sum(frame['durationMs'] for frame in current_animation['clips'][0]['frames']), 1333)
                with self.assertRaisesRegex(ValueError, '등록'):
                    execute_management_command('character-animation', 'sheet-register', current_request)
                self.assertEqual(len(yaml.safe_load((current_assets / 'registration-fixture.yaml').read_text())['assets']), 2)
                current_hurt_request = {**current_request, 'action': 'hurt'}
                current_hurt_result = execute_management_command('character-animation', 'sheet-register', current_hurt_request)
                current_hurt_animation = json.loads((current_assets / current_hurt_result['metadata']).read_text())
                self.assertEqual(current_hurt_animation['clips'][0]['action'], 'hurt')
                self.assertFalse(current_hurt_animation['clips'][0]['loop'])
                self.assertEqual(len(yaml.safe_load((current_frontend / 'sprite-assets.lock.yaml').read_text())['files']), 4)
                current_ready_request = {**current_request, 'action': 'ready', 'direction': 'down_right',
                    'payload': {**current_payload, 'frames': (current_payload['frames'] * 3)[:18]}}
                current_ready_result = execute_management_command('character-animation', 'sheet-register', current_ready_request)
                current_ready_animation = json.loads((current_assets / current_ready_result['metadata']).read_text())
                self.assertEqual(current_ready_animation['clips'][0]['action'], 'ready')
                self.assertTrue(current_ready_animation['clips'][0]['loop'])
                clip = current_ready_animation['clips'][0]
                self.assertEqual(clip['direction'], 'down_left')
                self.assertEqual(current_ready_animation['frames'][0]['anchor']['x'], 1)
                self.assertEqual(len(clip['frames']), 18)
                self.assertEqual(sum(f['durationMs'] for f in clip['frames']), 3000)
                self.assertEqual(len(yaml.safe_load((current_frontend / 'sprite-assets.lock.yaml').read_text())['files']), 6)

    def test_registration_rolls_back_all_files_when_registry_write_fails(self):
        self.check_registration_rollback('registry')

    def test_registration_rolls_back_all_files_when_lock_write_fails(self):
        self.check_registration_rollback('lock')

    def check_registration_rollback(self, target):
        import base64
        from io import BytesIO
        from PIL import Image
        from workflow.common.management_gateway import execute_management_command
        from workflow.domains.character_animation import sprite_sheet_editor
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_assets = current_root / 'slime-assets'; current_assets.mkdir()
            write_label_catalog(current_assets)
            current_frontend = current_root / 'slime-frontend'; current_frontend.mkdir()
            current_registry = current_assets / 'registration-fixture.yaml'
            current_lock = current_frontend / 'sprite-assets.lock.yaml'
            current_registry.write_text('schema_version: 1\nassets: []\n')
            current_lock.write_text('schema_version: 1\nrepository: slime-assets\nfiles: []\n')
            current_registry_before = current_registry.read_bytes(); current_lock_before = current_lock.read_bytes()
            current_buffer = BytesIO(); Image.new('RGBA', (8, 1), 'red').save(current_buffer, format='PNG')
            current_request = {'monster': 'slime', 'action': 'attack', 'version': 'v1', 'source': 'community', 'rightsConfirmed': True,
                'payload': {'image': base64.b64encode(current_buffer.getvalue()).decode(), 'columns': 4,
                    'frames': [{'x': index, 'y': 0, 'width': 1, 'height': 1, 'anchorX': 0, 'anchorY': 0} for index in range(8)]}}
            failure_path = {'registry': current_registry, 'lock': current_lock}[target]
            current_replace = os.replace
            def fail_replacement(current_source_path, current_target_path):
                if Path(current_target_path) == failure_path:
                    raise OSError(f'injected {target} failure')
                return current_replace(current_source_path, current_target_path)
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': str(current_assets)}), patch.object(sprite_sheet_editor, 'SPRITE_SHEET_JOB_ROOT', current_root / 'jobs'), patch('os.replace', side_effect=fail_replacement):
                with self.assertRaisesRegex(OSError, f'injected {target} failure'):
                    execute_management_command('character-animation', 'sheet-register', current_request)
            self.assertEqual(current_registry.read_bytes(), current_registry_before)
            self.assertEqual(current_lock.read_bytes(), current_lock_before)
            self.assertFalse((current_assets / 'assets/sprites/monsters/registered/slime/attack-v1/sheet.png').exists())
            self.assertFalse((current_assets / '.local/content-ledger/sprite-update-pending.json').exists())

    def test_existing_actor_handoff_preserves_previous_version(self):
        import hashlib
        import json
        from workflow.domains.character_animation.sprite_sheet_editor import write_sprite_asset_transaction
        with TemporaryDirectory() as current_directory:
            current_root=Path(current_directory)
            current_manifest=current_root/'ledger/manifest.yaml'
            current_manifest.parent.mkdir()
            current_manifest.write_text('{}')
            current_marker=current_root/'.local/content-ledger/sprite-update-pending.json'
            current_marker.parent.mkdir(parents=True)
            current_sheet=current_root/'assets/characters/mire/animations/walk/walk-v1.animation.json'
            current_sheet.parent.mkdir(parents=True)
            current_sheet.write_bytes(b'previous')
            write_sprite_asset_transaction({current_sheet:b'updated'},{current_sheet:b'previous'},
                current_transaction_marker=current_marker,current_backup_root=current_root/'backup')
            current_delivery=json.loads(current_marker.with_name('sprite-ready.json').read_text())
            self.assertEqual(current_delivery['before'],hashlib.sha256(b'previous').hexdigest())
            self.assertEqual(current_delivery['after'],hashlib.sha256(b'updated').hexdigest())
            self.assertEqual(current_delivery['animationText'], 'updated')
            self.assertFalse((current_root/'assets/versions'/(current_delivery['before']+'.json')).exists())
            self.assertFalse(current_marker.exists())

    def test_editor_reads_and_saves_source_in_actor_ledger(self):
        import base64
        import hashlib
        import json
        from io import BytesIO
        from PIL import Image
        from workflow.domains.character_animation import sprite_sheet_editor
        with TemporaryDirectory() as current_directory:
            current_root=Path(current_directory)
            current_assets=current_root/'slime-assets'
            current_frontend=current_root/'slime-frontend'
            current_frontend.mkdir()
            current_sheet_root=current_assets/'assets/characters/garam/animations/light-leather/boxing'
            current_sheet_root.mkdir(parents=True)
            current_image_path=current_sheet_root/'boxing-v1.png'
            current_image_buffer=BytesIO()
            Image.new('RGBA',(4,4),'red').save(current_image_buffer,format='PNG')
            current_image_path.write_bytes(current_image_buffer.getvalue())
            current_metadata_path=current_sheet_root/'boxing-v1.animation.json'
            current_metadata_path.write_text(json.dumps({'animationId':'character.default.boxing','version':'v1',
                'sheet':{'width':4,'height':4},'frames':[{'frameId':'first','rect':{'x':0,'y':0,'width':4,'height':4},
                'anchor':{'x':1,'y':3}}],'clips':[{'clipId':'boxing','frames':[{'frameId':'first','durationMs':120}]}]}))
            current_asset_entries=[{'managementId':current_path.name,'version':'v1','path':current_path.relative_to(current_assets).as_posix(),
                'sha256':hashlib.sha256(current_path.read_bytes()).hexdigest(),'source':{}} for current_path in (current_image_path,current_metadata_path)]
            (current_assets/'registration-fixture.yaml').write_text(json.dumps({'schema_version':1,'assets':current_asset_entries}))
            (current_frontend/'sprite-assets.lock.yaml').write_text(json.dumps({'files':[{'path':current_entry['path'],
                'source_path':current_entry['path'],'sha256':current_entry['sha256']} for current_entry in current_asset_entries]}))
            current_actor_file=current_assets/'ledger/actors/player-garam.yaml'
            current_actor_file.parent.mkdir(parents=True)
            current_source_record={'gameBodyHeight':80,'referenceBodyHeight':3,'notes':'이전 버전'}
            current_source_hash=hashlib.sha256(json.dumps(current_source_record,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            current_actor_file.write_text(json.dumps({'sprite_profiles':{
                'columns':'profile_id actor_kind display_name artwork_direction retired height_percent'.split(),
                'rows':[['garam','player','가람','down_right',False,100]]},
                'sprite_sheet_versions':{'rows':[['character.default.boxing','v1','img','v1',
                current_asset_entries[1]['path'],current_source_record,current_asset_entries[1]['sha256'],current_source_hash,6,False]]},
                'image_versions':{'rows':[['img','v1',current_asset_entries[0]['path'],current_asset_entries[0]['sha256'],4,4,'/boxing.png']]}}))
            (current_assets/'ledger/manifest.yaml').write_text(json.dumps({'schemaVersion':3,'actors':{
                'actors/player-garam.yaml':hashlib.sha256(current_actor_file.read_bytes()).hexdigest()}}))
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(current_assets)}),patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',current_root/'jobs'):
                projection = {current_asset_entries[1]['path']:{current_asset_entries[1]['sha256']:current_metadata_path.read_text()}}
                mock = patch('workflow.common.actor_ledger.projected_versions', return_value=projection)
                mock.start()
                self.addCleanup(mock.stop)
                current_image_entry=sprite_sheet_editor.execute_sprite_asset_command('sheet-image',{'path':current_asset_entries[0]['path']})
                self.assertEqual(current_image_entry['runtimeDimensions']['sourceSha256'],current_source_hash)
                current_request={'path':current_asset_entries[0]['path'],'metadataSha256':current_asset_entries[1]['sha256'],
                    'sourceSha256':current_source_hash,'confirm':True,'gameBodyHeight':120,'payload':{
                    'image':base64.b64encode(current_image_buffer.getvalue()).decode(),'columns':1,
                    'frames':[{'x':0,'y':0,'width':4,'height':4,'anchorX':1,'anchorY':3}]}}
                self.assertEqual(current_image_entry['runtimeDimensions']['gameBodyHeight'],80)
                self.assertEqual(current_image_entry['runtimeDimensions']['profileHeightPercent'],100)
                with self.assertRaisesRegex(ValueError, '캐릭터 원장'):
                    sprite_sheet_editor.update_registered_sprite_sheet(current_request)
                del current_request['gameBodyHeight']
                current_request['frontDistance']=2
                sprite_sheet_editor.update_registered_sprite_sheet(current_request)
                current_delivery=json.loads((current_assets/'.local/content-ledger/sprite-ready.json').read_bytes())
                current_history_id = current_delivery['sourceMetadata']['sheetHistoryId']
                self.assertRegex(current_history_id, r'^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$')
                self.assertEqual(current_delivery['sourceMetadata'],
                                 dict(current_source_record,frontDistance=2,sheetHistoryId=current_history_id))
                self.assertEqual(current_delivery['beforeSource'],current_source_hash)
                self.assertFalse(list(current_sheet_root.glob('*source.*')))

from workflow.tests.registration_fixture import setUpModule
