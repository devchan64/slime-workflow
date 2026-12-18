"""임시 Git 저장소에서 사본 정리와 원본·기록 보호를 검증한다."""
import fcntl
import json
import os
from pathlib import Path
import tempfile
import unittest

from scripts.cleanup_hermes_workspaces import cleanup_hermes_workspaces
from scripts.hermes_workspace_archive import restore_workspace_copy, workspace_archive_root
from workflow.domains.hermes_agent.direct_workspace import prepare_direct_workspace, collect_direct_diff
from workflow.domains.hermes_agent.workspace_snapshot import copy_snapshot_source_files, run_snapshot_git_command


class HermesWorkspaceCleanupTests(unittest.TestCase):
    def setUp(self):
        temporary_workspace_root = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_workspace_root.cleanup)
        self.workflow_repository_root = Path(temporary_workspace_root.name).resolve()
        self.current_job_path = self.workflow_repository_root/'.tmp/test/hermes-agent/jobs/2026-01-01_00-00-00-abcdef01'
        self.current_workspace_path = self.current_job_path/'workspace'
        self.current_job_path.mkdir(parents=True)
        (self.current_job_path.parent/'.service.lock').touch()
        (self.current_job_path/'execution.lock').touch()
        (self.current_job_path/'resume.lock').touch()
        (self.current_job_path/'request.json').write_text('{}')
        (self.current_job_path/'status.json').write_text(json.dumps(
            dict(status='completed', exit_code=0, completed_at='2026-01-02T00:00:00+09:00')))
        self.current_source_path = self.workflow_repository_root/'source'
        self.current_source_path.write_text('before')
        (self.workflow_repository_root/'.gitignore').write_text('.tmp/\nignored\n')
        for current_git_args in (['init', '-q'], ['config', 'user.name', 'Test'], ['config', 'user.email', 'test@localhost'],
                                 ['add', '.'], ['commit', '-qm', 'initial']):
            run_snapshot_git_command(self.workflow_repository_root, current_git_args)

    def save_workspace_result(self, current_baseline_record, current_diff_bytes=b''):
        (self.current_job_path/'baseline.json').write_text(json.dumps(current_baseline_record))
        (self.current_job_path/'change.diff').write_bytes(current_diff_bytes)
        (self.current_job_path/'result.json').write_text(json.dumps(dict(
            baseline=current_baseline_record, diff_bytes=len(current_diff_bytes), agent_exit_code=0,
            verification={'status':'not_requested'}, partial=False)))

    def create_isolated_snapshot(self):
        self.save_workspace_result(copy_snapshot_source_files(self.workflow_repository_root, self.current_workspace_path))

    def test_only_workspace_removed_after_seven_days(self):
        self.create_isolated_snapshot()
        current_record_names = set(self.current_job_path.iterdir()) - {self.current_workspace_path}
        self.assertEqual(cleanup_hermes_workspaces(self.workflow_repository_root), [self.current_workspace_path])
        self.assertTrue(self.current_workspace_path.is_dir())
        self.assertEqual(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True), [self.current_workspace_path])
        self.assertEqual(set(self.current_job_path.iterdir()), current_record_names)
        self.assertEqual(self.current_source_path.read_text(), 'before')
        self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))

    def test_keep_uncommitted_direct_edits_until_committed(self):
        current_baseline_record, current_source_repositories = prepare_direct_workspace(
            self.workflow_repository_root, self.current_workspace_path, False)
        self.current_source_path.write_text('after')
        current_diff_bytes = collect_direct_diff(self.workflow_repository_root, self.current_workspace_path,
                                                 current_baseline_record['baseline_commit'], current_source_repositories)
        self.save_workspace_result(current_baseline_record, current_diff_bytes)
        self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
        run_snapshot_git_command(self.workflow_repository_root, ['commit', '-qam', 'apply'])
        self.assertEqual(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True), [self.current_workspace_path])
        self.assertEqual(self.current_source_path.read_text(), 'after')
        self.assertEqual((self.current_job_path/'change.diff').read_bytes(), current_diff_bytes)

    def test_keep_locked_pending_or_modified_workspaces(self):
        self.create_isolated_snapshot()
        with (self.current_job_path/'execution.lock').open() as current_execution_lock:
            fcntl.flock(current_execution_lock, fcntl.LOCK_EX)
            self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
        for current_marker_path in (self.current_job_path/'.keep', self.current_job_path/'resume.request',
                                    self.current_workspace_path/'ignored', self.current_workspace_path/'new'):
            current_marker_path.touch()
            self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
            current_marker_path.unlink()
        (self.current_workspace_path/'link').symlink_to(self.current_source_path)
        self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
        self.assertTrue(self.current_source_path.exists())

    def test_legacy_completion_requires_old_status_and_result(self):
        self.create_isolated_snapshot()
        current_status_path = self.current_job_path/'status.json'
        current_status_path.write_text('{"status":"completed","exit_code":0}')
        os.utime(current_status_path, (1, 1))
        self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
        os.utime(self.current_job_path/'result.json', (1, 1))
        self.assertEqual(cleanup_hermes_workspaces(self.workflow_repository_root), [self.current_workspace_path])

    def test_pending_queue_and_proposal_references_are_retained(self):
        self.create_isolated_snapshot()
        current_queue_path = self.workflow_repository_root/'.tmp/gpu-queue/active'
        current_queue_path.mkdir(parents=True)
        current_queue_ticket = current_queue_path/'ticket.json'
        current_queue_ticket.write_text(json.dumps({'path':str(self.current_job_path)}))
        self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
        current_queue_ticket.unlink()
        (self.current_job_path/'hermes-events.jsonl').write_text('{"text":"HERMES_IMAGE_PROPOSAL"}')
        self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
        self.assertTrue(self.current_workspace_path.exists())

    def test_preserve_unique_baseline_and_recent_completion(self):
        self.current_source_path.write_text('uncommitted')
        self.create_isolated_snapshot()
        self.current_source_path.write_text('before')
        previous_status_bytes = (self.current_job_path/'status.json').read_bytes()
        (self.current_job_path/'status.json').write_text('{"status":"completed","exit_code":0,"completed_at":"2099-01-01T00:00:00Z"}')
        self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
        self.assertEqual((self.current_workspace_path/'source').read_text(), 'uncommitted')

        (self.current_job_path/'status.json').write_bytes(previous_status_bytes)
        self.assertEqual(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True), [self.current_workspace_path])
        current_restore_path = self.workflow_repository_root/'recovered'
        restore_workspace_copy(self.workflow_repository_root, self.current_job_path.name, current_restore_path)
        self.assertEqual((current_restore_path/'source').read_text(), 'uncommitted')
        self.assertEqual(run_snapshot_git_command(current_restore_path, ['status', '--porcelain']), b'')
        with self.assertRaises(FileExistsError):
            restore_workspace_copy(self.workflow_repository_root, self.current_job_path.name, current_restore_path)
        with self.assertRaises(ValueError):
            restore_workspace_copy(self.workflow_repository_root, '../invalid', self.workflow_repository_root/'unsafe')

    def test_archive_corruption_keeps_original_and_rejects_restore(self):
        import hashlib
        self.create_isolated_snapshot()
        current_file_digest = hashlib.sha256(b'before').hexdigest()
        current_object_path = workspace_archive_root(self.workflow_repository_root)/'objects'/current_file_digest[:2]/current_file_digest
        current_object_path.parent.mkdir(parents=True)
        current_object_path.write_bytes(b'corrupt')
        self.assertFalse(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True))
        self.assertEqual((self.current_workspace_path/'source').read_text(), 'before')

    def test_two_jobs_share_content_but_restore_independently(self):
        import hashlib
        import shutil
        self.create_isolated_snapshot()
        second_job_path = self.current_job_path.with_name('2026-01-01_00-00-01-abcdef02')
        shutil.copytree(self.current_job_path, second_job_path)
        run_snapshot_git_command(second_job_path/'workspace', ['update-index', '--refresh'])
        selected_job_names = {self.current_job_path.name}
        self.assertEqual(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True,
                                                   selected_job_names=selected_job_names), [self.current_workspace_path])
        self.assertTrue((second_job_path/'workspace').is_dir())
        self.assertEqual(cleanup_hermes_workspaces(self.workflow_repository_root, apply_cleanup=True),
                         [second_job_path/'workspace'])
        current_archive_root = workspace_archive_root(self.workflow_repository_root)
        current_file_digest = hashlib.sha256(b'before').hexdigest()
        self.assertEqual(len(list((current_archive_root/'objects').glob('*/'+current_file_digest))), 1)
        self.assertEqual(len(list((current_archive_root/'jobs').glob('*.json.zlib'))), 2)
        self.current_source_path.unlink()
        for current_job_path in (self.current_job_path, second_job_path):
            restored_workspace_path = self.workflow_repository_root/current_job_path.name
            restore_workspace_copy(self.workflow_repository_root, current_job_path.name, restored_workspace_path)
            self.assertEqual((restored_workspace_path/'source').read_text(), 'before')
