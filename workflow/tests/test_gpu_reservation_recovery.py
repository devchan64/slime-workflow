import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.common import gpu_job_queue as queue


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.record = dict(service='qwen-image-layered', pid=os.getpid(), pid_start_token='1',
                           worker_pgid=12345, worker_start_token='9876',
                           boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                           pid_namespace=os.readlink('/proc/self/ns/pid'))

    def test_reused_executor_and_missing_group(self):
        with patch.object(queue.os, 'killpg', side_effect=ProcessLookupError) as probe:
            reason = queue.reservation_release_reason(self.record)
            probe.assert_called_once_with(12345, 0)
        self.assertEqual(reason, 'executor-and-group-gone')
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'active'/'ticket.json'
            path.parent.mkdir()
            path.write_text(json.dumps(self.record))
            queue.archive_gpu_reservation(path, reason)
            self.assertFalse(path.exists())
            saved, = (Path(root)/'recovered').glob('*-executor-and-group-gone-ticket.json')
            self.assertEqual(json.loads(saved.read_text()), self.record)

    def test_live_executor(self):
        self.record['pid_start_token'] = Path('/proc/self/stat').read_text().rpartition(') ')[2].split()[19]
        with patch.object(queue.os, 'killpg') as probe:
            self.assertIsNone(queue.reservation_release_reason(self.record))
            probe.assert_not_called()

    def test_surviving_group_and_access_error_block(self):
        for result in (None, PermissionError()):
            with patch.object(queue.os, 'killpg', side_effect=result) as probe:
                with self.assertRaises((ValueError, PermissionError)):
                    queue.reservation_release_reason(self.record)
                probe.assert_called_once_with(12345, 0)

    def test_unknown_identity_and_protected_cleanup_block(self):
        for values in (dict(pid_namespace='pid:[1]'), dict(boot_id='invalid'), dict(cleanup_unverified=True),
                       dict(worker_start_token=None), dict(worker_pgid=0), dict(pid_namespace=None)):
            with patch.object(queue.os, 'killpg') as probe, self.assertRaises(ValueError):
                queue.reservation_release_reason({**self.record, **values})
            probe.assert_not_called()

    def test_reboot(self):
        self.record['boot_id'] = 'de6787d2-8117-4021-b8c9-01f3ddc61c57'
        self.assertEqual(queue.reservation_release_reason(self.record), 'previous-boot')

    def test_public_id(self):
        job = '2026-12-14_13-31-19-3458dfa2'
        self.assertEqual(queue.public_reservation_job_id(job), job)
        self.assertIsNone(queue.public_reservation_job_id('/private/' + job))
