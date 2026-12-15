import unittest
from unittest.mock import patch
from workflow.domains.hermes_agent.management_observer import read_hermes_queue_snapshot
from workflow.domains.hermes_agent.priority_observer import preview_hermes_queue_priority


class QwenPrioritySnapshotTests(unittest.TestCase):
    def test_verified_owner_survives_snapshot_and_preview(self):
        job='2026-12-15_16-38-57-2fb06dc3'
        item={'id':job,'service':'qwen-image-layered','source_service':'qwen-image-layered','executor_identity':'verified','ticket_revision':'a'*64}
        with patch('workflow.common.gpu_job_queue.list_waiting_gpu_jobs',return_value={'jobs':[item]}):
            queue=read_hermes_queue_snapshot()
        self.assertEqual(queue['jobs'][0]['source_service'],'qwen-image-layered')
        with patch('workflow.domains.hermes_agent.management_observer.read_hermes_management_snapshot',return_value={'queue':queue}):
            result=preview_hermes_queue_priority('qwen-image-layered',job)
        self.assertEqual((result['queue_position'],result['ticket_revision']),(1,'a'*64))

    def test_mismatched_or_missing_owner_is_not_accepted(self):
        job='2026-12-15_16-38-57-2fb06dc3'
        for owner in ('other',None):
            item={'id':job,'service':'qwen-image-layered','source_service':owner,'ticket_revision':'a'*64}
            with self.subTest(owner=owner),patch('workflow.common.gpu_job_queue.list_waiting_gpu_jobs',return_value={'jobs':[item]}):
                queue=read_hermes_queue_snapshot()
                with patch('workflow.domains.hermes_agent.management_observer.read_hermes_management_snapshot',return_value={'queue':queue}):
                    with self.assertRaises(ValueError):preview_hermes_queue_priority('qwen-image-layered',job)

if __name__=='__main__':unittest.main()
