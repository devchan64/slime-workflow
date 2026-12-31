"""UI 검수 빌드의 manifest 검증과 독립 사본 전달을 확인한다."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow import serve

from workflow.import_ui_bundle import import_ui_bundle, load_ui_bundle


class UiBundleTests(unittest.TestCase):
    def make_bundle(self, temporary_directory_path):
        bundle_directory_path = temporary_directory_path/'bundle'
        (bundle_directory_path/'review').mkdir(parents=True)
        page_source_bytes = b'<html><body>review</body></html>'
        (bundle_directory_path/'review'/'sample.html').write_bytes(page_source_bytes)
        manifest_value = {
            'schemaVersion': 1, 'kind': 'slime-ui-review', 'sourceCommit': 'a'*40,
            'sourceDirty': False, 'createdAt': '2026-09-21T00:00:00Z',
            'pages': [{'id': 'sample-ui', 'label': 'UI 샘플', 'path': 'review/sample.html'}],
            'files': [{'path': 'review/sample.html', 'sha256': hashlib.sha256(page_source_bytes).hexdigest()}],
        }
        (bundle_directory_path/'manifest.json').write_text(json.dumps(manifest_value))
        return bundle_directory_path

    def test_snapshot_shares_only_verified_readonly_assets(self):
        import errno
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.make_bundle(root)
            asset = source/'assets/shared.js'
            asset.parent.mkdir()
            asset.write_bytes(b'shared')
            asset.chmod(0o444)
            record = json.loads((source/'manifest.json').read_text())
            record['files'].append(dict(path='assets/shared.js', sha256=hashlib.sha256(b'shared').hexdigest()))
            (source/'manifest.json').write_text(json.dumps(record))
            serve.snapshot_review_bundle(source, root/'snapshot')
            self.assertTrue(asset.samefile(root/'snapshot/assets/shared.js'))
            for name in ('manifest.json', 'review/sample.html'):
                self.assertFalse((source/name).samefile(root/'snapshot'/name))
            with patch.object(serve.os, 'link', side_effect=OSError(errno.EXDEV, 'cross-device')):
                serve.snapshot_review_bundle(source, root/'copy')
            self.assertFalse(asset.samefile(root/'copy/assets/shared.js'))
            asset.unlink()
            self.assertEqual(load_ui_bundle(root/'snapshot'), load_ui_bundle(root/'copy'))

    def test_review_source_hash_tracks_shared_renderer_and_asset_locks(self):
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_frontend_root = Path(current_temporary_directory)
            current_renderer_path = current_frontend_root/'packages/field-renderer/map-resource-plan.ts'
            current_renderer_path.parent.mkdir(parents=True)
            current_renderer_path.write_text('first renderer')
            current_lock_path = current_frontend_root/'map-assets.lock.yaml'
            current_lock_path.write_text('first lock')
            current_original_hash = serve.calculate_frontend_review_source_hash(current_frontend_root)
            current_renderer_path.write_text('updated renderer')
            current_renderer_hash = serve.calculate_frontend_review_source_hash(current_frontend_root)
            self.assertNotEqual(current_original_hash, current_renderer_hash)
            current_lock_path.write_text('updated lock')
            self.assertNotEqual(current_renderer_hash, serve.calculate_frontend_review_source_hash(current_frontend_root))

    def test_open_review_recovers_only_verified_cached_assets(self):
        from workflow.common.ui_bundle_cache import find_cached_review_bundle, read_cached_review_asset
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_cache_root = Path(current_temporary_directory)/'cache'
            current_cache_root.mkdir()
            current_bundle_path = self.make_bundle(current_cache_root)
            current_asset_path = current_bundle_path/'assets'/'field.png'
            current_asset_path.parent.mkdir()
            current_asset_path.write_bytes(b'valid-image-data')
            current_manifest_path = current_bundle_path/'manifest.json'
            current_manifest = json.loads(current_manifest_path.read_text())
            current_manifest['files'].append({'path':'assets/field.png', 'sha256':hashlib.sha256(current_asset_path.read_bytes()).hexdigest()})
            current_manifest_path.write_text(json.dumps(current_manifest))
            current_snapshot_path = current_cache_root/'snapshot'/'ui-review'
            current_snapshot_path.parent.mkdir()
            current_bundle_path.rename(current_snapshot_path)
            current_digest = hashlib.sha256((current_snapshot_path/'manifest.json').read_bytes()).hexdigest()[:16]
            current_url = '/ui-'+current_digest+'/assets/field.png'
            try:
                self.assertEqual(read_cached_review_asset(current_url,current_cache_root), (b'valid-image-data','image/png'))
                self.assertIsNotNone(read_cached_review_asset('/ui-'+current_digest+'/manifest.json',current_cache_root))
                self.assertIsNone(read_cached_review_asset('/ui-'+current_digest+'/assets/../manifest.json',current_cache_root))
                self.assertIsNone(read_cached_review_asset('/ui-'+current_digest+'/assets/missing.png',current_cache_root))
                (current_snapshot_path/'assets'/'field.png').write_bytes(b'tampered')
                self.assertIsNone(read_cached_review_asset(current_url,current_cache_root))
                (current_snapshot_path/'manifest.json').write_text('{}')
                self.assertIsNone(read_cached_review_asset(current_url,current_cache_root))
            finally:
                find_cached_review_bundle.cache_clear()

    def test_only_successful_versioned_images_are_reused(self):
        from workflow.common.ui_bundle_cache import is_cacheable_review_image
        image = '/ui-1234567890abcdef/assets/forest-clearing.png'
        self.assertTrue(is_cacheable_review_image(image, 200))
        self.assertFalse(is_cacheable_review_image(image, 404))
        self.assertFalse(is_cacheable_review_image('/assets/forest-clearing.png', 200))
        self.assertFalse(is_cacheable_review_image('/ui-1234567890abcdef/manifest.json', 200))

    def test_open_battlefield_keeps_its_billboards_across_publications(self):
        from workflow.build_frontend_review import publish_review
        from workflow.common.review_service import SOURCE, ENTRY
        from workflow.common.ui_bundle_cache import read_cached_review_asset

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            live = root / 'manager-current'
            cache = root / 'ui-review'
            unrelated = cache / 'source-snapshot'
            unrelated.mkdir(parents=True)
            urls = []

            def publish(image, ui_only):
                # 입력 폴더와 이전 발행 백업은 실제 빌드처럼 발행 직후 사라진다.
                with tempfile.TemporaryDirectory(dir=root) as build:
                    source = self.make_bundle(Path(build))
                    asset = source / 'assets' / 'rabbit-burrow.png'
                    asset.parent.mkdir()
                    asset.write_bytes(image)
                    manifest = source / 'manifest.json'
                    record = json.loads(manifest.read_text())
                    record['files'].append({'path': 'assets/rabbit-burrow.png',
                                            'sha256': hashlib.sha256(image).hexdigest()})
                    manifest.write_text(json.dumps(record))
                    staged = Path(build) / 'new'
                    staged.mkdir()
                    import_ui_bundle(source, staged, lambda *args: None)
                    (staged / SOURCE).write_text('{}')
                    (staged / ENTRY).write_text('review')
                    publish_review(staged, live, ui_only=ui_only)
                    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()[:16]
                    return f'/ui-{digest}/assets/rabbit-burrow.png'

            with patch('workflow.common.ui_bundle_cache.RETAINED_LIMIT', 2):
                for index, image in enumerate((b'first', b'second', b'third', b'fourth')):
                    urls.append(publish(image, ui_only=bool(index % 2)))
                    if index == 2:
                        self.assertEqual(read_cached_review_asset(urls[0], cache), (b'first', 'image/png'))
            self.assertIsNone(read_cached_review_asset(urls[0], cache))
            self.assertEqual(read_cached_review_asset(urls[1], cache), (b'second', 'image/png'))
            self.assertEqual(read_cached_review_asset(urls[2], cache), (b'third', 'image/png'))
            self.assertEqual((live / urls[3].lstrip('/')).read_bytes(), b'fourth')
            self.assertTrue(unrelated.is_dir())

    def test_imports_verified_bundle_as_independent_copy(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_directory_path = Path(temporary_directory_name)
            source_bundle_directory = self.make_bundle(temporary_directory_path)
            review_output_directory = temporary_directory_path/'output'
            review_output_directory.mkdir()
            page_records = import_ui_bundle(source_bundle_directory, review_output_directory, lambda *unused_trace_arguments: None)
            self.assertEqual(len(page_records), 1)
            copied_page_path = review_output_directory/page_records[0]['path']
            self.assertEqual(copied_page_path.read_text(), '<html><body>review</body></html>')
            self.assertIn('커밋 원본', page_records[0]['description'])

    def test_retired_terrain_preview_links_to_management(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            current_bundle_directory=self.make_bundle(Path(temporary_directory_name))
            current_manifest_path=current_bundle_directory/'manifest.json'
            current_manifest_record=json.loads(current_manifest_path.read_text())
            current_manifest_record['pages'][0]['id']='terrain-layout'
            current_manifest_path.write_text(json.dumps(current_manifest_record))
            current_output_directory=Path(temporary_directory_name)/'output'
            current_output_directory.mkdir()
            current_page_records=import_ui_bundle(current_bundle_directory,current_output_directory,lambda *current_trace_arguments:None)
            current_manager_markup=(current_output_directory/current_page_records[0]['path']).read_text()
            self.assertIn('/?tool=map-review-meadow&amp;category=field-map-review',current_manager_markup)
            self.assertNotIn('<iframe',current_manager_markup)

    def test_rebuild_reimports_same_bundle_without_deleting_history(self):
        from workflow.build_frontend_review import clear_generated_review_files
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_directory_path = Path(temporary_directory_name)
            source_bundle_directory = self.make_bundle(temporary_directory_path)
            review_output_directory = temporary_directory_path/'output'
            review_output_directory.mkdir()
            history_directory_path = review_output_directory/'future-generator'
            history_directory_path.mkdir()
            (history_directory_path/'record.json').write_text('preserved')
            unrelated_directory_path = review_output_directory/'ui-user-data'
            unrelated_directory_path.mkdir()
            for rebuild_sequence_index in range(3):
                clear_generated_review_files(review_output_directory)
                page_record_values = import_ui_bundle(source_bundle_directory, review_output_directory, lambda *unused_trace_arguments: None)
                self.assertEqual((review_output_directory/page_record_values[0]['path']).read_text(), '<html><body>review</body></html>')
                self.assertEqual((history_directory_path/'record.json').read_text(), 'preserved')
                self.assertTrue(unrelated_directory_path.exists())

    def test_review_reuses_reported_bundle_and_refreshes_latest(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            current_test_root = Path(temporary_directory_name).resolve()
            current_frontend_root = current_test_root/'frontend'
            current_source_path = current_frontend_root/'.tmp/older/ui-review'
            current_source_path.parent.mkdir(parents=True)
            self.make_bundle(current_test_root).rename(current_source_path)
            newer_bundle_path = current_frontend_root/'.tmp/newer/ui-review'
            newer_bundle_path.mkdir(parents=True)
            (newer_bundle_path/'manifest.json').write_text('{}')
            current_build_result = serve.subprocess.CompletedProcess([], 0, f'time/ui-review/complete {current_source_path}\n')
            with patch.object(serve, '__file__', str(current_test_root/'gui/serve.py')), patch.object(
                    serve.subprocess, 'run', return_value=current_build_result) as current_build_mock:
                current_snapshot_path = serve.ensure_frontend_ui_review_bundle(current_frontend_root)
                latest_record_path = current_snapshot_path.parent.parent/'latest.json'
                latest_record_path.write_text('{}')
                self.assertEqual(serve.ensure_frontend_ui_review_bundle(current_frontend_root), current_snapshot_path)
                self.assertEqual(json.loads(latest_record_path.read_text())['sourceBundle'], str(current_source_path))
                current_build_mock.assert_called_once()

    def test_invalid_cache_triggers_build_instead_of_reuse(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_directory_path = Path(temporary_directory_name)
            source_bundle_directory = self.make_bundle(temporary_directory_path)
            snapshot_parent_path = temporary_directory_path/'.tmp/ui-review/snapshot'
            snapshot_parent_path.mkdir(parents=True)
            source_bundle_directory.rename(snapshot_parent_path/'ui-review')
            original_bundle_path = temporary_directory_path/'.tmp/original/ui-review'
            original_bundle_path.parent.mkdir()
            self.make_bundle(temporary_directory_path).rename(original_bundle_path)
            (snapshot_parent_path/'ui-review-source.json').write_text(json.dumps({
                'sourceHash': 'test-source', 'sourceRepository': str(temporary_directory_path),
                'sourceBundle': str(original_bundle_path), 'snapshotBundle': str(snapshot_parent_path/'ui-review')}))
            (snapshot_parent_path/'ui-review/review/sample.html').write_text('changed')
            with patch.object(serve, '__file__', str(temporary_directory_path/'workflow/serve.py')), patch.object(serve, 'calculate_frontend_review_source_hash', return_value='test-source'), patch.object(serve.subprocess, 'run', side_effect=RuntimeError('build requested')) as rebuild_command_mock:
                with self.assertRaisesRegex(RuntimeError, 'build requested'):
                    serve.ensure_frontend_ui_review_bundle(temporary_directory_path)
                rebuild_command_mock.assert_called_once_with(['bash', str(serve.GAME_REVIEW_BUILD)], cwd=temporary_directory_path, stdout=serve.subprocess.PIPE, text=True)

    def test_rejects_changed_bundle_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_directory_path = Path(temporary_directory_name)
            source_bundle_directory = self.make_bundle(temporary_directory_path)
            (source_bundle_directory/'review'/'sample.html').write_text('changed')
            review_output_directory = temporary_directory_path/'output'
            review_output_directory.mkdir()
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                import_ui_bundle(source_bundle_directory, review_output_directory, lambda *unused_trace_arguments: None)

    def test_native_module_requires_registered_page_and_verified_javascript(self):
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_bundle_directory = self.make_bundle(Path(current_temporary_directory))
            current_manifest_path = current_bundle_directory/'manifest.json'
            current_manifest_record = json.loads(current_manifest_path.read_text())
            current_module_bytes = b'export function mountReviewPage(){}'
            (current_bundle_directory/'assets').mkdir()
            (current_bundle_directory/'assets/native.js').write_bytes(current_module_bytes)
            current_manifest_record.update(schemaVersion=2, componentModules={'sample-ui': 'assets/native.js'})
            current_manifest_record['files'].append({'path': 'assets/native.js', 'sha256': hashlib.sha256(current_module_bytes).hexdigest()})
            current_manifest_path.write_text(json.dumps(current_manifest_record))
            self.assertEqual(load_ui_bundle(current_bundle_directory)[0]['componentModules'], {'sample-ui': 'assets/native.js'})
            for current_invalid_modules in ({}, [], {'unknown': 'assets/native.js'}, {'sample-ui': 'assets/missing.js'}, {'sample-ui': 'review/sample.html'}, {'sample-ui': '../native.js'}, {'sample-ui': 'https://example.test/native.js'}):
                with self.subTest(componentModules=current_invalid_modules):
                    current_manifest_record['componentModules'] = current_invalid_modules
                    current_manifest_path.write_text(json.dumps(current_manifest_record))
                    with self.assertRaises(ValueError):
                        load_ui_bundle(current_bundle_directory)
            current_manifest_record['componentModules'] = {'sample-ui': 'assets/native.js'}
            current_manifest_path.write_text(json.dumps(current_manifest_record))
            (current_bundle_directory/'assets/native.js').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                load_ui_bundle(current_bundle_directory)


if __name__ == '__main__':
    unittest.main()
