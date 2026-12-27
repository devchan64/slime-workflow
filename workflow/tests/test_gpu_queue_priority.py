"""실제 작업을 건드리지 않는 공용 대기열 우선 실행 검사."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from generators.music.service_constants import SOUND_EFFECT_SERVICE
from workflow.common import gpu_job_queue
from workflow.common.management_gateway import resolve_management_command


class QueuePriorityContractTests(unittest.TestCase):
    def test_video_priority_requires_matching_verified_job_root(self):
        from workflow.domains.hermes_agent.priority_observer import preview_hermes_queue_priority
        job_id='2026-12-15_07-10-03-793aabb7'
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            valid=root/'.local/generation-history/minimax-h3-i2v/jobs'/job_id
            valid.mkdir(parents=True)
            other=root/'.tmp/test/other'/job_id
            other.mkdir(parents=True)
            service='minimax-h3-i2v'
            self.assertTrue(gpu_job_queue.is_dedicated_gpu_source_verifiable(service))
            self.assertEqual(gpu_job_queue.identify_dedicated_gpu_reservation_source(str(valid),service,root),service)
            self.assertIsNone(gpu_job_queue.identify_dedicated_gpu_reservation_source(str(other),service,root))
            ticket={'id':job_id,'service':service,'source_service':service,'ticket_revision':'a'*64}
            snapshot={'queue':{'status':'available','jobs':[ticket]}}
            with patch('workflow.domains.hermes_agent.management_observer.read_hermes_management_snapshot',return_value=snapshot):
                result=preview_hermes_queue_priority(service,job_id)
                self.assertEqual(result['queue_position'],1)
                ticket['source_service']=None
                with self.assertRaises(ValueError):preview_hermes_queue_priority(service,job_id)


    def test_bounded_observation_matches_queue_and_fails_closed(self):
        with tempfile.TemporaryDirectory() as current_temp_name:
            current_root_path=Path(current_temp_name)
            current_queue_path=current_root_path/'.tmp'/'gpu-queue'
            current_queue_path.mkdir(parents=True)
            current_job_path=current_root_path/'.tmp'/'test'/'kimodo'/'2026-11-20_00-00-00-12345678'
            current_job_path.mkdir(parents=True)
            current_status_path=current_job_path/'status.json'
            current_command_path=current_job_path/'gpu-command.json'
            current_status_path.write_text(json.dumps({'status':'queued'}))
            current_command_path.write_text(json.dumps({'service':'kimodo'}))
            (current_queue_path/'ticket.json').write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root_path),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path):
                current_unlimited_result=gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True),current_unlimited_result)
                with patch.object(gpu_job_queue,'GPU_OBSERVATION_MAXIMUM_BYTES',32):
                    current_status_path.write_text(json.dumps({'status':'queued','padding':'x'*64}))
                    with self.assertRaises(ValueError):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                    self.assertEqual(len(gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)['jobs']),1)
                    current_status_path.write_text(json.dumps({'status':'queued'}))
                    current_command_path.write_text(json.dumps({'service':'kimodo','padding':'x'*64}))
                    with self.assertRaises(ValueError):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                with patch.object(gpu_job_queue,'GPU_OBSERVATION_MAXIMUM_FILES',1):
                    (current_queue_path/'other.json').write_text('{}')
                    with self.assertRaises(ValueError):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)

    def test_bounded_queue_observation_rejects_missing_live_job_metadata(self):
        with tempfile.TemporaryDirectory() as current_root_name:
            current_root_path=Path(current_root_name)
            current_queue_path=current_root_path/'queue'
            current_queue_path.mkdir()
            current_job_path=current_root_path/'job'
            current_job_path.mkdir()
            (current_queue_path/'ticket.json').write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            with patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path):
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(),{'jobs':[]})
                with self.assertRaises(ValueError):gpu_job_queue.list_waiting_gpu_jobs(observation_limits=True)

    def test_bounded_queue_rejects_malformed_command_without_hiding_queue(self):
        from workflow.domains.hermes_agent.management_observer import read_hermes_management_snapshot
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_root_path=Path(current_temporary_directory)
            current_queue_path=current_root_path/'.tmp'/'gpu-queue'
            current_job_path=current_root_path/'.tmp'/'test'/'kimodo'/'2026-11-20_00-00-00-12345678'
            current_queue_path.mkdir(parents=True)
            current_job_path.mkdir(parents=True)
            (current_job_path/'status.json').write_text(json.dumps({'status':'queued'}))
            current_ticket_path=current_queue_path/'ticket.json'
            current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root_path),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path),patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}):
                for current_command_value in ([],{}, {'service':[]}, {'service':''}, {'service':'   '}):
                    with self.subTest(command=current_command_value):
                        (current_job_path/'gpu-command.json').write_text(json.dumps(current_command_value))
                        with self.assertRaisesRegex(ValueError,'서비스 형식'):
                            gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                        self.assertEqual(read_hermes_management_snapshot()['queue']['status'],'unavailable')
                        self.assertTrue(current_ticket_path.is_file())

    def test_bounded_observation_does_not_hide_outside_queue_ticket(self):
        from workflow.domains.hermes_agent.management_observer import read_hermes_management_snapshot
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_root_path=Path(current_temporary_directory)
            current_workflow_root=current_root_path/'workflow'
            current_queue_path=current_workflow_root/'.tmp'/'gpu-queue'
            current_queue_path.mkdir(parents=True)
            current_job_path=current_root_path/'external'/'job'
            current_job_path.mkdir(parents=True)
            (current_job_path/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_path/'gpu-command.json').write_text(json.dumps({'service':'kimodo'}))
            (current_queue_path/'ticket.json').write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_workflow_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path):
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(),{'jobs':[]})
                current_read_function=gpu_job_queue.read_bounded_gpu_observation_bytes
                with patch.object(gpu_job_queue,'read_bounded_gpu_observation_bytes',wraps=current_read_function) as current_read_mock:
                    with self.assertRaisesRegex(ValueError,'경로와 서비스'):
                        gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                self.assertFalse(any(current_call.args[0] in (current_job_path/'status.json',current_job_path/'gpu-command.json') for current_call in current_read_mock.call_args_list))
                with patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}):
                    self.assertEqual(read_hermes_management_snapshot()['queue']['status'],'unavailable')
                self.assertTrue((current_queue_path/'ticket.json').exists())

    def test_bounded_writer_observation_verifies_configured_job_root(self):
        import yaml
        from generators.writer_agent import documents
        from workflow.domains.hermes_agent.management_observer import read_hermes_management_snapshot
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_root_path=Path(current_temporary_directory)
            current_workflow_root=current_root_path/'workflow'
            current_queue_path=current_workflow_root/'.tmp'/'gpu-queue'
            current_queue_path.mkdir(parents=True)
            current_state_root=current_root_path/'writer-state'
            current_job_path=current_state_root/'jobs'/'20261121-120000-12345678'
            current_job_path.mkdir(parents=True)
            (current_job_path/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_path/'gpu-command.json').write_text(json.dumps({'service':'writer-agent'}))
            current_ticket_path=current_queue_path/'ticket.json'
            current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            current_config_path=current_root_path/'workspace.yaml'
            current_config_path.write_text(yaml.safe_dump({'schema_version':1,'document_root':str(current_root_path/'docs'),'state_root':str(current_state_root),'write_roots':['ideas'],'excluded_roots':[],'protected_paths':[],'catalog_path':None}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_workflow_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path),patch.object(documents,'DEFAULT_WORKSPACE_CONFIG',current_config_path):
                current_result_value=gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                self.assertEqual(current_result_value['jobs'][0]['id'],current_job_path.name)
                with patch.dict(os.environ,{'SLIME_WRITER_WORKSPACE_CONFIG':str(current_config_path)}),patch.object(documents,'DEFAULT_WORKSPACE_CONFIG',current_root_path/'missing.yaml'):
                    current_custom_result=gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                    self.assertEqual(current_custom_result['jobs'][0]['id'],current_job_path.name)
                current_config_link=current_root_path/'workspace-link.yaml'
                current_config_link.symlink_to(current_config_path)
                with patch.dict(os.environ,{'SLIME_WRITER_WORKSPACE_CONFIG':str(current_config_link)}):
                    self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(observation_limits=True)['jobs'][0]['id'],current_job_path.name)
                    current_replacement_path=current_root_path/'replacement.yaml'
                    current_replacement_path.write_bytes(current_config_path.read_bytes())
                    current_original_read=gpu_job_queue.read_bounded_gpu_observation_bytes
                    def replace_writer_config_link(current_file_path,current_maximum_bytes):
                        current_read_result=current_original_read(current_file_path,current_maximum_bytes)
                        if current_file_path==current_config_path:
                            current_config_link.unlink()
                            current_config_link.symlink_to(current_replacement_path)
                        return current_read_result
                    with patch.object(gpu_job_queue,'read_bounded_gpu_observation_bytes',side_effect=replace_writer_config_link):
                        with self.assertRaisesRegex(ValueError,'경로가 조회 중 변경'):
                            gpu_job_queue.list_waiting_gpu_jobs(observation_limits=True)
                with patch.dict(os.environ,{'SLIME_WRITER_WORKSPACE_CONFIG':'relative-config.yaml'}):
                    with self.assertRaisesRegex(ValueError,'설정 경로 오류'):
                        gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                current_read_function=gpu_job_queue.read_bounded_gpu_observation_bytes
                current_config_reads=[]
                def change_writer_config_during_read(current_file_path,current_maximum_bytes):
                    current_read_result=current_read_function(current_file_path,current_maximum_bytes)
                    if current_file_path==current_config_path:
                        current_config_reads.append(True)
                        if len(current_config_reads)==1:current_config_path.write_text(current_config_path.read_text()+'\n# 변경\n')
                    return current_read_result
                with patch.object(gpu_job_queue,'read_bounded_gpu_observation_bytes',side_effect=change_writer_config_during_read):
                    with self.assertRaisesRegex(ValueError,'조회 중 변경'):
                        gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                current_other_path=current_root_path/'other'/'jobs'/current_job_path.name
                current_other_path.mkdir(parents=True)
                (current_other_path/'status.json').write_text(json.dumps({'status':'queued'}))
                (current_other_path/'gpu-command.json').write_text(json.dumps({'service':'writer-agent'}))
                current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_other_path)}))
                with self.assertRaisesRegex(ValueError,'경로와 서비스'):
                    gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                with patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}):
                    self.assertEqual(read_hermes_management_snapshot()['queue']['status'],'unavailable')
                self.assertTrue(current_ticket_path.is_file())
                self.assertFalse((current_root_path/'docs').exists())
                current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
                current_config_path.write_text('state_root: [')
                with patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}):
                    self.assertEqual(read_hermes_management_snapshot()['queue']['status'],'unavailable')
                current_loop_path=current_root_path/'writer-loop'
                current_loop_path.symlink_to(current_loop_path)
                current_config_path.write_text(yaml.safe_dump({'schema_version':1,'document_root':str(current_root_path/'docs'),'state_root':str(current_loop_path),'write_roots':['ideas'],'excluded_roots':[],'protected_paths':[],'catalog_path':None}))
                with patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}):
                    self.assertEqual(read_hermes_management_snapshot()['queue']['status'],'unavailable')

    def test_custom_writer_queue_over_gateway_http(self):
        import threading
        import urllib.request
        import yaml
        from http.server import ThreadingHTTPServer
        from workflow.gateway_server import create_gateway_request_handler
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_root_path=Path(current_temporary_directory)
            current_workflow_root=current_root_path/'workflow'
            current_queue_path=current_workflow_root/'.tmp'/'gpu-queue'
            current_queue_path.mkdir(parents=True)
            current_state_path=current_root_path/'writer-state'
            current_job_path=current_state_path/'jobs'/'20261121-120000-12345678'
            current_job_path.mkdir(parents=True)
            (current_job_path/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_path/'gpu-command.json').write_text(json.dumps({'service':'writer-agent'}))
            current_ticket_path=current_queue_path/'ticket.json'
            current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            current_config_path=current_root_path/'custom.yaml'
            current_config_path.write_text(yaml.safe_dump({'schema_version':1,'document_root':str(current_root_path/'docs'),'state_root':str(current_state_path),'write_roots':['ideas'],'excluded_roots':[],'protected_paths':[],'catalog_path':None}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_workflow_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path),patch.dict(os.environ,{'SLIME_WRITER_WORKSPACE_CONFIG':str(current_config_path)}),patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}):
                current_server_value=ThreadingHTTPServer(('127.0.0.1',0),create_gateway_request_handler(lambda current_handler_value:False))
                current_server_value.emit_gateway_trace=lambda *current_log_values:None
                current_server_thread=threading.Thread(target=current_server_value.serve_forever,daemon=True)
                current_server_thread.start()
                try:
                    from urllib.error import HTTPError
                    current_foreign_request=urllib.request.Request('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/hermes-gpu-queue',headers={'Host':'foreign.example'})
                    with patch.object(gpu_job_queue,'list_waiting_gpu_jobs',side_effect=AssertionError('대기열 조회 금지')) as current_queue_mock,patch('workflow.common.gpu_status.read_gpu_status',side_effect=AssertionError('GPU 조회 금지')) as current_gpu_mock:
                        with self.assertRaises(HTTPError) as current_foreign_error:
                            urllib.request.urlopen(current_foreign_request,timeout=5)
                        self.assertEqual(current_foreign_error.exception.code,400)
                        current_foreign_error.exception.close()
                        current_queue_mock.assert_not_called()
                        current_gpu_mock.assert_not_called()
                    with urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/gpu-queue',timeout=5) as current_response_value:
                        current_queue_record=json.load(current_response_value)
                    self.assertEqual(current_queue_record['jobs'],[{'id':current_job_path.name,'service':'writer-agent'}])
                    self.assertEqual(current_queue_record['gpu_status']['status'],'unavailable')
                    with patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable','processes':[]}) as current_gpu_mock:
                        with urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/hermes-gpu-queue',timeout=5) as current_response_value:
                            current_hermes_record=json.load(current_response_value)
                        self.assertEqual(current_hermes_record['jobs'],current_queue_record['jobs'])
                        self.assertNotIn(str(current_job_path),str(current_hermes_record))
                        current_gpu_mock.assert_called_once_with()
                    self.assertTrue(current_ticket_path.is_file())
                    with patch('workflow.common.gpu_status.read_gpu_status',side_effect=RuntimeError('GPU unavailable')):
                        with urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/hermes-gpu-queue',timeout=5) as current_response_value:
                            current_unavailable_record=json.load(current_response_value)
                        self.assertEqual(current_unavailable_record['jobs'],current_queue_record['jobs'])
                        self.assertEqual(current_unavailable_record['gpu_status'],{'status':'unavailable','processes':[]})
                    from urllib.error import HTTPError
                    current_capture_record={'id':'2026-11-20_00-00-00-12345678','service':'review-capture','source_service':'review-capture','executor_identity':'verified'}
                    with patch.object(gpu_job_queue,'list_waiting_gpu_jobs',return_value={'jobs':[current_capture_record]}),patch('workflow.domains.hermes_agent.capture_status.find_verified_capture_request_identity',side_effect=ValueError('접수 손상')) as current_capture_mock,patch('workflow.common.gpu_status.read_gpu_status',side_effect=AssertionError('GPU 조회 금지')) as current_gpu_mock:
                        with self.assertRaises(HTTPError) as current_capture_error:
                            urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/hermes-gpu-queue',timeout=5)
                        self.assertEqual(current_capture_error.exception.code,503)
                        current_capture_error.exception.close()
                        current_capture_mock.assert_called_once()
                        current_gpu_mock.assert_not_called()
                    with patch.object(gpu_job_queue,'list_waiting_gpu_jobs',return_value={'jobs':[{'id':'job-1','service':'image','executor_identity':'invalid'}]}),patch('workflow.common.gpu_status.read_gpu_status',side_effect=AssertionError('GPU 조회 금지')) as current_gpu_mock:
                        with self.assertRaises(HTTPError) as current_identity_error:
                            urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/hermes-gpu-queue',timeout=5)
                        self.assertEqual(current_identity_error.exception.code,503)
                        current_identity_error.exception.close()
                        current_gpu_mock.assert_not_called()
                    with patch.object(gpu_job_queue,'fingerprint_gpu_queue_ticket',side_effect=['a'*64,'b'*64]),patch('workflow.common.gpu_status.read_gpu_status',side_effect=AssertionError('GPU 조회 금지')) as current_gpu_mock:
                        with self.assertRaises(HTTPError) as current_changed_error:
                            urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/hermes-gpu-queue',timeout=5)
                        self.assertEqual(current_changed_error.exception.code,503)
                        current_changed_error.exception.close()
                        current_gpu_mock.assert_not_called()
                    with patch('workflow.common.gpu_status.read_gpu_status',side_effect=RuntimeError('GPU unavailable')):
                        with urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/gpu-queue',timeout=5) as current_response_value:
                            current_independent_record=json.load(current_response_value)
                    self.assertEqual(current_independent_record['gpu_status']['status'],'unavailable')
                    self.assertEqual(current_independent_record['jobs'][0]['id'],current_job_path.name)
                    from urllib.error import HTTPError
                    (current_job_path/'gpu-command.json').write_text('[]')
                    with self.assertRaises(HTTPError) as current_malformed_error:
                        urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/gpu-queue',timeout=5)
                    self.assertEqual(current_malformed_error.exception.code,503)
                    current_malformed_error.exception.close()
                    with patch('workflow.common.gpu_status.read_gpu_status',side_effect=AssertionError('GPU 조회 금지')) as current_gpu_mock:
                        with self.assertRaises(HTTPError) as current_hermes_error:
                            urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/hermes-gpu-queue',timeout=5)
                        self.assertEqual(current_hermes_error.exception.code,503)
                        current_hermes_error.exception.close()
                        current_gpu_mock.assert_not_called()
                    with patch.object(gpu_job_queue,'list_waiting_gpu_jobs',side_effect=RuntimeError('path loop')):
                        with self.assertRaises(HTTPError) as current_http_error:
                            urllib.request.urlopen('http://127.0.0.1:'+str(current_server_value.server_port)+'/management/gpu-queue',timeout=5)
                    self.assertEqual(current_http_error.exception.code,503)
                    current_http_error.exception.close()
                finally:
                    current_server_value.shutdown()
                    current_server_thread.join(timeout=5)
                    current_server_value.server_close()

    def test_bounded_writer_observation_checks_workspace_inside_tmp(self):
        import yaml
        from generators.writer_agent import documents
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_root_path=Path(current_temporary_directory)
            current_queue_path=current_root_path/'.tmp'/'gpu-queue'
            current_queue_path.mkdir(parents=True)
            current_state_path=current_root_path/'.tmp'/'writer-state'
            current_job_path=current_state_path/'jobs'/'20261121-120000-12345678'
            current_job_path.mkdir(parents=True)
            (current_job_path/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_path/'gpu-command.json').write_text(json.dumps({'service':'writer-agent'}))
            current_ticket_path=current_queue_path/'ticket.json'
            current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            current_config_path=current_root_path/'workspace.yaml'
            current_config_path.write_text(yaml.safe_dump({'schema_version':1,'document_root':str(current_root_path/'docs'),'state_root':str(current_state_path),'write_roots':['ideas'],'excluded_roots':[],'protected_paths':[],'catalog_path':None}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root_path),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path),patch.object(documents,'DEFAULT_WORKSPACE_CONFIG',current_config_path):
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(observation_limits=True)['jobs'][0]['id'],current_job_path.name)
                current_other_path=current_root_path/'.tmp'/'other'/'jobs'/current_job_path.name
                current_other_path.mkdir(parents=True)
                (current_other_path/'status.json').write_text(json.dumps({'status':'queued'}))
                (current_other_path/'gpu-command.json').write_text(json.dumps({'service':'writer-agent'}))
                current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_other_path)}))
                with self.assertRaisesRegex(ValueError,'경로와 서비스'):
                    gpu_job_queue.list_waiting_gpu_jobs(observation_limits=True)
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs()['jobs'][0]['id'],current_job_path.name)
                self.assertTrue(current_ticket_path.is_file())

    def test_bounded_observation_preserves_multiple_job_order_and_identity(self):
        with tempfile.TemporaryDirectory() as current_root_name:
            current_root_path=Path(current_root_name)
            current_queue_path=current_root_path/'.tmp'/'gpu-queue'
            current_queue_path.mkdir(parents=True)
            current_job_cases=(('a.json','2026-11-20_00-00-00-12345678','kimodo'),('b.json','2026-11-20_00-00-01-12345678','kimodo'),('c.json','2026-11-20_00-00-02-12345678','kimodo'))
            for current_ticket_name,current_job_name,current_service_name in current_job_cases:
                current_job_path=current_root_path/'.tmp'/'test'/'kimodo'/current_job_name
                current_job_path.mkdir(parents=True)
                (current_job_path/'status.json').write_text(json.dumps({'status':'queued'}))
                (current_job_path/'gpu-command.json').write_text(json.dumps({'service':current_service_name}))
                (current_queue_path/current_ticket_name).write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            (current_queue_path/'priority-order').write_text(json.dumps({'c.json':-1,'a.json':1}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root_path),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path):
                current_existing_jobs=gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)['jobs']
                current_bounded_jobs=gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)['jobs']
                self.assertEqual(current_bounded_jobs,current_existing_jobs)
                self.assertEqual([current_job_record['id'] for current_job_record in current_bounded_jobs],[current_job_cases[2][1],current_job_cases[1][1],current_job_cases[0][1]])
                self.assertTrue(all(current_job_record['service']=='kimodo' and current_job_record['executor_identity']=='unverified' for current_job_record in current_bounded_jobs))

    def test_bounded_observation_rejects_unsafe_queue_files(self):
        from workflow.domains.hermes_agent.management_observer import read_hermes_management_snapshot
        with tempfile.TemporaryDirectory() as current_temp_name:
            current_queue_path=Path(current_temp_name)/'queue'
            current_queue_path.mkdir()
            current_priority_path=current_queue_path/'priority-order'
            current_priority_path.write_text(json.dumps({'padding':'x'*64}))
            with patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path),patch.object(gpu_job_queue,'GPU_OBSERVATION_MAXIMUM_BYTES',32):
                with self.assertRaises(ValueError):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                with patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}):
                    self.assertEqual(read_hermes_management_snapshot()['queue']['status'],'unavailable')
                current_priority_path.unlink()
                os.mkfifo(current_priority_path)
                with self.assertRaises(ValueError):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)
                current_priority_path.unlink()
                (current_queue_path/'a.txt').touch()
                (current_queue_path/'b.txt').touch()
                with patch.object(gpu_job_queue,'GPU_OBSERVATION_MAXIMUM_ENTRIES',1):
                    with self.assertRaises(ValueError):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True,observation_limits=True)

    def test_priority_preview_rejects_unavailable_bounded_queue(self):
        from workflow.domains.hermes_agent import management_observer
        from workflow.domains.hermes_agent.priority_observer import preview_hermes_queue_priority
        with tempfile.TemporaryDirectory() as current_temp_name:
            current_queue_path=Path(current_temp_name)/'queue'
            current_queue_path.mkdir()
            (current_queue_path/'priority-order').write_text(json.dumps({'padding':'x'*64}))
            with patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path),patch.object(gpu_job_queue,'GPU_OBSERVATION_MAXIMUM_BYTES',32),patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}),patch.object(management_observer,'inspect_hermes_model_status',return_value={}),patch.object(management_observer,'read_hermes_gpu_reservation_snapshot',return_value={'status':'unavailable'}),patch.object(management_observer,'read_hermes_generator_snapshot',return_value={}),patch.object(management_observer,'read_hermes_recent_job_snapshot',return_value={}):
                with self.assertRaisesRegex(ValueError,'GPU 대기열을 확인할 수 없습니다'):
                    preview_hermes_queue_priority('kimodo','2026-11-20_00-00-00-12345678')
                self.assertFalse((current_queue_path/'execution.lock').exists())

    def test_priority_order_and_running_rejection(self):
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_queue_directory = Path(current_temp_directory) / 'queue'
            current_queue_directory.mkdir()
            for current_job_index in range(3):
                current_job_directory = Path(current_temp_directory) / f'job-{current_job_index}'
                current_job_directory.mkdir()
                (current_job_directory / 'status.json').write_text(json.dumps({'status':'queued'}))
                (current_queue_directory / f'{current_job_index}.json').write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_directory)}))
            with patch.object(gpu_job_queue, 'GPU_QUEUE_DIRECTORY', current_queue_directory):
                gpu_job_queue.prioritize_waiting_generation('job-2')
                self.assertEqual([current_ticket_path.name for current_ticket_path in gpu_job_queue.read_priority_tickets()], ['2.json','0.json','1.json'])
                gpu_job_queue.prioritize_waiting_generation('job-1')
                self.assertEqual([current_ticket_path.name for current_ticket_path in gpu_job_queue.read_priority_tickets()], ['1.json','2.json','0.json'])
                (Path(current_temp_directory)/'job-0/status.json').write_text(json.dumps({'status':'running'}))
                with self.assertRaises(ValueError):
                    gpu_job_queue.prioritize_waiting_generation('job-0')

    def test_priority_rejects_other_service_and_unverified_shared_source(self):
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_root=Path(current_temp_directory)
            current_queue_directory=current_root/'.tmp/gpu-queue'
            current_queue_directory.mkdir(parents=True)
            current_job_directory=current_root/'.tmp/test/kimodo/job-1'
            current_job_directory.mkdir(parents=True)
            (current_job_directory/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_directory/'gpu-command.json').write_text(json.dumps({'service':'image'}))
            (current_queue_directory/'one.json').write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_directory)}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_directory):
                with self.assertRaises(ValueError):gpu_job_queue.prioritize_waiting_generation('job-1','minimax-h3-i2v')
                self.assertFalse((current_queue_directory/'priority-order').exists())
                self.assertEqual(gpu_job_queue.prioritize_waiting_generation('job-1','kimodo')['queue_position'],1)
                current_before=(current_queue_directory/'priority-order').read_text()
                current_bad_directory=current_root/'.tmp/test/other/job-2'
                current_bad_directory.mkdir(parents=True)
                (current_bad_directory/'status.json').write_text(json.dumps({'status':'queued'}))
                (current_bad_directory/'gpu-command.json').write_text(json.dumps({'service':'image'}))
                (current_queue_directory/'two.json').write_text(json.dumps({'pid':os.getpid(),'path':str(current_bad_directory)}))
                with self.assertRaises(ValueError):gpu_job_queue.prioritize_waiting_generation('job-2','kimodo')
                self.assertEqual((current_queue_directory/'priority-order').read_text(),current_before)

    def test_retired_music_priority_rejected_before_queue_lookup(self):
        from workflow.domains.hermes_agent.priority_observer import preview_hermes_queue_priority
        with patch('workflow.domains.hermes_agent.management_observer.read_hermes_management_snapshot') as read_queue_snapshot:
            with self.assertRaisesRegex(ValueError, '지원하지 않는 관리 명령'):
                preview_hermes_queue_priority('music-unregistered', '2026-11-18_12-00-00-12345678')
            read_queue_snapshot.assert_not_called()

    def test_dedicated_priority_requires_registered_job_root(self):
        from workflow.domains.hermes_agent.priority_observer import preview_hermes_queue_priority
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_root_path=Path(current_directory_name)
            current_queue_root=current_root_path/'.tmp/gpu-queue'
            current_queue_root.mkdir(parents=True)
            current_job_root=current_root_path / '.tmp/test' / SOUND_EFFECT_SERVICE / '2026-11-18_12-00-00-12345678'
            current_job_root.mkdir(parents=True)
            (current_job_root/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_root/'gpu-command.json').write_text(json.dumps({'service':SOUND_EFFECT_SERVICE}))
            current_ticket_path=current_queue_root/'ticket.json'
            current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_root)}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root_path),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_root):
                current_jobs=gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)['jobs']
                self.assertEqual(current_jobs[0]['source_service'], 'sfx-dasheng-audiogen')
                current_snapshot={'queue':{'status':'available','jobs':current_jobs}}
                with patch('workflow.domains.hermes_agent.management_observer.read_hermes_management_snapshot',return_value=current_snapshot):
                    self.assertEqual(preview_hermes_queue_priority(SOUND_EFFECT_SERVICE,current_job_root.name)['job_id'],current_job_root.name)
                    current_jobs[0].pop('source_service')
                    with self.assertRaises(ValueError):preview_hermes_queue_priority(SOUND_EFFECT_SERVICE,current_job_root.name)
                current_wrong_root=current_root_path/'.tmp/test/other/job-2'
                current_wrong_root.mkdir(parents=True)
                (current_wrong_root/'status.json').write_text(json.dumps({'status':'queued'}))
                (current_wrong_root/'gpu-command.json').write_text(json.dumps({'service':SOUND_EFFECT_SERVICE}))
                (current_queue_root/'wrong.json').write_text(json.dumps({'pid':os.getpid(),'path':str(current_wrong_root)}))
                with self.assertRaises(ValueError):gpu_job_queue.prioritize_waiting_generation('job-2',SOUND_EFFECT_SERVICE)
                self.assertFalse((current_queue_root/'priority-order').exists())

    def test_gateway_priority_binds_requested_service(self):
        from workflow.common.management_gateway import execute_management_command
        current_job_identifier='2026-10-09_21-13-20-1a356bbd'
        with patch.object(gpu_job_queue,'prioritize_waiting_generation',return_value={'id':current_job_identifier}) as current_priority_mock,patch('workflow.common.management_transport.send_management_json_response'):
            execute_management_command('kimodo','prioritize',{'id':current_job_identifier},gateway_request_handler=object(),service_handler_values={})
        current_priority_mock.assert_called_once_with(current_job_identifier,'kimodo')

    def test_hermes_priority_preview_requires_unique_verified_owner(self):
        from workflow.domains.hermes_agent.priority_observer import preview_hermes_queue_priority
        current_job_identifier='2026-10-09_21-13-20-1a356bbd'
        current_ticket={'id':current_job_identifier,'service':'image','source_service':'kimodo','ticket_revision':'a'*64}
        current_snapshot={'queried_at':'mock','queue':{'status':'available','jobs':[current_ticket]}}
        with patch('workflow.domains.hermes_agent.management_observer.read_hermes_management_snapshot',return_value=current_snapshot),patch.object(gpu_job_queue,'prioritize_waiting_generation') as current_priority_mock:
            current_result=preview_hermes_queue_priority('kimodo',current_job_identifier)
            self.assertEqual(current_result['queue_position'],1)
            current_ticket.pop('source_service')
            with self.assertRaises(ValueError):preview_hermes_queue_priority('kimodo',current_job_identifier)
            current_ticket['source_service']='minimax-h3-i2v'
            with self.assertRaises(ValueError):preview_hermes_queue_priority('kimodo',current_job_identifier)
            current_ticket['source_service']='kimodo'
            current_snapshot['queue']['jobs'].append(current_ticket.copy())
            with self.assertRaises(ValueError):preview_hermes_queue_priority('kimodo',current_job_identifier)
            current_snapshot['queue']['status']='unavailable'
            with self.assertRaises(ValueError):preview_hermes_queue_priority('kimodo',current_job_identifier)
            current_priority_mock.assert_not_called()

    def test_hermes_retired_services_cannot_preview_or_reorder_queue(self):
        from workflow.domains.hermes_agent import priority_observer, priority_operations
        from workflow.domains.hermes_agent.capabilities import list_management_service_registration
        current_job = '2026-10-09_21-13-20-1a356bbd'
        current_records = {item['service']:item for item in list_management_service_registration()['services']}
        self.assertNotIn('music-magenta', current_records)
        with tempfile.TemporaryDirectory() as current_temp, patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',Path(current_temp)), patch('workflow.domains.hermes_agent.management_observer.read_hermes_management_snapshot') as current_snapshot, patch.object(gpu_job_queue,'prioritize_waiting_generation') as current_priority:
            for current_service in ('music-magenta',):
                with self.subTest(service=current_service):
                    if current_service in current_records:
                        current_record = current_records[current_service]
                        self.assertNotIn('hermes-priority-submit',current_record['hermes_links'])
                        self.assertTrue(any(item['command']=='prioritize' for item in current_record['conditional_limitations']))
                    with self.assertRaisesRegex(ValueError,'폐기'):
                        priority_observer.preview_hermes_queue_priority(current_service,current_job)
                    with self.assertRaisesRegex(ValueError,'폐기'):
                        priority_operations.submit_hermes_priority_once('request_123',current_service,current_job,'a'*64)
            current_snapshot.assert_not_called()
            current_priority.assert_not_called()
            self.assertFalse(list(Path(current_temp).glob('*.json')))
        self.assertIn('hermes-priority-submit',current_records['kimodo']['hermes_links'])

    def test_priority_rejects_replaced_ticket_without_changing_order(self):
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_root=Path(current_temp_directory)
            current_queue_directory=current_root/'.tmp/gpu-queue'
            current_queue_directory.mkdir(parents=True)
            current_job_directory=current_root/'.tmp/test/kimodo/job-1'
            current_job_directory.mkdir(parents=True)
            (current_job_directory/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_directory/'gpu-command.json').write_text(json.dumps({'service':'image'}))
            current_ticket=current_queue_directory/'ticket.json'
            current_ticket.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_directory)}))
            current_revision=gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket)
            current_ticket.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_directory),'changed':True}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_directory):
                with self.assertRaises(ValueError):gpu_job_queue.prioritize_waiting_generation('job-1','kimodo',current_revision)
                self.assertFalse((current_queue_directory/'priority-order').exists())
                current_revision=gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket)
                self.assertEqual(gpu_job_queue.prioritize_waiting_generation('job-1','kimodo',current_revision)['queue_position'],1)

    def test_queue_snapshot_rejects_ticket_changed_during_read(self):
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_root=Path(current_temp_directory)
            current_job=current_root/'.tmp/test/kimodo/job-1'
            current_job.mkdir(parents=True)
            (current_job/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job/'gpu-command.json').write_text(json.dumps({'service':'image'}))
            current_ticket=current_root/'ticket.json'
            current_ticket.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job)}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'read_priority_tickets',return_value=[current_ticket]),patch.object(gpu_job_queue,'fingerprint_gpu_queue_ticket',side_effect=['a'*64,'b'*64]):
                with self.assertRaises(ValueError):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)

    def test_ticket_start_identity_checks_pid_reuse_and_keeps_legacy(self):
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_root=Path(current_temp_directory)
            current_queue=current_root/'.tmp/gpu-queue'
            current_queue.mkdir(parents=True)
            current_job=current_root/'.tmp/test/kimodo/job-1'
            current_job.mkdir(parents=True)
            (current_job/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job/'gpu-command.json').write_text(json.dumps({'service':'image'}))
            current_ticket=current_queue/'ticket.json'
            current_start=Path(f'/proc/{os.getpid()}/stat').read_text().rpartition(') ')[2].split()[19]
            current_record={'pid':os.getpid(),'path':str(current_job),'pid_start_token':current_start,'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
            current_ticket.write_text(json.dumps(current_record))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue):
                current_observed=gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)['jobs'][0]
                self.assertEqual(current_observed['executor_identity'],'verified')
                self.assertNotIn('pid_start_token',current_observed)
                self.assertNotIn('boot_id',current_observed)
                current_original_boot=current_record['boot_id']
                current_record['boot_id']='00000000-0000-0000-0000-000000000000'
                current_ticket.write_text(json.dumps(current_record))
                with self.assertRaisesRegex(ValueError,'부팅 신원'):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
                self.assertIsNone(gpu_job_queue.select_runnable_ticket(999999,'vram'))
                current_record['boot_id']=current_original_boot
                current_ticket.write_text(json.dumps(current_record))
                current_revision=gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket)
                current_record['pid_start_token']=str(int(current_start)+1)
                current_ticket.write_text(json.dumps(current_record))
                with self.assertRaisesRegex(ValueError,'신원'):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
                self.assertIsNone(gpu_job_queue.select_runnable_ticket(999999,'vram'))
                with self.assertRaisesRegex(ValueError,'신원'):gpu_job_queue.prioritize_waiting_generation('job-1','kimodo',gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket))
                self.assertFalse((current_queue/'priority-order').exists())
                for current_bad_field,current_bad_value in (('pid_start_token',None),('boot_id',None),('pid_start_token',True)):
                    current_bad_record={'pid':os.getpid(),'path':str(current_job),'pid_start_token':current_start,'boot_id':current_original_boot}
                    current_bad_record[current_bad_field]=current_bad_value
                    current_ticket.write_text(json.dumps(current_bad_record))
                    with self.assertRaisesRegex(ValueError,'식별 정보'):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
                    self.assertIsNone(gpu_job_queue.select_runnable_ticket(999999,'vram'))
                    with self.assertRaisesRegex(ValueError,'식별 정보'):gpu_job_queue.prioritize_waiting_generation('job-1','kimodo',gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket))
                self.assertFalse((current_queue/'priority-order').exists())
                current_record['pid_start_token']=current_start
                current_record.pop('boot_id')
                current_ticket.write_text(json.dumps(current_record))
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)['jobs'][0]['executor_identity'],'unverified')
                current_record.pop('pid_start_token')
                current_ticket.write_text(json.dumps(current_record))
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)['jobs'][0]['executor_identity'],'unverified')
                self.assertEqual(gpu_job_queue.prioritize_waiting_generation('job-1','kimodo',gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket))['queue_position'],1)

    def test_invalid_ticket_pid_never_queries_or_reorders_processes(self):
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_root=Path(current_temp_directory)
            current_queue=current_root/'.tmp/gpu-queue'
            current_queue.mkdir(parents=True)
            current_job=current_root/'.tmp/test/kimodo/job-1'
            current_job.mkdir(parents=True)
            (current_job/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job/'gpu-command.json').write_text(json.dumps({'service':'image'}))
            current_ticket=current_queue/'ticket.json'
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue),patch.object(gpu_job_queue.os,'kill') as current_kill_mock:
                for current_bad_pid in (0,-1,True,'12',None,10**100):
                    current_ticket.write_text(json.dumps({'pid':current_bad_pid,'path':str(current_job)}))
                    with self.assertRaisesRegex(ValueError,'PID'):gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
                    self.assertIsNone(gpu_job_queue.select_runnable_ticket(999999,'vram'))
                    with self.assertRaisesRegex(ValueError,'PID'):gpu_job_queue.prioritize_waiting_generation('job-1','kimodo',gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket))
                current_kill_mock.assert_not_called()
                self.assertFalse((current_queue/'priority-order').exists())

    def test_missing_live_ticket_job_files_are_not_reported_as_empty_queue(self):
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_root=Path(current_temp_directory)
            current_job=current_root/'.tmp/test/kimodo/job-1'
            current_job.mkdir(parents=True)
            current_ticket=current_root/'ticket.json'
            current_ticket.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job)}))
            with patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'read_priority_tickets',return_value=[current_ticket]):
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(),{'jobs':[]})
                with self.assertRaisesRegex(ValueError,'작업 기록'):
                    gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
                (current_job/'status.json').write_text(json.dumps({'status':'queued'}))
                with self.assertRaisesRegex(ValueError,'작업 기록'):
                    gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
                (current_job/'gpu-command.json').write_text(json.dumps({'service':'image'}))
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)['jobs'][0]['id'],'job-1')
                for current_bad_status in ('unknown','unexpected',None):
                    (current_job/'status.json').write_text(json.dumps({'status':current_bad_status}))
                    self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(),{'jobs':[]})
                    with self.assertRaisesRegex(ValueError,'상태'):
                        gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True)
                (current_job/'status.json').write_text(json.dumps({'status':'running'}))
                self.assertEqual(gpu_job_queue.list_waiting_gpu_jobs(include_source_identity=True),{'jobs':[]})

    def test_stale_ticket_receipt_never_reorders_or_retries(self):
        from workflow.domains.hermes_agent import priority_operations
        current_job='2026-10-09_21-13-20-1a356bbd'
        with tempfile.TemporaryDirectory() as current_temp:
            current_root=Path(current_temp)
            current_queue=current_root/'queue'
            current_queue.mkdir()
            current_job_directory=current_root/'generators/kimodo/outputs'/current_job
            current_job_directory.mkdir(parents=True)
            (current_job_directory/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_directory/'gpu-command.json').write_text(json.dumps({'service':'image'}))
            current_ticket=current_queue/'ticket.json'
            current_ticket.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_directory)}))
            current_revision=gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket)
            current_ticket.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_directory),'changed':True}))
            with patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',current_root/'receipts'),patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue):
                with self.assertRaises(ValueError):priority_operations.submit_hermes_priority_once('request_stale','kimodo',current_job,current_revision)
                self.assertEqual(priority_operations.read_hermes_priority_receipt('request_stale')['state'],'unknown')
                self.assertFalse((current_queue/'priority-order').exists())
                current_repeat=priority_operations.submit_hermes_priority_once('request_stale','kimodo',current_job,current_revision)
                self.assertTrue(current_repeat['duplicate'])
                self.assertEqual(current_repeat['state'],'unknown')
                self.assertFalse((current_queue/'priority-order').exists())

    def test_malformed_priority_receipt_and_boolean_queue_position_fail_closed(self):
        from workflow.domains.hermes_agent import priority_operations
        current_job='2026-10-09_21-13-20-1a356bbd'
        current_record={'version':True,'id':'request_bool','service':'kimodo','job_id':current_job,'ticket_revision':'a'*64,'state':'completed'}
        with self.assertRaises(ValueError):priority_operations.inspect_hermes_priority_receipt(current_record,'request_bool')
        with tempfile.TemporaryDirectory() as current_temp,patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',Path(current_temp)),patch.object(gpu_job_queue,'prioritize_waiting_generation',return_value={'id':current_job,'status':'queued','queue_position':True}) as current_mock:
            with self.assertRaises(ValueError):priority_operations.submit_hermes_priority_once('request_bool','kimodo',current_job,'a'*64)
            self.assertEqual(priority_operations.read_hermes_priority_receipt('request_bool')['state'],'unknown')
            self.assertTrue(priority_operations.submit_hermes_priority_once('request_bool','kimodo',current_job,'a'*64)['duplicate'])
            current_mock.assert_called_once()

    def test_oversized_priority_receipt_blocks_reordering(self):
        from workflow.domains.hermes_agent import priority_operations
        from workflow.domains.hermes_agent.delegation_store import HERMES_DELEGATION_RECORD_MAXIMUM_BYTES
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_receipt_root=Path(current_directory_name)
            (current_receipt_root/'request_prior.json').write_bytes(b'x'*(HERMES_DELEGATION_RECORD_MAXIMUM_BYTES+1))
            with patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',current_receipt_root),patch('workflow.common.gpu_job_queue.prioritize_waiting_generation') as current_submit_mock:
                with self.assertRaises(ValueError):priority_operations.submit_hermes_priority_once('request_new','kimodo','2026-11-20_00-00-00-12345678','a'*64)
                current_submit_mock.assert_not_called()

    def test_hermes_priority_receipt_is_idempotent_and_recovers_unknown(self):
        from concurrent.futures import ThreadPoolExecutor
        from workflow.domains.hermes_agent import priority_operations
        current_job='2026-10-09_21-13-20-1a356bbd'
        current_revision='a'*64
        current_response={'id':current_job,'status':'queued','queue_position':1}
        with tempfile.TemporaryDirectory() as current_temp,patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',Path(current_temp)),patch.object(gpu_job_queue,'prioritize_waiting_generation',return_value=current_response) as current_priority_mock:
            with ThreadPoolExecutor(max_workers=4) as current_executor:
                current_results=list(current_executor.map(lambda _:priority_operations.submit_hermes_priority_once('request_123','kimodo',current_job,current_revision),range(4)))
            self.assertEqual(sum(not item['duplicate'] for item in current_results),1)
            current_priority_mock.assert_called_once_with(current_job,'kimodo',current_revision)
            self.assertEqual(priority_operations.read_hermes_priority_receipt('request_123')['state'],'completed')
            with self.assertRaises(ValueError):priority_operations.submit_hermes_priority_once('request_123','kimodo',current_job,'b'*64)
            self.assertEqual(current_priority_mock.call_count,1)
        with tempfile.TemporaryDirectory() as current_temp,patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',Path(current_temp)),patch.object(gpu_job_queue,'prioritize_waiting_generation',side_effect=OSError('response lost')) as current_priority_mock:
            with self.assertRaises(OSError):priority_operations.submit_hermes_priority_once('request_456','kimodo',current_job,current_revision)
            self.assertEqual(priority_operations.read_hermes_priority_receipt('request_456')['state'],'unknown')
            self.assertTrue(priority_operations.submit_hermes_priority_once('request_456','kimodo',current_job,current_revision)['duplicate'])
            current_priority_mock.assert_called_once()

    def test_hermes_priority_preserves_changed_receipt(self):
        from workflow.domains.hermes_agent import priority_operations
        current_job_identifier='2026-10-09_21-13-20-1a356bbd'
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_receipt_path=Path(current_directory_name)/'priority_changed_123.json'
            def change_current_receipt(current_job_value,current_service_value,current_revision_value):
                current_record_value=json.loads(current_receipt_path.read_text())
                current_record_value['external_change']='preserve'
                current_receipt_path.write_text(json.dumps(current_record_value))
                return {'id':current_job_value,'status':'queued','queue_position':1}
            with patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',Path(current_directory_name)),patch.object(gpu_job_queue,'prioritize_waiting_generation',side_effect=change_current_receipt) as current_priority_mock:
                with self.assertRaisesRegex(ValueError,'접수 기록이 변경'):
                    priority_operations.submit_hermes_priority_once('priority_changed_123','kimodo',current_job_identifier,'a'*64)
                self.assertEqual(json.loads(current_receipt_path.read_text())['external_change'],'preserve')
                self.assertEqual(json.loads(current_receipt_path.read_text())['state'],'dispatching')
                current_priority_mock.assert_called_once()

    def test_hermes_priority_different_id_does_not_repeat_unknown(self):
        from workflow.domains.hermes_agent import priority_operations
        current_job_identifier='2026-10-09_21-13-20-1a356bbd'
        with tempfile.TemporaryDirectory() as current_directory_name,patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',Path(current_directory_name)),patch.object(gpu_job_queue,'prioritize_waiting_generation',side_effect=OSError('response lost')) as current_priority_mock:
            with self.assertRaises(OSError):priority_operations.submit_hermes_priority_once('priority_original_123','kimodo',current_job_identifier,'a'*64)
            with self.assertRaisesRegex(ValueError,'기존 우선 실행 접수'):
                priority_operations.submit_hermes_priority_once('priority_different_123','kimodo',current_job_identifier,'a'*64)
            self.assertEqual(priority_operations.read_hermes_priority_receipt('priority_original_123')['state'],'unknown')
            current_priority_mock.assert_called_once()

    def test_hermes_priority_different_ids_race_once(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        from workflow.domains.hermes_agent import priority_operations
        current_job_identifier='2026-10-09_21-13-20-1a356bbd'
        current_start_barrier=threading.Barrier(3)
        with tempfile.TemporaryDirectory() as current_directory_name,patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',Path(current_directory_name)),patch.object(gpu_job_queue,'prioritize_waiting_generation',return_value={'id':current_job_identifier,'status':'queued','queue_position':1}) as current_priority_mock:
            def submit_racing_priority(current_index_value):
                current_start_barrier.wait(timeout=5)
                try:
                    return priority_operations.submit_hermes_priority_once(f'priority_race_{current_index_value:03d}','kimodo',current_job_identifier,'a'*64)['state']
                except ValueError as current_error_value:
                    return str(current_error_value)
            with ThreadPoolExecutor(max_workers=3) as current_executor_value:
                current_result_values=list(current_executor_value.map(submit_racing_priority,range(3)))
            self.assertEqual(current_result_values.count('completed'),1)
            self.assertEqual(sum('기존 우선 실행 접수' in current_result_value for current_result_value in current_result_values),2)
            current_priority_mock.assert_called_once()

    def test_hermes_priority_corrupt_receipt_blocks_dispatch(self):
        from workflow.domains.hermes_agent import priority_operations
        current_job_identifier='2026-10-09_21-13-20-1a356bbd'
        with tempfile.TemporaryDirectory() as current_directory_name:
            (Path(current_directory_name)/'priority_corrupt_123.json').write_text('{')
            with patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',Path(current_directory_name)),patch.object(gpu_job_queue,'prioritize_waiting_generation') as current_priority_mock:
                with self.assertRaises(ValueError):priority_operations.submit_hermes_priority_once('priority_new_123','kimodo',current_job_identifier,'a'*64)
                current_priority_mock.assert_not_called()
                self.assertFalse((Path(current_directory_name)/'priority_new_123.json').exists())

    def test_hermes_priority_submission_uses_only_isolated_ticket(self):
        from workflow.domains.hermes_agent import priority_operations
        current_job='2026-10-09_21-13-20-1a356bbd'
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_root=Path(current_temp_directory)
            current_queue=current_root/'.tmp/gpu-queue'
            current_queue.mkdir(parents=True)
            current_job_directory=current_root/'.tmp/test/kimodo'/current_job
            current_job_directory.mkdir(parents=True)
            (current_job_directory/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_directory/'gpu-command.json').write_text(json.dumps({'service':'image'}))
            current_ticket=current_queue/'ticket.json'
            current_ticket.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_directory)}))
            current_revision=gpu_job_queue.fingerprint_gpu_queue_ticket(current_ticket)
            with patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',current_root/'receipts'),patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue):
                current_result=priority_operations.submit_hermes_priority_once('request_789','kimodo',current_job,current_revision)
                self.assertEqual(current_result['state'],'completed')
                self.assertTrue(priority_operations.submit_hermes_priority_once('request_789','kimodo',current_job,current_revision)['duplicate'])
                self.assertEqual(json.loads((current_queue/'priority-order').read_text())['ticket.json'],-1)

    def test_review_again_after_another_job_moves_ahead(self):
        from workflow.domains.hermes_agent import priority_operations
        from workflow.domains.hermes_agent.management_observer import read_hermes_queue_snapshot
        from workflow.common.operations_history import read_operations_priority_request
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue = root / '.tmp/gpu-queue'
            queue.mkdir(parents=True)
            jobs = ['2026-12-27_08-54-45-4e32dc5c', '2026-12-27_08-54-45-363615a3']
            for index, job in enumerate(jobs):
                folder = root / '.tmp/test/kimodo' / job
                folder.mkdir(parents=True)
                (folder / 'status.json').write_text(json.dumps({'status':'queued','message':gpu_job_queue.PRIORITY_MEMORY_WAIT}))
                (folder / 'gpu-command.json').write_text(json.dumps({'service':'image'}))
                (queue / f'{index}.json').write_text(json.dumps({'pid':os.getpid(),'path':str(folder)}))
            with (patch.object(priority_operations,'PRIORITY_RECEIPT_ROOT',root/'receipts'),
                  patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',root),
                  patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',queue)):
                original = read_hermes_queue_snapshot()['jobs'][0]
                request_id = 'priority_' + 'a'*64
                args = (request_id, 'kimodo', jobs[0], original['ticket_revision'])
                priority_operations.submit_hermes_priority_once(*args)
                gpu_job_queue.prioritize_waiting_generation(jobs[1], 'kimodo')
                self.assertTrue(priority_operations.submit_hermes_priority_once(*args)['duplicate'])
                current = read_hermes_queue_snapshot()['jobs'][1]
                self.assertEqual(current['id'], jobs[0])
                self.assertNotEqual(current['ticket_revision'], original['ticket_revision'])
                with self.assertRaisesRegex(ValueError,'변경'):
                    gpu_job_queue.prioritize_waiting_generation(jobs[0], 'kimodo', original['ticket_revision'])
                def observe(service, command, payload):
                    if command == 'hermes-priority-receipt':
                        return priority_operations.read_hermes_priority_receipt(payload['request_id'])
                    return {'job_id':jobs[0],'service':'kimodo','queue_position':2,'queue_count':2,'wait_reason':current['wait_reason']}
                notice = read_operations_priority_request(request_id, observe)
                self.assertIn('현재 대기 순위 2 / 2', notice)
                self.assertIn(gpu_job_queue.PRIORITY_MEMORY_WAIT, notice)
                priority_operations.submit_hermes_priority_once('request_new', 'kimodo', jobs[0], current['ticket_revision'])
                self.assertEqual(read_hermes_queue_snapshot()['jobs'][0]['id'], jobs[0])

    def test_gateway_priority_route(self):
        self.assertEqual(resolve_management_command('kimodo','prioritize',{'id':'2026-10-09_21-13-20-1a356bbd'}), ('POST','/kimodo/history/2026-10-09_21-13-20-1a356bbd/prioritize'))
        with self.assertRaises(ValueError):
            resolve_management_command('kimodo','prioritize',{'id':'../invalid'})
