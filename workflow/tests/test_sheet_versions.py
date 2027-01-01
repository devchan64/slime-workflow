"""동료와 몬스터의 후보 저장·채택·재확정 계약."""
import base64
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

from workflow.domains.character_animation import sprite_sheet_editor as editor
from workflow.domains.character_animation.character_animation_jobs import execute_animation_command
from workflow.tests.registration_fixture import setUpModule


def payload(color):
    buffer = BytesIO()
    Image.new('RGBA', (4, 4), color).save(buffer, format='PNG')
    return dict(image=base64.b64encode(buffer.getvalue()).decode(), columns=1,
                frames=[dict(x=0, y=0, width=4, height=4, anchorX=2, anchorY=3)])


class SheetVersionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('workflow.common.animation_revisions.current_review_year', return_value='26'))
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'slime-assets'
        self.root.mkdir()
        label_path = self.root / 'assets/ui/animation-labels.yaml'
        label_path.parent.mkdir(parents=True)
        label_ids = ('monster.barden-enemy.hurt', 'monster.fox.idle', 'monster.fox.walk', 'monster.other.idle',
                     'monster.spore-snail.hide', 'monster.spore-snail.release',
                     'character.fox.idle', 'character.fox.attack', 'character.fox.hurt', 'character.yuna.walk')
        label_path.write_text(yaml.safe_dump(dict(schemaVersion=1, animations=[
            dict(animationId=identifier, displayNameKo='검수용 동작') for identifier in label_ids])))
        self.registry = self.root/'registration-fixture.yaml'
        self.registry.write_text('schema_version: 1\nassets: []\n')
        self.lock = self.root.parent/'slime-frontend/sprite-assets.lock.yaml'
        self.lock.parent.mkdir()
        self.lock.write_text('schema_version: 1\nrepository: slime-assets\nfiles: []\n')
        self.jobs = self.root.parent/'jobs'
        for mock in (patch.dict(os.environ, SLIME_ASSETS_ROOT=str(self.root)),
                     patch.object(editor, 'SPRITE_SHEET_JOB_ROOT', self.jobs)):
            mock.start()
            self.addCleanup(mock.stop)
        self.request = dict(monster='fox', action='idle', source='local', payload=payload('red'))

    def register(self, version, **changes):
        return execute_animation_command('sheet-register', dict(self.request, version=version, **changes))

    def snapshot(self):
        return {p:p.read_bytes() for p in [self.registry, self.lock, *(self.root/'assets').rglob('*')] if p.is_file()}

    def test_six_frame_human_hurt_preserves_one_second_clip(self):
        sheet = payload('red')
        sheet['frames'] *= 6
        trial = self.register('test', monster='barden-enemy', action='hurt', payload=sheet)
        clip, = json.loads(Path(trial['metadata']).read_bytes())['clips']
        self.assertFalse(clip['loop'])
        self.assertEqual(sum(frame['durationMs'] for frame in clip['frames']), 1000)
        for monster, action in [('fox', 'hurt'), ('barden-enemy', 'attack')]:
            with self.assertRaisesRegex(ValueError, '8프레임'):
                self.register('test', monster=monster, action=action, payload=sheet)

    def test_monster_special_actions_are_single_shot(self):
        initial = self.snapshot()
        for action in ('hide', 'release'):
            with self.subTest(action=action):
                preview = execute_animation_command('sheet-register', dict(monsterPreview='spore-snail', action=action))
                self.assertIsNone(preview['metadataSha256'])
                candidate = self.register('test', monster='spore-snail', action=action)
                metadata = json.loads(Path(candidate['metadata']).read_bytes())
                self.assertEqual(metadata['animationId'], f'monster.spore-snail.{action}')
                self.assertFalse(metadata['clips'][0]['loop'])
                self.assertEqual(metadata['fps'], 6)
        for action in ('hurt', 'attack', 'unknown'):
            with self.assertRaises(ValueError):
                self.register('test', action=action)
        self.assertEqual(initial, self.snapshot())

    def test_generator_and_registration_share_revision_history(self):
        from generators.animation.candidate_revision import reserve_candidate_directory
        from concurrent.futures import ThreadPoolExecutor
        animation_asset_identifier = 'monster.fox.idle'
        custom_output_root = self.root.parent/'generated'
        (custom_output_root/animation_asset_identifier/'prior'/'v1-r10').mkdir(parents=True)
        with reserve_candidate_directory(custom_output_root, animation_asset_identifier) as generated_output_path:
            self.assertEqual(generated_output_path.name, 'r26.1')
        with self.assertRaises(ValueError):
            self.register('v1', candidateVersion='r26.1')
        self.assertEqual(self.register('test')['version'], 'r26.2')
        self.assertTrue(self.register('v1', candidateVersion='r26.2')['confirmed'])
        def generate_next_candidate():
            with reserve_candidate_directory(self.root.parent/'other', animation_asset_identifier) as generated_output_path:
                return generated_output_path.name
        with ThreadPoolExecutor(max_workers=2) as executor:
            generation_task = executor.submit(generate_next_candidate)
            registration_task = executor.submit(self.register, 'test')
            self.assertEqual({generation_task.result(), registration_task.result()['version']}, {'r26.3','r26.4'})

    def test_revision_sequence_selection_and_reconfirmation(self):
        initial = self.snapshot()
        candidate = self.register('test')
        self.assertEqual(candidate['version'], 'r26.1')
        self.assertFalse(candidate['confirmed'])
        self.assertEqual(json.loads(Path(candidate['metadata']).read_bytes())['version'], 'r26.1')
        self.assertEqual(initial, self.snapshot())
        for invalid in ('v2', 'r26.1', 'r26.3', 'r0', 'r01', '../v1'):
            with self.assertRaises(ValueError):
                self.register(invalid)
        blue = payload('blue')
        later = self.register('r26.2', payload=blue)
        with self.assertRaises(ValueError):
            self.register('v1', candidateVersion='r26.2')
        first = self.register('main', candidateVersion='r26.1')
        self.assertEqual(first['version'], 'main')
        self.assertEqual((self.root/first['path']).read_bytes(), Path(candidate['path']).read_bytes())
        snapshot = self.snapshot()
        with self.assertRaises(ValueError):
            self.register('v1', candidateVersion='r26.2', payload=blue)
        self.assertEqual(self.snapshot(), snapshot)
        third = self.register('test', payload=blue)
        self.assertEqual(third['version'], 'r26.3')
        self.assertEqual(self.snapshot(), snapshot)
        result = self.register('v1', candidateVersion='r26.3', payload=blue)
        self.assertEqual(result['version'], 'main')
        self.assertEqual(first['path'], result['path'])
        self.assertEqual((self.root/result['path']).read_bytes(), Path(later['path']).read_bytes())
        backup = self.jobs/result['id'][:19]/result['id']/'before-register'
        self.assertEqual((backup/'0').read_bytes(), Path(candidate['path']).read_bytes())
        self.assertEqual(json.loads((backup/'registrations.json').read_bytes()), yaml.safe_load(snapshot[self.registry])['assets'])
        locks = yaml.safe_load(self.lock.read_bytes())['files']
        self.assertEqual(len(locks), 2)
        for row in locks:
            self.assertIn('idle-main/', row['source_path'])
            self.assertEqual(row['sha256'], sha256((self.root/row['source_path']).read_bytes()).hexdigest())
        self.assertEqual(self.register('test')['version'], 'r26.4')
        self.assertEqual(self.register('test', action='walk')['version'], 'r26.1')

    def test_monster_preview_and_stale_direct_replacement(self):
        preview = dict(monsterPreview='fox', action='idle')
        first = self.register('v1')
        token = execute_animation_command('sheet-register', preview)['metadataSha256']
        self.assertEqual(token, first['metadataSha256'])
        self.register('v1', expectedMetadataSha256=token, payload=payload('blue'))
        with self.assertRaises(ValueError):
            self.register('v1', expectedMetadataSha256=token)

    def test_companion_hurt_is_single_shot_in_battle(self):
        del self.request['monster']
        self.request.update(companion='fox', action='hurt', expectedBinding=None,
                            referenceBodyHeight=3, alignmentReviewed=True)
        self.assertEqual(editor.companion_context('hurt'), 'battle')
        with patch.object(editor, 'active_companion_binding', return_value={'binding': None}):
            trial = self.register('test')
        clip, = json.loads(Path(trial['metadata']).read_bytes())['clips']
        self.assertEqual(clip['clipId'], 'hurt.down_right')
        self.assertFalse(clip['loop'])

    def test_companion_keeps_main_path_and_rejects_stale_review(self):
        del self.request['monster']
        self.request.update(companion='fox', expectedBinding=None, referenceBodyHeight=3, alignmentReviewed=True)
        with patch.object(editor, 'active_companion_binding', return_value={'binding':None}):
            first = self.register('v1')
        expected = ['fox','story','idle','character.fox.idle','v1','idle.down_right',6,'3','1',None]
        with patch.object(editor, 'active_companion_binding', return_value={'binding':expected}):
            with self.assertRaises(ValueError):
                self.register('v1')
            self.request['expectedBinding'] = expected
            self.assertEqual(self.register('test')['version'], 'r26.1')
            result = self.register('v1', payload=payload('blue'))
        self.assertEqual(result['path'], first['path'])
        self.assertTrue(result['path'].endswith('/idle/idle-main.png'))
        self.assertEqual(len(yaml.safe_load(self.registry.read_bytes())['assets']), 2)

    def test_failure_restores_confirmed_files_and_keeps_revision(self):
        self.register('v1')
        original = self.snapshot()
        blue = payload('blue')
        trial = self.register('test', payload=blue)
        replace = os.replace

        def fail_lock(src, dst):
            if Path(dst) == self.lock:
                raise OSError('injected lock failure')
            replace(src, dst)

        with patch('os.replace', side_effect=fail_lock), self.assertRaises(OSError):
            self.register('v1', candidateVersion=trial['version'], payload=blue)
        self.assertEqual(original, self.snapshot())
        self.assertFalse((self.root/'.local/content-ledger/sprite-update-pending.json').exists())
        self.assertEqual(self.register('test')['version'], 'r26.2')
        self.assertTrue(self.register('v1', candidateVersion='r26.1', payload=blue)['confirmed'])

    def test_old_lock_is_checked_before_replacement(self):
        result = self.register('v1')
        self.lock.write_text(self.lock.read_text().replace(result['metadataSha256'], 'bad'))
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, '해시'):
            self.register('v1', expectedMetadataSha256=result['metadataSha256'])
        self.assertEqual(before, self.snapshot())

    def test_candidate_scope_and_concurrent_numbers(self):
        original_snapshot = self.snapshot()
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(self.register, ['test'] * 3))
        self.assertEqual(sorted(r['version'] for r in results), ['r26.1', 'r26.2', 'r26.3'])
        with self.assertRaises(ValueError):
            self.register('v1', candidateVersion='r26.1', monster='other')
        with self.assertRaises(ValueError):
            self.register('v1', candidateVersion='r26.1', source='other')
        self.assertEqual(original_snapshot, self.snapshot())

    def test_reconfirm_preserves_reviewed_markers_and_shadows(self):
        del self.request['monster']
        self.request.update(companion='fox', action='attack', expectedBinding=None,
                            referenceBodyHeight=3, alignmentReviewed=True)
        self.request['payload']['frames'] *= 2
        markers = [dict(clipId='attack.down_right', frameIndex=i, type='hit') for i in (0, 1)]
        shadows = dict(fieldShadow={'x': 1}, battleShadow={'x': 2})
        with patch.object(editor, 'active_companion_binding', return_value={'binding': None}), patch(
                'workflow.domains.character_animation.sheet_versions.read_actor_source',
                return_value=(shadows, 'old-source', [])):
            first = self.register('v1')
            meta = self.root/first['metadata']
            old = json.loads(meta.read_bytes())
            meta.write_text(json.dumps(dict(old, markers=markers)))
            for file in (self.registry, self.lock):
                file.write_text(file.read_text().replace(first['metadataSha256'], sha256(meta.read_bytes()).hexdigest()))
            before = self.snapshot()
            for version in ('test', 'v1'):
                with self.assertRaisesRegex(ValueError, '마커'):
                    self.register(version, payload=payload('blue'))
            trial = self.register('test')
            self.assertEqual(json.loads(Path(trial['metadata']).read_bytes())['markers'], markers)
            shadows['battleShadow']['x'] = 3
            with self.assertRaisesRegex(ValueError, '선택한 테스트본'):
                self.register('v1', candidateVersion=trial['version'])
            shadows['battleShadow']['x'] = 2
            self.assertEqual(before, self.snapshot())
            with patch.object(editor, 'write_sprite_asset_transaction', wraps=editor.write_sprite_asset_transaction) as save:
                result = self.register('v1', candidateVersion=trial['version'])
                delivery = save.call_args.kwargs['current_delivery_source']
            self.assertEqual(delivery['beforeSource'], 'old-source')
            for key, value in shadows.items():
                self.assertEqual(delivery['sourceMetadata'][key], value)
            confirmed = json.loads(meta.read_bytes())
            self.assertEqual(confirmed['markers'], markers)
            self.assertEqual(confirmed['version'], 'main')
            self.assertEqual(confirmed['historyId'], result['id'])
            for entry in yaml.safe_load(self.registry.read_bytes())['assets']:
                self.assertEqual(entry['version'], 'main')
                self.assertEqual(entry['source']['sheetHistoryId'], result['id'])

    def test_lock_requires_exact_logical_pairs_before_trial_or_replacement(self):
        result = self.register('v1')
        original = yaml.safe_load(self.lock.read_bytes())
        first, second = original['files']
        for paths in [('other.png', second['path']), (second['path'], first['path']), (first['path'], first['path'])]:
            self.lock.write_text(yaml.safe_dump(dict(original, files=[
                dict(first, path=paths[0]), dict(second, path=paths[1])])))
            before = self.snapshot()
            for version in ('test', 'v1'):
                with self.assertRaisesRegex(ValueError, '논리 경로'):
                    self.register(version, expectedMetadataSha256=result['metadataSha256'])
            self.assertEqual(before, self.snapshot())

    def test_yuna_walk_keeps_existing_distribution_directory(self):
        del self.request['monster']
        self.request.update(companion='yuna', action='walk', expectedBinding=None,
                            referenceBodyHeight=3, alignmentReviewed=True)
        with patch.object(editor, 'active_companion_binding', return_value={'binding': None}):
            first = self.register('main')
            # 기존 유나 등록부와 별도 배포 경로를 재현한다.
            registry = yaml.safe_load(self.registry.read_text())
            lock = yaml.safe_load(self.lock.read_text())
            for entry, row in zip(registry['assets'], lock['files']):
                old_path = self.root / entry['path']
                entry['path'] = row['source_path'] = entry['path'].replace('walk-main', 'walk-v1')
                row['path'] = entry['path'].replace('/animations/walk/', '/walk-v1/')
                entry['version'] = 'v1'
                entry['managementId'] = entry['managementId'].replace('.main', '.v1')
                path = old_path.rename(self.root / entry['path'])
                if path.suffix == '.json':
                    path.write_text(json.dumps(dict(json.loads(path.read_bytes()), version='v1')))
                    entry['sha256'] = row['sha256'] = sha256(path.read_bytes()).hexdigest()
            self.registry.write_text(yaml.safe_dump(registry))
            self.lock.write_text(yaml.safe_dump(lock))
            saved = self.register('main', payload=payload('blue'))
            self.assertEqual(saved['version'], 'v1')
            self.assertFalse((self.root / first['path']).exists())
        for row in yaml.safe_load(self.lock.read_bytes())['files']:
            self.assertIn('/animations/walk/', row['source_path'])
            self.assertEqual(row['path'], row['source_path'].replace('/animations/walk/', '/walk-v1/'))
