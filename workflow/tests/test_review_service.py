from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from review import service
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
        with patch.object(service.serve, 'snapshot_review_watch_paths', side_effect=[1, 2, 2, KeyboardInterrupt]), \
             patch.object(service, 'build', return_value=0) as build, patch.object(service.time, 'sleep'):
            with self.assertRaises(KeyboardInterrupt):
                service.watch(Path('/tmp/frontend'), service.ReviewStatus())
            self.assertEqual(build.call_count, 2)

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
        with patch.object(service.serve, 'snapshot_review_watch_paths', side_effect=[1, 1, 1, KeyboardInterrupt]), \
             patch.object(service, 'build', side_effect=[1, 0]) as build, \
             patch.object(service.time, 'monotonic', side_effect=[0, 1, 61]), patch.object(service.time, 'sleep'):
            with self.assertRaises(KeyboardInterrupt):
                service.watch(Path('/tmp/frontend'), service.ReviewStatus())
            self.assertEqual(build.call_count, 2)
