"""GPU 대기열의 작업 출처 검증과 경로 보호를 검사한다."""
import unittest
from unittest.mock import patch


class GpuQueueSourceIdentityTests(unittest.TestCase):
    def test_gpu_source_identity_checks_storage_and_symlinks(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from workflow.common.gpu_job_queue import identify_gpu_queue_source
        with TemporaryDirectory() as current_temp:
            current_root=Path(current_temp)
            current_job=current_root/'.tmp/test/kimodo/job-1'
            current_job.mkdir(parents=True)
            self.assertEqual(identify_gpu_queue_source(current_job,'image',current_root),'kimodo')
            self.assertIsNone(identify_gpu_queue_source(current_job,'flux-image',current_root))
            current_other=current_root/'.tmp/test/flux-image-generator/job-1'
            current_other.mkdir(parents=True)
            self.assertEqual(identify_gpu_queue_source(current_other,'flux-image',current_root),'flux-image')
            current_link=current_root/'.tmp/test/dwpose'
            current_link.symlink_to(current_job.parent,target_is_directory=True)
            self.assertIsNone(identify_gpu_queue_source(current_link/'job-1','image',current_root))
            self.assertIsNone(identify_gpu_queue_source(current_root/'.tmp/test/kimodo/../kimodo/job-1','image',current_root))
            for current_service_name,current_directory_name in (('qwen-21','qwen-image-21'),('qwen-21-circular','qwen-image-21-circular'),('mannequin-generator','mannequin-generator'),('prop-generator','prop-generator'),('vegetation-generator','vegetation-generator'),('expression','expression-generator'),('seamless-tile','seamless-tile-generator'),('floor-tile','qwen-image-2512/floor-tile'),('billboard-generator','billboard-generator'),('building-generator','building-generator')):
                current_qwen_job=current_root/'.tmp/test'/current_directory_name/'job-2'
                current_qwen_job.mkdir(parents=True)
                self.assertEqual(identify_gpu_queue_source(current_qwen_job,'image',current_root),current_service_name)
                self.assertIsNone(identify_gpu_queue_source(current_qwen_job,'flux-image',current_root))
                from workflow.common.operations_history import read_operations_verified_source
                self.assertEqual(read_operations_verified_source('image',current_service_name),current_service_name)
            current_nested_root=current_root/'.tmp/test/qwen-image-2512'
            current_nested_root.rename(current_root/'.tmp/test/actual-nested')
            current_nested_root.symlink_to(current_root/'.tmp/test/actual-nested',target_is_directory=True)
            self.assertIsNone(identify_gpu_queue_source(current_nested_root/'floor-tile/job-2','image',current_root))

    def test_gpu_ticket_source_is_optional_and_does_not_expose_paths(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from workflow.common import gpu_job_queue
        with TemporaryDirectory() as current_temp:
            current_root=Path(current_temp)
            current_job=current_root/'.tmp/test/kimodo/job-1'
            current_job.mkdir(parents=True)
            (current_job/'status.json').write_text('{"status":"queued"}')
            (current_job/'gpu-command.json').write_text('{"service":"image"}')
            current_ticket=current_root/'ticket.json'
            current_ticket.write_text(json.dumps({'pid':123,'path':str(current_job)}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'read_priority_tickets',return_value=[current_ticket]),patch.object(gpu_job_queue.os,'kill'):
                current_legacy=gpu_job_queue.list_waiting_gpu_jobs()
                current_extended=gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
            self.assertEqual(current_legacy,{'jobs':[{'id':'job-1','service':'image'}]})
            self.assertEqual(current_extended['jobs'][0]['source_service'],'kimodo')
            self.assertEqual(len(current_extended['jobs'][0]['ticket_revision']),64)
            self.assertNotIn(str(current_root),str(current_extended))

