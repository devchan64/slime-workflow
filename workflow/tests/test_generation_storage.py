"""격리한 이력으로 실제 이동과 실패 시 복원을 검증한다."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import migrate_generation_history as migration
from workflow.common.generation_storage import resolve_generation_paths, managed_generation_path
from workflow.common.gpu_job_queue import identify_gpu_queue_source


class GenerationStorageTests(unittest.TestCase):
    def setUp(self):
        temporary_workspace_root = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_workspace_root.cleanup)
        self.current_test_root = Path(temporary_workspace_root.name).resolve()
        self.current_job_name = '2026-12-18_12-00-00-1234abcd'
        self.current_job_path = self.current_test_root/'.tmp/test/kimodo'/self.current_job_name
        self.current_job_path.mkdir(parents=True)
        self.current_index_path = self.current_test_root/'.tmp/manager-current/kimodo'/(self.current_job_name+'.json')
        self.current_index_path.parent.mkdir(parents=True)
        self.current_index_path.write_text(json.dumps(dict(id=self.current_job_name, job_path=str(self.current_job_path))))
        (self.current_job_path/'request.json').write_text('{}')
        (self.current_job_path/'status.json').write_text('{"status":"completed"}')
        (self.current_job_path/'gpu-command.json').write_text(json.dumps(dict(command=['run', str(self.current_job_path)])))

    def test_move_keeps_inputs_and_updates_owned_paths(self):
        self.assertEqual(migration.migrate_service_history(self.current_test_root, 'kimodo')['jobs'], 1)
        self.assertTrue(self.current_job_path.exists())
        migration.migrate_service_history(self.current_test_root, 'kimodo', apply_history_move=True)
        new_job_root, new_index_root = resolve_generation_paths(self.current_test_root, 'kimodo')
        new_job_path = new_job_root/self.current_job_name
        self.assertFalse(self.current_job_path.exists())
        self.assertTrue(managed_generation_path(self.current_test_root, new_job_path))
        self.assertFalse(managed_generation_path(self.current_test_root, new_index_root))
        self.assertEqual(identify_gpu_queue_source(new_job_path, 'image', self.current_test_root), 'kimodo')
        self.assertEqual(json.loads((new_index_root/self.current_index_path.name).read_bytes())['job_path'], str(new_job_path))
        self.assertEqual(json.loads((new_job_path/'gpu-command.json').read_bytes())['command'][1], str(new_job_path))
        self.assertEqual(migration.migrate_service_history(self.current_test_root, 'kimodo', apply_history_move=True)['state'], 'already-moved')

    def test_running_and_linked_jobs_are_preserved(self):
        for current_test_state in ('running', 'queued', 'completed'):
            (self.current_job_path/'status.json').write_text(json.dumps(dict(status=current_test_state)))
            if current_test_state == 'completed':
                (self.current_job_path/'link').symlink_to(self.current_index_path)
            with self.assertRaises(ValueError):
                migration.migrate_service_history(self.current_test_root, 'kimodo', apply_history_move=True)
            self.assertTrue(self.current_index_path.exists())

    def test_failed_verification_restores_original_records(self):
        original_inventory_function = migration.inventory_history_files
        original_record_bytes = self.current_index_path.read_bytes()

        def interrupt_second_inventory(*current_inventory_args, **current_inventory_options):
            if not current_inventory_options:
                raise OSError('검증 중단')
            return original_inventory_function(*current_inventory_args, **current_inventory_options)

        with patch.object(migration, 'inventory_history_files', interrupt_second_inventory), self.assertRaises(OSError):
            migration.migrate_service_history(self.current_test_root, 'kimodo', apply_history_move=True)
        self.assertEqual(self.current_index_path.read_bytes(), original_record_bytes)
        self.assertTrue((self.current_job_path/'request.json').exists())

    def test_archived_diagnostics_are_excluded_only_for_the_original_service(self):
        for service, name in [('qwen-image-layered', 'sample.png'), ('wan22-fun-control', 'diagnostic-run')]:
            with self.subTest(service=service):
                root = self.current_test_root / '.tmp/test' / service
                root.mkdir()
                diagnostic = root / name
                diagnostic.touch()
                self.assertEqual(migration.collect_history_entries(self.current_test_root, service), {})
                self.assertTrue(diagnostic.exists())
                self.assertFalse(migration.is_archived_diagnostic('kimodo', diagnostic))
