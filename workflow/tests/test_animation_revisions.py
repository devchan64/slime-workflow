"""검수 페이지와 미등록 피격 시트의 회차·원본 보존 검증."""
from argparse import Namespace
from hashlib import sha256
import json
from copy import deepcopy
from workflow.domains.character_animation import anchor_history
from workflow.common.management_gateway import execute_management_command
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from workflow.build_animation_anchors import WORKFLOW_REPO_ROOT, build_animation_anchors, DIRECTION_NAME_VALUES
from workflow.common.animation_review_payload import read_animation_review_payload
from workflow.domains.character_animation import sprite_sheet_editor


class AnimationRevisionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('workflow.common.animation_revisions.current_review_year', return_value='26'))
        temporary_review_root = WORKFLOW_REPO_ROOT/'.tmp/test'
        temporary_review_root.mkdir(parents=True, exist_ok=True)
        self.review_root_path = Path(self.enterContext(tempfile.TemporaryDirectory(dir=temporary_review_root)))
        self.enterContext(patch.dict('os.environ', SLIME_ASSETS_ROOT=str(self.review_root_path/'assets')))
        self.enterContext(patch('workflow.common.animation_revisions.ANIMATION_REVIEW_ROOT', self.review_root_path/'history'))

    def test_anchor_versions_and_old_coordinates(self):
        source_sheet_records = []
        for current_direction_name in sorted(DIRECTION_NAME_VALUES):
            source_sheet_name = current_direction_name+'.png'
            Image.new('RGBA',(32,32),'blue').save(self.review_root_path/source_sheet_name)
            source_sheet_records.append(dict(direction=current_direction_name,image=source_sheet_name,size=[32,32]))
        (self.review_root_path/'result.json').write_text(json.dumps(
            dict(layout=[1,1],frame_duration_ms=167,outputs=source_sheet_records)))
        legacy_review_page = self.review_root_path/'anchors.html'
        legacy_review_page.write_text('original')
        anchor_input_options = Namespace(root=self.review_root_path,animation_id='monster.fox.hurt',
                                         animation_version='test',coordinates=None)
        for invalid_version_label in ('4','candidate-2026-09-20','v2','v1-r0','v1-r01','v1-r2','v1-r1000000000'):
            anchor_input_options.animation_version = invalid_version_label
            with self.assertRaises(ValueError):
                build_animation_anchors(anchor_input_options)
        for candidate_version_label in ('v1','main','test','r26.2'):
            anchor_input_options.animation_version = candidate_version_label
            generated_review_page = build_animation_anchors(anchor_input_options)
            expected_version_label = 'r26.1' if candidate_version_label == 'test' else candidate_version_label
            self.assertEqual(generated_review_page.name, f'anchors-{expected_version_label}.html')
            generated_review_payload = read_animation_review_payload(generated_review_page.read_text())
            generated_source_metadata = generated_review_payload['sourceMetadata']
            self.assertEqual(generated_source_metadata['animationVersion'], expected_version_label)
            self.assertIn(expected_version_label, generated_source_metadata['exportFilename'])
        previous_coordinate_path = self.review_root_path/'old.json'
        previous_coordinate_data = dict(schemaVersion=1,artifactType='character-animation-anchor-review',
            coordinateMode='anchor',description='과거 검수',source=dict(animationId=anchor_input_options.animation_id,
            animationVersion='candidate-2026-09-20', sheets=generated_source_metadata['sheets']),frames=[])
        for current_frame_record in generated_review_payload['frames']:
            previous_coordinate_data['frames'].append(dict(
                {field:current_frame_record[field] for field in ('frameId','direction','image','rect','anchor')},
                points=[current_frame_record['anchor']]))
        # 실제 생성 페이지에서 내보낸 셀·시트로만 해당 회차를 저장한다.
        history = self.review_root_path/'history/animation-anchor-edits'
        self.enterContext(patch.object(anchor_history, 'ANCHOR_HISTORY_ROOT', history))
        candidate = deepcopy(previous_coordinate_data)
        candidate['source']['animationVersion'] = 'r26.2'

        def save(document, apply=False):
            return execute_management_command('character-animation', 'anchor-save',
                                              {'document': document, 'apply_registered': apply})

        with self.assertRaisesRegex(ValueError, '출처'):
            save(dict(candidate, source=dict(candidate['source'], animationVersion='v1')))
        with self.assertRaisesRegex(ValueError, '좌표 형식'):
            save(dict(candidate, artifactType='character-standing-anchor-review'))
        alternate = deepcopy(candidate)
        alternate['coordinateMode'] = 'foot-centers'
        for frame in alternate['frames']:
            frame['points'] = [dict(x=2,y=3), dict(x=5,y=3)]
        with self.assertRaisesRegex(ValueError, '좌표 형식'):
            save(alternate)
        actual = self.review_root_path / candidate['source']['sheets'][0]['image']
        original = actual.read_bytes()
        Image.new('RGBA',(32,32),'red').save(actual)
        with self.assertRaisesRegex(ValueError, '시트 파일'):
            save(candidate)
        actual.write_bytes(original)
        first = save(candidate)
        candidate['frames'][0]['anchor']['x'] += 1
        self.assertNotEqual(first['id'], save(candidate)['id'])
        with self.assertRaisesRegex(ValueError, '확정본'):
            save(candidate, True)
        for invalid in ('1', 'v2', 'candidate', 'r0', 'r01', 'r3', 'r1000000000'):
            with self.subTest(version=invalid), self.assertRaises(ValueError):
                save(dict(candidate, source=dict(candidate['source'], animationVersion=invalid)))
        for field in ('hash', 'cell', 'id'):
            changed = deepcopy(candidate)
            if field == 'hash':
                changed['source']['sheets'][0]['sha256'] = '0' * 64
            elif field == 'cell':
                changed['frames'][0]['rect']['width'] += 1
            else:
                changed['source']['animationId'] = 'other.hurt'
            with self.subTest(field=field), self.assertRaises(ValueError):
                save(changed)
        self.assertEqual(len(list(history.glob('*/*/result.json'))), 2)
        previous_coordinate_path.write_text(json.dumps(previous_coordinate_data))
        anchor_input_options.coordinates = previous_coordinate_path
        anchor_input_options.animation_version = 'test'
        self.assertEqual(build_animation_anchors(anchor_input_options).name,'anchors-r26.3.html')
        external_coordinate_path = self.review_root_path/'external.json'
        external_coordinate_data = dict(previous_coordinate_data, source=dict(previous_coordinate_data['source'],animationVersion='v1-r21'))
        external_coordinate_path.write_text(json.dumps(external_coordinate_data))
        anchor_input_options.coordinates = external_coordinate_path
        self.assertEqual(build_animation_anchors(anchor_input_options).name,'anchors-r26.4.html')
        self.assertEqual(legacy_review_page.read_text(),'original')
        self.assertEqual(json.loads(previous_coordinate_path.read_bytes()),previous_coordinate_data)

    def test_hidden_legacy_history_stays_separate_and_remains_readable(self):
        from workflow.common.animation_revisions import allocate_animation_revision
        history = self.review_root_path/'history/animation-anchor-edits'
        self.enterContext(patch.object(anchor_history, 'ANCHOR_HISTORY_ROOT', history))
        identifier = '2026-01-02_03-04-05-1234abcd'
        folder = anchor_history.resolve_anchor_history_directory(identifier)
        folder.mkdir(parents=True)
        source = dict(animationId='test.idle', animationVersion='r12',
                      sheets=[dict(image='sheet.png', sha256='a'*64)])
        (folder/'result.json').write_text(json.dumps(dict(id=identifier, source=source)))
        (folder/'history-hidden.json').write_text('{"hidden":true}')
        document = dict(schemaVersion=1, artifactType='character-animation-anchor-review',
                        description='기존 검수', coordinateMode='anchor', source=dict(source, animationVersion='v2'),
                        frames=[dict(frameId='0', direction='down_left', image='sheet.png',
                                     rect=dict(x=0,y=0,width=10,height=10), points=[dict(x=1,y=2)], anchor=dict(x=1,y=2))])
        (folder/'coordinates.json').write_text(json.dumps(document))
        self.assertEqual(anchor_history.execute_anchor_history_command('anchor-load', {'id':identifier})['document'], document)
        with self.assertRaises(ValueError):
            anchor_history.execute_anchor_history_command('anchor-save', {'document':document})
        with allocate_animation_revision('test.idle', output_history_root=self.review_root_path) as version:
            self.assertEqual(version, 'r26.1')

    def test_incomplete_receipts_reserve_numbers_without_reuse(self):
        from workflow.common.animation_revisions import allocate_animation_revision
        identifier = 'test.hurt'
        directory = self.review_root_path / 'assets/.local/sprite-revisions' / identifier / 'generated'
        directory.mkdir(parents=True)
        originals = {
            1: b'{',
            2: b'[]',
            3: b'{"animationId":"other.hurt","version":"v1-r3","sourceKey":"one"}',
            4: b'{"animationId":"test.hurt","version":"v1-r1","sourceKey":"one"}',
            5: b'{"animationId":"test.hurt","version":"v1-r5","sourceKey":"two","sourceKey":"one"}',
            6: b'{"sourceKey":"one"}',
        }
        for number, data in originals.items():
            (directory / f'r26.{number}.json').write_bytes(data)
        with self.assertLogs('workflow.common.animation_revisions', level='WARNING'):
            with self.assertRaisesRegex(ValueError, '다음 테스트 회차'):
                with allocate_animation_revision(identifier, 'r26.6', candidate_source_key='one'):
                    self.fail('불완전한 회차를 재사용했습니다.')
            for key, expected in [('one', 'r26.7'), ('two', 'r26.8'), ('one', 'r26.7')]:
                with allocate_animation_revision(identifier, candidate_source_key=key) as version:
                    self.assertEqual(version, expected)
        for number, data in originals.items():
            self.assertEqual((directory / f'r26.{number}.json').read_bytes(), data)

    def test_conflicting_candidate_receipts_are_not_selected_by_directory_order(self):
        from workflow.common.animation_revisions import allocate_animation_revision
        identifier = 'test.hurt'
        directory = self.review_root_path / 'assets/.local/sprite-revisions' / identifier / 'generated'
        directory.mkdir(parents=True)
        for version in ('r26.1', 'r26.2'):
            (directory / (version + '.json')).write_text(json.dumps(
                dict(animationId=identifier, version=version, sourceKey='one')))
        with self.assertRaisesRegex(ValueError, '여러 회차'):
            with allocate_animation_revision(identifier, candidate_source_key='one'):
                self.fail('중복 발급된 회차를 선택했습니다.')
        self.assertEqual(len(list(directory.iterdir())), 2)

    def test_damaged_history_does_not_block_other_actions(self):
        from workflow.common.animation_revisions import allocate_animation_revision
        directory = self.review_root_path/'history/animation-anchor-edits/day/run'
        directory.mkdir(parents=True)
        (directory/'result.json').write_bytes(b'{')
        (directory/'coordinates.json').write_text(json.dumps(dict(source=dict(
            animationId='old.idle', animationVersion='r26.9'))))
        for identifier, expected in [('other.walk','r26.1'), ('old.idle','r26.10')]:
            with self.assertLogs('workflow.common.animation_revisions', level='WARNING'):
                with allocate_animation_revision(identifier, output_history_root=self.review_root_path) as version:
                    self.assertEqual(version, expected)
        (directory/'coordinates.json').write_bytes(b'[]')
        (directory/'request.json').write_text(json.dumps(dict(document=dict(source=dict(
            animationId='old.idle', animationVersion='r26.14')))))
        with self.assertLogs('workflow.common.animation_revisions', level='WARNING'):
            with allocate_animation_revision('old.idle', output_history_root=self.review_root_path) as version:
                self.assertEqual(version, 'r26.15')
        (directory/'request.json').write_bytes(b'null')
        with self.assertLogs('workflow.common.animation_revisions', level='WARNING'):
            with allocate_animation_revision('other.walk', output_history_root=self.review_root_path) as version:
                self.assertEqual(version, 'r26.2')
        self.assertEqual((directory/'result.json').read_bytes(), b'{')

    def test_manager_uses_numeric_revision_and_preserves_manual_entry(self):
        from workflow.build_frame_manager import select_walking_anchor_page
        from workflow.build_animation_anchors import publish_anchor_page
        default_entry_path = self.review_root_path/'anchors.html'
        for current_revision_number in (2,10):
            selected_review_page = self.review_root_path/f'anchors-v1-r{current_revision_number}.html'
            publish_anchor_page(selected_review_page, selected_review_page.name)
            self.assertTrue(default_entry_path.read_text().endswith(selected_review_page.name))
        self.assertEqual(select_walking_anchor_page(self.review_root_path),selected_review_page)
        default_entry_path.write_text('manual')
        publish_anchor_page(self.review_root_path/'anchors-r11.html','new')
        self.assertEqual(default_entry_path.read_text(),'manual')

    def test_hurt_candidate_identity_and_repeated_read(self):
        candidate_run_directory = self.review_root_path/'2026-12-13_23-15-15'/'beast'
        candidate_run_directory.mkdir(parents=True)
        candidate_sheet_path = candidate_run_directory/'sheet.png'
        Image.new('RGBA',(80,10),'red').save(candidate_sheet_path)
        candidate_reference_path = candidate_run_directory/'reference.json'
        candidate_reference_path.write_text(json.dumps(dict(sheet_sha256=sha256(candidate_sheet_path.read_bytes()).hexdigest())))
        candidate_coordinate_path = candidate_run_directory/'coordinates.json'
        candidate_frame_records = [dict(frameId=str(index),rect=dict(x=index*10,y=0,width=10,height=10),
                                       anchor=dict(x=5,y=8)) for index in range(8)]
        candidate_coordinate_path.write_text(json.dumps(dict(sheet=dict(width=80,height=10),frames=candidate_frame_records)))
        self.enterContext(patch.object(sprite_sheet_editor,'MONSTER_HURT_REVIEW_ROOT',self.review_root_path))
        for expected_version_label in ('r26.1','r26.2'):
            original_file_bytes = {path:path.read_bytes() for path in candidate_run_directory.iterdir()}
            for repeated_read_index in range(2):
                current_review_result = sprite_sheet_editor.read_monster_hurt_review_candidate('beast')
                self.assertEqual(current_review_result['animation']['version'], expected_version_label)
                self.assertEqual(current_review_result['review']['version'], expected_version_label)
            self.assertEqual({path:path.read_bytes() for path in candidate_run_directory.iterdir()}, original_file_bytes)
            candidate_frame_records[0]['anchor']['x'] += 1
            candidate_coordinate_path.write_text(json.dumps(dict(sheet=dict(width=80,height=10),frames=candidate_frame_records)))

    def test_year_rollover_keeps_issued_candidates(self):
        from workflow.common.animation_revisions import allocate_animation_revision
        from workflow.build_frame_manager import select_walking_anchor_page
        folder = self.review_root_path / 'assets/.local/sprite-revisions/test.walk/generated'
        folder.mkdir(parents=True)
        for version in ('r99', 'v1-r100', 'r25.30', 'r26.10', 'r26.9'):
            (folder / (version + '.json')).write_text(json.dumps(dict(
                animationId='test.walk', version=version, sourceKey=version)))
            (self.review_root_path / f'anchors-{version}.html').touch()
        self.assertEqual(select_walking_anchor_page(self.review_root_path).name, 'anchors-r26.10.html')
        for key, expected in [('v1-r100','v1-r100'), ('new','r26.11')]:
            with allocate_animation_revision('test.walk', candidate_source_key=key) as version:
                self.assertEqual(version, expected)
        with patch('workflow.common.animation_revisions.current_review_year', return_value='27'):
            for key, expected in [('new','r26.11'), ('next','r27.1')]:
                with allocate_animation_revision('test.walk', candidate_source_key=key) as version:
                    self.assertEqual(version, expected)
