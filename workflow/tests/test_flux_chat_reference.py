import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent import flux_chat_submission as chat


class ChatReferenceTests(unittest.TestCase):
    def test_previous_user_path_must_match_proposal_and_supports_host_path(self):
        path='baseline/player/default/480p/default-body-front-right-480p-v1.png'
        detail={'request':{'context':{'messages':[{'role':'user','content':f'{chat.WORKFLOW_ROOT}/{path}를 참조해줘'}]}}}
        self.assertEqual(chat.proposal_reference_paths({'text':'프롬프트는 한글로 작성한다'},detail,f'참조: /workspace/{path}'),[path])
        with self.assertRaisesRegex(ValueError,'일치하지 않습니다'):
            chat.proposal_reference_paths({'text':'프롬프트 수정'},detail,'참조: /workspace/baseline/other.png')
        self.assertEqual(chat.proposal_reference_paths({'text':'/workspace/baseline/a.png'},detail,''),['baseline/a.png'])
        self.assertEqual(chat._reference_paths('/workspace/slime-workflow/baseline/a.png'), ['baseline/a.png'])
        self.assertEqual(chat.proposal_reference_paths({'text':'참조 baseline/mannequin/male.png'},detail,''),['baseline/mannequin/male.png'])
        self.assertEqual(chat._reference_paths('/outside/baseline/a.png'),[])
        with self.assertRaises(ValueError): chat._reference_paths('/workspace/baseline/../secret.png')

    def test_multi_workspace_reference_reads_workflow_snapshot(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(chat.subprocess, 'check_output', return_value=b'\x89PNG\r\n\x1a\nimage') as read:
            root = Path(directory)
            (root / 'workspace').mkdir()
            (root / 'baseline.json').write_text(json.dumps({'baseline_commit': 'a' * 40, 'workspace_mode': 'multi-repository'}))
            chat.snapshot_reference_images(root, ['baseline/example.png'])
            self.assertEqual(read.call_args.args[0][-1], 'a' * 40 + ':slime-workflow/baseline/example.png')
