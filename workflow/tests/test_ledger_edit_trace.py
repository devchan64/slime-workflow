"""임시 원장에서 편집 도중 재시작과 파일 시각 역전을 재현한다."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TRACE_EDIT_SCRIPT = Path(__file__).resolve().parents[2] / 'skills/shared/slime-ledger-edit/scripts/trace_edit.py'


class LedgerEditTraceTests(unittest.TestCase):
    def test_revision_and_hash_survive_restart(self):
        with tempfile.TemporaryDirectory() as temporary_repository:
            repository_root_path = Path(temporary_repository)
            def run_git_command(*arguments):
                subprocess.run(['git', *arguments], cwd=repository_root_path, check=True)

            run_git_command('init', '-q')
            (repository_root_path / '.gitignore').write_text('.local/\n')
            ledger_file_path = repository_root_path / 'ledger/sample.yaml'
            ledger_file_path.parent.mkdir()
            ledger_file_path.write_text('data: initial\n')
            run_git_command('add', '.gitignore', 'ledger')
            run_git_command('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'initial')
            def record_test_observation(phase, *arguments):
                return subprocess.run([sys.executable, str(TRACE_EDIT_SCRIPT), 'asset', phase,
                                       str(ledger_file_path), 'actor.example', *arguments],
                                      cwd=repository_root_path, capture_output=True, text=True)

            initial_trace_result = record_test_observation('before', '--revision', '7',
                                                           '--db-updated-at', '2026-12-22T09:00:00+09:00')
            self.assertEqual(initial_trace_result.returncode, 0, initial_trace_result.stderr)
            history_file_path = Path(initial_trace_result.stdout.strip())
            initial_log_bytes = history_file_path.read_bytes()
            ledger_file_path.write_text('data: changed\n')
            os.utime(ledger_file_path, (1, 1))
            record_test_observation('restart', '--work-id', history_file_path.stem,
                                    '--revision', '8', '--server-start', 'second').check_returncode()
            self.assertTrue(history_file_path.read_bytes().startswith(initial_log_bytes))
            before, after = map(json.loads, history_file_path.read_text().splitlines())
            self.assertEqual(before['db_updated_at'], '2026-12-22T00:00:00+00:00')
            self.assertEqual((before['revision'], after['revision']), ('7', '8'))
            self.assertLess(after['modified_ns'], before['modified_ns'])
            self.assertNotEqual(before['sha256'], after['sha256'])
            self.assertEqual(before['work_id'], after['work_id'])
            self.assertIsNone(after['db_updated_at'])
            self.assertNotIn('data: changed', history_file_path.read_text())
            self.assertNotEqual(record_test_observation('verified').returncode, 0)
            self.assertEqual(ledger_file_path.read_text(), 'data: changed\n')
