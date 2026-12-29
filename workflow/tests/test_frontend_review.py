"""프론트엔드 애니메이션 탐색과 원본 좌표·파일 경계 검증."""
import json
import yaml
from pathlib import Path
import tempfile
import unittest
from PIL import Image
from workflow.build_frontend_review import resolve_review_label, DEFAULT_MANAGEMENT_TOOL_PAGE_RECORDS, load_animation_review, load_animation_labels, read_source_metadata, REVIEW_DIRECTION_NAMES
from workflow.serve import parse_review_arguments, prepare_review_directory
from unittest.mock import patch


class FrontendReviewTests(unittest.TestCase):
    def test_frontend_build_holds_shared_lock(self):
        import fcntl
        from workflow import build_frontend_review as builder
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def inspect_lock(*args):
                with (root / '.tmp/frontend-review-build.lock').open('a') as other:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(other.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return root / 'result'
            with patch.object(builder, 'WORKFLOW_REPO_ROOT', root), \
                 patch.object(builder, '_build_frontend_review_locked', side_effect=inspect_lock):
                self.assertEqual(builder.build_frontend_review(root), root / 'result')
            with (root / '.tmp/frontend-review-build.lock').open('a') as other:
                fcntl.flock(other.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_review_rebuild_preserves_generator_histories(self):
        from workflow.build_frontend_review import clear_generated_review_files
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            review_output_path = Path(temporary_directory_name)
            for history_service_name in ('minimax-h3-image','kimodo','dwpose','minimax-h3-i2v'):
                history_record_path = review_output_path/history_service_name/'record.json'
                history_record_path.parent.mkdir()
                history_record_path.write_text('preserved')
            (review_output_path/'preview.html').write_text('generated')
            clear_generated_review_files(review_output_path)
            self.assertFalse((review_output_path/'preview.html').exists())
            for history_service_name in ('minimax-h3-image','kimodo','dwpose','minimax-h3-i2v'):
                self.assertEqual((review_output_path/history_service_name/'record.json').read_text(),'preserved')

    def setUp(self):
        self.temporary_asset_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_asset_directory.cleanup)
        self.frontend_asset_root = Path(self.temporary_asset_directory.name)
        self.animation_metadata_path = self.frontend_asset_root/'idle.animation.json'
        Image.new('RGBA', (16, 16)).save(self.frontend_asset_root/'idle.png')
        self.animation_source_data = {'animationId': 'monster.test.idle', 'version': '1', 'sheet': {'width': 16, 'height': 16}, 'frames': [], 'clips': []}
        for current_direction_name in REVIEW_DIRECTION_NAMES:
            current_frame_identifier = current_direction_name+'.0'
            self.animation_source_data['frames'].append({'frameId': current_frame_identifier, 'rect': {'x': 0, 'y': 0, 'width': 16, 'height': 16}, 'anchor': {'x': 7.5, 'y': 12.25}})
            self.animation_source_data['clips'].append({'clipId': 'idle.'+current_direction_name, 'action': 'idle', 'direction': current_direction_name, 'frames': [{'frameId': current_frame_identifier, 'durationMs': 250}], 'loop': True, 'nextClipId': None})
        self.write_source_fixture()

    def write_source_fixture(self):
        self.animation_metadata_path.write_text(json.dumps(self.animation_source_data))

    def test_review_accepts_only_confirmed_history(self):
        self.animation_source_data.update(version='v1', historyId='job-1')
        self.write_source_fixture()
        _, metadata, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual(metadata['animationVersion'], 'v1')
        for version, history in [('v2', 'job-1'), ('v1', ''), ('v1', 1)]:
            self.animation_source_data.update(version=version, historyId=history)
            self.write_source_fixture()
            with self.assertRaisesRegex(ValueError, '이력 ID'):
                load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_legacy_monster_review_size_without_registered_height(self):
        for species, size in [('slime', 'small'), ('giant', 'large'), ('unknown', 'medium')]:
            with self.subTest(species=species):
                self.animation_source_data['animationId'] = f'monster.{species}.idle'
                self.write_source_fixture()
                _, metadata, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
                self.assertEqual(metadata['runtimeScale']['defaultSizeClass'], size)
                self.assertEqual(metadata['runtimeScale']['baseHeight'], 80)

    def test_monster_review_uses_registered_size_once(self):
        for height, size, base in [(40, 'small', 80), (80, 'medium', 80), (120, 'large', 80), (160, 'huge', 80), (92, 'medium', 92)]:
            (self.frontend_asset_root/'idle.source.yaml').write_text(f'gameBodyHeight: {height}\nreferenceBodyHeight: 11.25\n')
            _, metadata, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
            self.assertEqual(metadata['runtimeScale'], {'actorKind': 'monster', 'sourceHeight': 11.25,
                                                        'baseHeight': base, 'defaultSizeClass': size})

    def test_integer_fps_rounding_preserves_original_clip_durations(self):
        current_duration_values = [167,166,167,167]
        for current_clip_record,current_duration_value in zip(self.animation_source_data['clips'],current_duration_values):
            current_clip_record['frames'][0]['durationMs'] = current_duration_value
        self.write_source_fixture()
        current_frame_records,current_source_metadata,_ = load_animation_review(self.frontend_asset_root,self.animation_metadata_path)
        self.assertEqual([current_frame_record['durationMs'] for current_frame_record in current_frame_records],current_duration_values)
        self.assertEqual(current_source_metadata['clips'],self.animation_source_data['clips'])
        self.assertEqual(current_source_metadata['frameDurationMs'],sum(current_duration_values)/len(current_duration_values))
        self.animation_source_data['clips'][0]['frames'][0]['durationMs'] = 250
        self.write_source_fixture()
        with self.assertRaises(ValueError):
            load_animation_review(self.frontend_asset_root,self.animation_metadata_path)

    def test_hurt_clip_preserves_centisecond_rounding(self):
        clip = self.animation_source_data['clips'][0]
        clip['loop'] = False
        durations = [170, 160, 170, 170, 160, 170, 170, 160]
        frame = self.animation_source_data['frames'][0]
        frames = [dict(frame, frameId=f"{clip['direction']}.{index}") for index in range(len(durations))]
        clip['frames'] = [
            {'frameId': item['frameId'], 'durationMs': duration}
            for item, duration in zip(frames, durations)
        ]
        self.animation_source_data.update(frames=frames, clips=[clip])
        self.write_source_fixture()
        records, metadata, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual([record['durationMs'] for record in records], durations)
        self.assertEqual(metadata['clips'], [clip])

        clip['frames'].pop()
        self.write_source_fixture()
        with self.assertRaisesRegex(ValueError, '참조하지 않은 프레임'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_anchor_version_uses_declared_sheet(self):
        import hashlib
        self.animation_metadata_path = self.frontend_asset_root/'idle-anchor-v3.animation.json'
        self.write_source_fixture()
        source_manifest_path = self.frontend_asset_root/'source.json'
        source_manifest_record = {'image':'idle.png','sha256':hashlib.sha256((self.frontend_asset_root/'idle.png').read_bytes()).hexdigest()}
        source_manifest_path.write_text(json.dumps(source_manifest_record))
        _, _, source_image_paths = load_animation_review(self.frontend_asset_root,self.animation_metadata_path)
        self.assertEqual(source_image_paths,{self.frontend_asset_root/'idle.png'})
        for invalid_sheet_name in ('../idle.png','missing.png'):
            source_manifest_path.write_text(json.dumps({**source_manifest_record,'image':invalid_sheet_name}))
            with self.assertRaises(ValueError):
                load_animation_review(self.frontend_asset_root,self.animation_metadata_path)

    def test_versioned_source_takes_precedence_over_shared_source(self):
        import hashlib
        Image.new('RGBA', (8, 8)).save(self.frontend_asset_root/'old.png')
        (self.frontend_asset_root/'source.json').write_text(json.dumps({'image': 'old.png'}))
        current_image_hash = hashlib.sha256((self.frontend_asset_root/'idle.png').read_bytes()).hexdigest()
        (self.frontend_asset_root/'idle.source.json').write_text(json.dumps({'image': 'idle.png', 'sha256': current_image_hash}))
        _, _, current_image_paths = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual(current_image_paths, {self.frontend_asset_root/'idle.png'})
        (self.frontend_asset_root/'idle.source.yaml').write_text('image: idle.png\n')
        with self.assertRaises(ValueError):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_original_fractional_coordinates_survive(self):
        original_metadata_bytes = self.animation_metadata_path.read_bytes()
        review_frame_records, review_source_metadata, source_image_paths = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual(len(review_frame_records), 4)
        self.assertEqual(review_frame_records[0]['anchor'], {'x': 7.5, 'y': 12.25})
        self.assertEqual(review_source_metadata['frameDurationMs'], 250)
        self.assertEqual(len(source_image_paths), 1)
        self.assertEqual(self.animation_metadata_path.read_bytes(), original_metadata_bytes)

    def test_frame_markers_are_preserved_and_checked(self):
        markers = [{'clipId': 'idle.down_left', 'frameIndex': 0, 'type': 'hit'}]
        self.animation_source_data['markers'] = markers
        self.write_source_fixture()
        _, metadata, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual(metadata['markers'], markers)
        self.animation_source_data['markers'] = [{'clipId': 'idle.down_left', 'frameIndex': 1, 'type': 'hit'}]
        self.write_source_fixture()
        with self.assertRaises(ValueError):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_anchor_outside_frame_is_preserved(self):
        self.animation_source_data['frames'][0]['anchor'] = {'x': -2.5, 'y': 20.5}
        self.write_source_fixture()
        frames, _, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual(frames[0]['anchor'], {'x': -2.5, 'y': 20.5})

    def test_single_direction_action_numbered_frames(self):
        frame = self.animation_source_data['frames'][1]
        clip = self.animation_source_data['clips'][1]
        self.animation_source_data.update(frames=[frame], clips=[clip])
        clip.update(action='slash', clipId='slash.down_right')
        for identifier in ('slash.0', 'walk.0', 'down_left.0'):
            with self.subTest(identifier=identifier):
                frame['frameId'] = clip['frames'][0]['frameId'] = identifier
                self.write_source_fixture()
                if identifier == 'slash.0':
                    frames, _, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
                    self.assertEqual((frames[0]['frameId'], frames[0]['direction']), ('slash.0', 'down_right'))
                else:
                    with self.assertRaisesRegex(ValueError, '불일치'):
                        load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_front_right_single_direction_loads(self):
        self.animation_source_data['frames'] = [self.animation_source_data['frames'][1]]
        self.animation_source_data['clips'] = [self.animation_source_data['clips'][1]]
        self.write_source_fixture()
        current_frame_records, current_source_metadata, current_image_paths = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual(current_frame_records[0]['direction'], 'down_right')
        self.assertEqual(current_source_metadata['clips'][0]['direction'], 'down_right')
        self.assertEqual(current_image_paths, {self.frontend_asset_root/'idle.png'})

    def test_rest_multiple_actions_preserve_hold_policy(self):
        self.animation_source_data['animationId'] = 'character.default.white-shirt.rest'
        self.animation_source_data['frames'] = self.animation_source_data['frames'][:1]
        original_clip_record = self.animation_source_data['clips'][0]
        self.animation_source_data['clips'] = [dict(original_clip_record, clipId=action_name_value+'.down_left', action=action_name_value, loop=False) for action_name_value in ('rest-entry', 'idle', 'rest-exit')]
        (self.frontend_asset_root/'source.yaml').write_text('referenceBodyHeight: 353\ngameBodyHeight: 80\n')
        self.write_source_fixture()
        review_frame_records, review_source_metadata, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual(len(review_frame_records), 1)
        self.assertEqual(review_source_metadata['clips'], self.animation_source_data['clips'])
        self.assertEqual(review_source_metadata['runtimeScale']['sourceHeight'], 353)
        self.animation_source_data['clips'].append(self.animation_source_data['clips'][0])
        self.write_source_fixture()
        with self.assertRaisesRegex(ValueError, '중복'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_missing_image_is_explicit_failure(self):
        (self.frontend_asset_root/'idle.png').unlink()
        with self.assertRaisesRegex(ValueError, '파일 누락'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_yaml_character_source_height(self):
        self.animation_source_data['animationId'] = 'character.default.white-shirt.walk'
        self.write_source_fixture()
        source_metadata_path = self.frontend_asset_root/'source.yaml'
        source_metadata_path.write_text('referenceBodyHeight: 352\ngameBodyHeight: 80\n')
        _, review_source_metadata, _ = load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        self.assertEqual(review_source_metadata['runtimeScale']['sourceHeight'], 352)
        self.assertEqual(review_source_metadata['runtimeScale']['baseHeight'], 80)
        source_metadata_path.write_text('referenceBodyHeight: 352\nreferenceBodyHeight: 288\n')
        with self.assertRaisesRegex(ValueError, '중복 필드'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)
        source_metadata_path.write_text('referenceBodyHeight: .nan\n')
        with self.assertRaisesRegex(ValueError, 'referenceBodyHeight'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_duplicate_source_formats_fail(self):
        (self.frontend_asset_root/'source.yaml').write_text('{}')
        (self.frontend_asset_root/'source.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, '원본이 중복'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_duplicate_and_unknown_fields_fail(self):
        self.animation_metadata_path.write_text('{"version":"1","version":"2"}')
        with self.assertRaisesRegex(ValueError, '중복 필드'):
            read_source_metadata(self.animation_metadata_path)
        self.animation_source_data['unknown'] = True
        self.write_source_fixture()
        with self.assertRaisesRegex(ValueError, '알 수 없는 필드'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_invalid_frame_bounds_fail(self):
        self.animation_source_data['frames'][0]['rect']['width'] = 17
        self.write_source_fixture()
        with self.assertRaisesRegex(ValueError, '시트 경계'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_external_image_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as outside_directory_name:
            outside_image_path = Path(outside_directory_name)/'outside.png'
            Image.new('RGBA', (16, 16)).save(outside_image_path)
            (self.frontend_asset_root/'idle.png').unlink()
            (self.frontend_asset_root/'idle.png').symlink_to(outside_image_path)
            with self.assertRaisesRegex(ValueError, '루트 밖'):
                load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_source_sheet_hash_is_checked(self):
        (self.frontend_asset_root/'source.json').write_text(json.dumps({'sheets': [{'direction': current_direction_name, 'image': 'idle.png', 'sha256': 'incorrect'} for current_direction_name in REVIEW_DIRECTION_NAMES]}))
        with self.assertRaisesRegex(ValueError, '해시 불일치'):
            load_animation_review(self.frontend_asset_root, self.animation_metadata_path)

    def test_review_reports_missing_label_without_exposing_id(self):
        missing = []
        label = resolve_review_label('monster.unknown.idle', {}, report_missing=missing.append)
        self.assertEqual(label, '한국어 라벨 미등록')
        self.assertEqual(missing, ['monster.unknown.idle'])

    def test_companion_action_label_uses_one_unambiguous_name(self):
        labels = {'character.mire.idle': '미레 · 대기'}
        key = 'character.mire.attack'
        self.assertEqual(resolve_review_label(key, labels), '미레 · 공격')
        for unknown in ('monster.mire.attack', 'character.other.attack', 'character.mire.unknown'):
            with self.assertRaises(ValueError):
                resolve_review_label(unknown, labels)
        labels['character.mire.walk'] = '다른 이름 · 걷기'
        with self.assertRaises(ValueError):
            resolve_review_label(key, labels)
        labels[key] = '미레 · 조사봉 공격'
        self.assertEqual(resolve_review_label(key, labels), labels[key])

    def test_korean_labels_are_loaded_from_data(self):
        (self.frontend_asset_root/'animation-labels.yaml').write_text('schemaVersion: 1\nanimations:\n  - animationId: monster.test.idle\n    displayNameKo: 시험 몬스터 · 대기\n')
        self.assertEqual(load_animation_labels(self.frontend_asset_root), {'monster.test.idle': '시험 몬스터 · 대기'})

    def test_invalid_label_records_fail(self):
        for invalid_label_value in ('', '   ', 123, 'English only', ' 줄바꿈', '이름\n두 줄'):
            with self.subTest(label=invalid_label_value):
                (self.frontend_asset_root/'animation-labels.yaml').write_text(yaml.safe_dump({'schemaVersion': 1, 'animations': [{'animationId': 'monster.test.idle', 'displayNameKo': invalid_label_value}]}, allow_unicode=True))
                with self.assertRaisesRegex(ValueError, 'displayNameKo'):
                    load_animation_labels(self.frontend_asset_root)

    def test_duplicate_label_fields_and_ids_fail(self):
        for label_catalog_text in ('schemaVersion: 1\nschemaVersion: 1\nanimations: []', 'schemaVersion: 1\nanimations:\n  - {animationId: monster.test.idle, displayNameKo: 시험}\n  - {animationId: monster.test.idle, displayNameKo: 시험}'):
            (self.frontend_asset_root/'animation-labels.yaml').write_text(label_catalog_text)
            with self.assertRaisesRegex(ValueError, '중복'):
                load_animation_labels(self.frontend_asset_root)

    def test_manager_source_includes_default_management_tools(self):
        default_tool_identifier_values={current_page_record['id'] for current_page_record in DEFAULT_MANAGEMENT_TOOL_PAGE_RECORDS}
        self.assertEqual(default_tool_identifier_values,{'expression-generator','writer-agent'})
        self.assertTrue(all(current_page_record['uiMode'] in ('react', 'archive') for current_page_record in DEFAULT_MANAGEMENT_TOOL_PAGE_RECORDS))

    def test_repository_option_calls_snapshot_builder(self):
        parsed_argument_values = parse_review_arguments(['--frontend-repo', str(self.frontend_asset_root)])
        selected_ui_bundle_path = self.frontend_asset_root/'.tmp/2026-09-21_17-11-44/ui-review'
        with patch('workflow.serve.ensure_frontend_ui_review_bundle', return_value=selected_ui_bundle_path) as find_bundle_mock, patch('workflow.build_frontend_review.build_frontend_review', return_value=Path('/tmp/review-output')) as snapshot_builder_mock:
            self.assertEqual(prepare_review_directory(parsed_argument_values), Path('/tmp/review-output'))
            find_bundle_mock.assert_called_once_with(self.frontend_asset_root)
            snapshot_builder_mock.assert_called_once_with(self.frontend_asset_root, ui_bundle_directory=selected_ui_bundle_path)


if __name__ == '__main__':
    unittest.main()
