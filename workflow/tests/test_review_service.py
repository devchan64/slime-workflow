from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import sys
import subprocess
import unittest
from unittest.mock import patch

from review import service
from workflow import build_frontend_review as builder
from workflow.common import review_service as contract
from workflow.common.management_catalog import load_manager_page_records, resolve_management_page_path


class ReviewServiceTests(unittest.TestCase):
    def test_empty_gui_and_published_result_do_not_require_build(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            args = service.serve.parse_review_arguments(['--external-review', '--watch'])
            self.assertIsNone(args.frontend_repo)
            with patch.object(service.serve, 'ensure_manager_root', side_effect=lambda: contract.ensure_manager_root(root)), \
                 patch.object(service.serve, 'prepare_review_directory', side_effect=AssertionError):
                self.assertEqual(service.serve.prepare_watched_review_directory(args)[0], root)
            source = root / 'manager-source.json'
            records = load_manager_page_records(source)
            monitor = next(item for item in records if item['id'] == 'review-monitor')
            self.assertEqual(resolve_management_page_path(monitor), '/management/frame/review-monitor/')
            source.write_text('{"frontendRepository":"test","pages":[]}')
            contract.ensure_manager_root(root)
            self.assertIn('frontendRepository', source.read_text())
            self.assertIsNotNone(service.last_publication(root))

    def test_failed_build_keeps_previous_success(self):
        status = service.ReviewStatus()
        status.start()
        status.finish(0)
        previous = status.data['lastSuccess']
        status.start()
        status.observe('time/frontend-review/heartbeat assets=10/293 log_bytes=42')
        status.observe('time/frontend-review/missing-animation-label monster.test')
        status.finish(1)
        self.assertEqual(status.data['state'], 'failed')
        self.assertEqual(status.data['lastSuccess'], previous)
        self.assertEqual(status.data['completed'], 10)
        self.assertEqual(status.data['missingLabels'], 1)

    def test_watch_coalesces_changes_and_does_not_repeat_same_snapshot(self):
        changed = (('/tmp/frontend/src/ui/a.ts', b'hash', 1),)
        with patch.object(service.serve, 'snapshot_review_watch_paths', side_effect=[(), changed, changed, KeyboardInterrupt]), \
             patch.object(service, 'build', autospec=True, return_value=0) as build, patch.object(service.time, 'sleep'):
            with self.assertRaises(KeyboardInterrupt):
                service.watch(Path('/tmp/frontend'), service.ReviewStatus())
            self.assertEqual(build.call_count, 2)
            self.assertEqual([call.kwargs['ui_only'] for call in build.call_args_list], [False, True])

    def test_manifest_then_consumer_lock_triggers_one_full_retry(self):
        manifest = ('/tmp/slime-assets/ledger/manifest.yaml', b'a', 1)
        lock = ('/tmp/consumer.yaml', b'b', 1)
        ui = ('/tmp/frontend/src/ui/a.ts', b'c', 1)
        snapshots = [(), (manifest,), (manifest, lock), (manifest, lock, ui), KeyboardInterrupt]
        with (
            patch.dict(os.environ, SLIME_MAP_CONSUMER_LOCK=lock[0], SLIME_ASSETS_ROOT='/tmp/slime-assets'),
            patch.object(service.serve, 'snapshot_review_watch_paths', side_effect=snapshots) as read,
            patch.object(service, 'build', autospec=True, side_effect=[1, 0]) as build,
            patch.object(service.time, 'sleep'),
            self.assertRaises(KeyboardInterrupt),
        ):
            service.watch(Path('/tmp/frontend'), service.ReviewStatus())
        self.assertIn(Path(lock[0]), read.call_args.args[0])
        self.assertEqual([call.kwargs['ui_only'] for call in build.call_args_list], [False, False])

    def test_inconsistent_map_stops_before_sprite_processing(self):
        mismatch = dict(status='mismatch', mismatched_paths=['assets/maps/sample.yaml'])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            frontend = root / 'frontend'
            frontend.mkdir()
            (frontend / 'package.json').touch()
            (root / 'slime-assets/assets/ui').mkdir(parents=True)
            with (
                patch('workflow.domains.map_assets.source_consistency.inspect_hermes_map_sources',
                      side_effect=[mismatch, subprocess.CalledProcessError(1, 'reader')]),
                patch.object(builder, 'load_review_sprite_sources') as sprites,
                patch.object(builder, 'publish_review') as publish,
                patch.object(builder, 'WORKFLOW_REPO_ROOT', root),
            ):
                for detail in ('sample.yaml', '등록부 조회 실패'):
                    with self.assertRaisesRegex(ValueError, detail):
                        builder.build_frontend_review(frontend)
                sprites.assert_not_called()
                publish.assert_not_called()

    def test_child_receives_ui_mode_only_for_partial_build(self):
        with TemporaryDirectory() as directory:
            script = Path(directory) / 'child.py'
            script.write_text("import os, pathlib\n"
                              "pathlib.Path(__file__).with_suffix('.txt').write_text("
                              "os.environ['SLIME_REVIEW_BUILD_ONLY'] + os.environ['SLIME_REVIEW_UI_ONLY'])")
            (script.parent/'bin').mkdir()
            (script.parent/'bin/python').symlink_to(sys.executable)
            with patch.object(service, 'BUILD_SCRIPT', script), patch.object(
                    service, 'resolve_management_ui_environment', return_value=Path(directory)):
                status = service.ReviewStatus()
                for partial, expected in [(True, '11'), (False, '10')]:
                    self.assertEqual(service.build(Path(directory), status, ui_only=partial), 0)
                    self.assertEqual(script.with_suffix('.txt').read_text(), expected)

    def test_content_watch_ignores_touch_and_detects_same_size_edit(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'sample.ts'
            cache = {}
            def snapshot():
                return service.serve.snapshot_review_watch_paths([path], digest_cache=cache)

            path.write_text('one')
            first = snapshot()
            os.utime(path, (1, 1))
            self.assertEqual(first, snapshot())
            path.write_text('two')
            os.utime(path, (1, 1))
            self.assertNotEqual(first, snapshot())
            path.unlink()
            self.assertEqual(snapshot(), ())
            self.assertFalse(cache)

    def test_shared_changes_require_full_build(self):
        root = Path('/tmp/frontend')
        for source in service.serve.GAME_REVIEW_INPUTS:
            self.assertTrue(service.only_ui_changed(root, [str(source/'updated.ts')]))
        self.assertFalse(service.only_ui_changed(root, [str(root/'review/obsolete.ts')]))
        for other in ('sprite-assets.lock.yaml', 'packages/core.js', '../slime-assets/ledger/manifest.yaml'):
            self.assertFalse(service.only_ui_changed(root, [str(root/'src/a.ts'), str(root/other)]))

    def test_ui_update_preserves_assets_and_removes_obsolete_bundle(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            live = root / '.tmp/manager-current'
            old = 'ui-1111111111111111'
            new = 'ui-2222222222222222'
            retained = ['sprite-assets.json', 'isloon-map-review/map-review.html',
                        'isloon-map-review/block-map-index.json', 'animation-1/anchors.html',
                        'frontend-review.log']
            for name in retained + [old+'/old.html', 'preview.html']:
                path = live / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('original')
            source = live / 'manager-source.json'
            source.write_text(json.dumps(dict(frontendRepository=str(root), assets=[{}],
                pages=[dict(path='animation-1/anchors.html'), dict(path=old+'/old.html')])))
            def import_bundle(bundle, staged, trace):
                (staged/new).mkdir()
                return [dict(path=new+'/new.html')]

            with patch.object(builder, 'WORKFLOW_REPO_ROOT', root), patch.dict(os.environ, {contract.UI_ONLY:'1'}), \
                 patch('workflow.import_ui_bundle.import_ui_bundle', side_effect=import_bundle), \
                 patch.object(builder, '_render_frontend_review') as full:
                builder.build_frontend_review(root, root)
                full.assert_not_called()
                self.assertFalse((live/old).exists())
                self.assertEqual(json.loads(source.read_text())['pages'][1]['path'], new+'/new.html')
                for name in retained:
                    self.assertEqual((live/name).read_text(), 'original')
                (live/retained[0]).unlink()
                full.side_effect = RuntimeError('전체 빌드 실패')
                previous = source.read_bytes()
                with self.assertRaises(RuntimeError):
                    builder.build_frontend_review(root, root)
                self.assertEqual(source.read_bytes(), previous)

    def test_offline_status(self):
        with patch.object(contract.HTTPConnection, 'request', side_effect=ConnectionRefusedError), \
             patch.object(contract, 'last_publication', return_value='2026-12-29T09:22:48+09:00'):
            self.assertEqual(contract.read_status(), dict(state='offline', lastSuccess='2026-12-29T09:22:48+09:00'))

    def test_external_mode_ignores_frontend_environment_and_gateway_port(self):
        from workflow.common.management_launcher import build_management_launch_command
        with patch.dict('os.environ', FRONTEND_REPOSITORY_PATH='../custom', MANAGEMENT_GATEWAY_PORT='18171'):
            gui = build_management_launch_command('gui', ['--watch', '--external-review'])
            worker = build_management_launch_command('review', ['--watch'])
        self.assertEqual(gui[2:], ['--watch', '--external-review'])
        self.assertEqual(worker[2:], ['--watch'])

    def test_failed_build_retries_after_delay(self):
        with patch.object(service.serve, 'snapshot_review_watch_paths', side_effect=[(), (), (), KeyboardInterrupt]), \
             patch.object(service, 'build', side_effect=[1, 0]) as build, \
             patch.object(service.time, 'monotonic', side_effect=[0, 1, 61]), patch.object(service.time, 'sleep'):
            with self.assertRaises(KeyboardInterrupt):
                service.watch(Path('/tmp/frontend'), service.ReviewStatus())
            self.assertEqual(build.call_count, 2)
