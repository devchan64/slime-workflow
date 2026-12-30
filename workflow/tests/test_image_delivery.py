import io
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from workflow.common.management_gateway import execute_gateway_arguments
from workflow.domains.agent_hub import image_delivery as notices

THREAD = '12345678-1234-1234-1234-123456789012'
JOBS = ['2026-12-30_01-02-03-aaaaaaaa', '2026-12-30_01-02-03-bbbbbbbb']


class ImageDeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runner = Mock(return_value=subprocess.CompletedProcess([], 0, stderr=''))
        for job in JOBS:
            self.write(job, 'queued')

    def write(self, job, state):
        folder = self.root / '.local/generation-history/minimax-h3-image/jobs' / job
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'status.json').write_text(json.dumps({'status':state, 'message':'INJECTED'}))

    def test_batch_once_after_all_terminal(self):
        notices.register(self.root, THREAD, JOBS)
        self.write(JOBS[0], 'completed')
        notices.deliver_images(self.root, self.runner)
        self.runner.assert_not_called()
        self.write(JOBS[1], 'failed')
        notices.deliver_images(self.root, self.runner)
        self.assertEqual(notices.register(self.root, THREAD, JOBS[::-1]), 'queued')
        notices.deliver_images(self.root, self.runner)
        self.runner.assert_called_once()
        args = self.runner.call_args.args[0]
        self.assertEqual(args[1:5], ['queue','--thread',THREAD,'--message'])
        self.assertEqual(args[-1], '--resume')
        self.assertNotIn('INJECTED',args[5])
        self.assertIn(JOBS[0]+' 완료',args[5])
        self.assertIn(JOBS[1]+' 실패',args[5])

    def test_timeout_no_retry(self):
        notices.register(self.root, THREAD, JOBS[:1])
        self.write(JOBS[0], 'cancelled')
        self.runner.side_effect = subprocess.TimeoutExpired([],30)
        notices.deliver_images(self.root, self.runner)
        notices.deliver_images(self.root, self.runner)
        self.runner.assert_called_once()
        self.assertIn('취소',self.runner.call_args.args[0][5])
        self.assertEqual(notices.register(self.root, THREAD, JOBS[:1]), 'unknown')

    def test_reject_invalid_id_and_rebinding(self):
        with self.assertRaises(ValueError):
            notices.register(self.root, THREAD, ['../x'])
        notices.register(self.root, THREAD, JOBS)
        with self.assertRaises(ValueError):
            notices.register(self.root, THREAD.replace('1','2'), JOBS)

    def test_cli_detach_preserves_receipt(self):
        receipt = {'id':JOBS[0],'status':'queued'}
        with patch.dict(os.environ, CODEX_THREAD_ID=THREAD), patch.object(notices,'ROOT',self.root), \
                patch('workflow.common.management_gateway.execute_management_command',return_value=receipt), \
                patch('sys.stdout',new=io.StringIO()) as output:
            execute_gateway_arguments('minimax-h3-image',['generate','--prompt','test','--detach'])
            self.assertEqual(json.loads(output.getvalue()),receipt)
        self.write(JOBS[0],'completed')
        notices.deliver_images(self.root,self.runner)
        self.runner.assert_called_once()
