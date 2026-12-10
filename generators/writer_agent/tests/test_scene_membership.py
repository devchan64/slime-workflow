"""실제 집필 형식의 임시 자료로 소속 이동·동시 편집과 복구를 검증한다."""
from multiprocessing import get_context
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest
from unittest.mock import patch

from generators.writer_agent.agent import apply_reviewed_proposal
from generators.writer_agent.documents import read_yaml_document, write_atomic_bytes
from generators.writer_agent.jobs import resolve_job_directory
from generators.writer_agent.story_edit import propose_story_membership_edit
from generators.writer_agent.story_consistency import inspect_scene_membership_consistency
from generators.writer_agent.story_ontology import STORY_REGISTER_PATH, read_story_scene_evidence


class StoryMembershipIntegration(unittest.TestCase):
    def test_recover_membership_and_reject_obsolete_proposal(self):
        source_design_root = Path(__file__).resolve().parents[4] / 'slime-server-private/docs/design'
        if not (source_design_root / STORY_REGISTER_PATH).exists():
            self.skipTest('본편 등록부가 포함된 작업공간에서 실행하세요.')
        with TemporaryDirectory() as temporary_directory:
            temporary_workspace_root = Path(temporary_directory)
            design_document_root = temporary_workspace_root / 'docs'
            story_relative_root = Path(STORY_REGISTER_PATH).parent
            shutil.copytree(source_design_root / story_relative_root, design_document_root / story_relative_root)
            writer_state_root = temporary_workspace_root / 'state'
            writer_state_root.mkdir()
            workspace_config_values = dict(document_root=str(design_document_root), state_root=str(writer_state_root),
                                           write_roots=['world'], excluded_roots=[], protected_paths=[], catalog_path=None)
            original_scene_record = read_story_scene_evidence(design_document_root, {'scene_id':'MS-SC0004'})
            membership_edit_request = {key:original_scene_record[key] for key in ('scene_id','revision','source_hash')}
            membership_edit_request['event_id'] = 'MS-EV002'
            membership_job_receipt = propose_story_membership_edit(workspace_config_values, membership_edit_request)
            proposal_job_root = resolve_job_directory(workspace_config_values, membership_job_receipt['id'])
            membership_proposal_record = read_yaml_document(proposal_job_root / 'proposal.yaml')

            def interrupt_membership_apply():
                def write_and_interrupt(current_target_path, source_document_bytes):
                    write_atomic_bytes(current_target_path, source_document_bytes)
                    if current_target_path.name == 'classification-index.md':
                        os._exit(73)
                with patch('generators.writer_agent.agent.write_atomic_bytes', side_effect=write_and_interrupt):
                    apply_reviewed_proposal(workspace_config_values, proposal_job_root, membership_proposal_record)

            interrupted_worker_process = get_context('fork').Process(target=interrupt_membership_apply)
            interrupted_worker_process.start()
            interrupted_worker_process.join(60)
            self.assertEqual(interrupted_worker_process.exitcode, 73)
            apply_result_record = apply_reviewed_proposal(workspace_config_values, proposal_job_root, membership_proposal_record)
            self.assertEqual(len(apply_result_record['paths']), 5)
            self.assertEqual(inspect_scene_membership_consistency(design_document_root)['issues'], [])
            moved_scene_record = read_story_scene_evidence(design_document_root, {'scene_id':'MS-SC0004'})
            self.assertEqual(moved_scene_record['event'], 'MS-EV002')
            self.assertEqual(moved_scene_record['text'], original_scene_record['text'])
            with self.assertRaisesRegex(ValueError, '판본'):
                propose_story_membership_edit(workspace_config_values, membership_edit_request)
