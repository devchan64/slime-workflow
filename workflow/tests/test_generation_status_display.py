"""생성 상태·측정 기록과 영상 파일 제공 계약을 검증한다."""
import unittest


class GenerationStatusDisplayTests(unittest.TestCase):
    def test_gateway_validates_local_host_and_matching_origin(self):
        from types import SimpleNamespace
        from workflow.common.management_transport import validate_management_http_request
        for current_host_value in ('localhost:8770', '127.0.0.1:8770'):
            current_http_handler = SimpleNamespace(server=SimpleNamespace(server_port=8770), command='POST', headers={
                'Host': current_host_value, 'Origin': 'http://' + current_host_value, 'Content-Length': '2'})
            self.assertEqual(validate_management_http_request(current_http_handler), 2)
            current_http_handler.headers['Origin'] = 'http://evil.example'
            with self.assertRaises(ValueError):
                validate_management_http_request(current_http_handler)
        for current_host_value in ('evil.example:8770', 'localhost:8771', 'localhost.evil.example:8770'):
            current_http_handler.headers = {'Host': current_host_value}
            with self.assertRaises(ValueError):
                validate_management_http_request(current_http_handler)

    def test_video_route_serves_partial_content(self):
        import io
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import Mock
        from workflow.common.reference_video_generation import ReferenceVideoGenerationManager
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_service_instance = ReferenceVideoGenerationManager.__new__(ReferenceVideoGenerationManager)
            current_service_instance.route_prefix_value = '/wan22-fun-control'
            current_service_instance.job_storage_root = Path(current_temp_directory)
            current_relative_path = '2026-10-26_21-16-00-17e2e71e/attempts/' + 'a' * 32 + '/preview.mp4'
            current_video_path = Path(current_temp_directory) / current_relative_path
            current_video_path.parent.mkdir(parents=True)
            current_video_path.write_bytes(bytes(range(100)))
            for current_range_value, current_status_code, current_expected_bytes in (
                ('bytes=0-1', 206, bytes(range(2))),
                ('bytes=90-', 206, bytes(range(90, 100))),
                ('bytes=100-', 416, b''),
            ):
                current_response_headers = {}
                current_http_handler = SimpleNamespace(
                    path='/wan22-fun-control/jobs/' + current_relative_path, command='GET',
                    headers={'Host': '127.0.0.1:8771', 'Range': current_range_value},
                    server=SimpleNamespace(server_port=8771), send_response=Mock(),
                    send_header=lambda current_header_name, current_header_value: current_response_headers.update({current_header_name: current_header_value}),
                    end_headers=Mock(), wfile=io.BytesIO())
                self.assertTrue(current_service_instance.handle_image_request(current_http_handler))
                current_http_handler.send_response.assert_called_once_with(current_status_code)
                self.assertEqual(current_http_handler.wfile.getvalue(), current_expected_bytes)
                self.assertEqual(current_response_headers['Accept-Ranges'], 'bytes')
                if current_status_code == 206:
                    self.assertEqual(current_response_headers['Content-Type'], 'video/mp4')

    def test_kimodo_thirty_degree_videos_support_range_requests(self):
        import io
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import Mock
        from workflow.common.reference_video_generation import ReferenceVideoGenerationManager
        with tempfile.TemporaryDirectory() as current_temp_directory:
            current_service_instance = ReferenceVideoGenerationManager.__new__(ReferenceVideoGenerationManager)
            current_service_instance.route_prefix_value = '/kimodo'
            current_service_instance.job_storage_root = Path(current_temp_directory)
            current_attempt_path = '2026-11-06_23-16-00-17e2e71e/attempts/' + 'a' * 32
            for current_video_kind in ('soma-render', 'soma-direct', 'dwpose'):
                for current_direction_name in ('front_left_30', 'front_right_30', 'front_right_15'):
                    with self.subTest(kind=current_video_kind, direction=current_direction_name):
                        current_relative_path = f'{current_attempt_path}/{current_video_kind}-{current_direction_name}.mp4'
                        current_video_path = Path(current_temp_directory) / current_relative_path
                        current_video_path.parent.mkdir(parents=True, exist_ok=True)
                        current_video_path.write_bytes(b'video-data')
                        current_response_headers = {}
                        current_http_handler = SimpleNamespace(
                            path='/kimodo/jobs/' + current_relative_path, command='GET',
                            headers={'Host': '127.0.0.1:8771', 'Range': 'bytes=0-4'},
                            server=SimpleNamespace(server_port=8771), send_response=Mock(),
                            send_header=lambda current_header_name, current_header_value: current_response_headers.update({current_header_name: current_header_value}),
                            end_headers=Mock(), wfile=io.BytesIO())
                        self.assertTrue(current_service_instance.handle_image_request(current_http_handler))
                        current_http_handler.send_response.assert_called_once_with(206)
                        self.assertEqual(current_http_handler.wfile.getvalue(), b'video')
                        self.assertEqual(current_response_headers['Content-Type'], 'video/mp4')
                        self.assertEqual(current_response_headers['Content-Range'], 'bytes 0-4/10')

    def test_measurement_failure_preserves_previous_peak(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from workflow.common.generation_telemetry import GenerationTelemetryRecorder
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_attempt_root=Path(current_directory_name)
            current_recorder_value=GenerationTelemetryRecorder(current_attempt_root,0,[])
            current_device_sample = lambda current_vram_value: json.dumps({'gpu_data':[{'gpu':'A','mem_usage':{'used_vram':{'value':current_vram_value},'used_gtt':{'value':0}}}]})
            current_process_sample = lambda current_count_value: json.dumps([{'gpu':'A','process_list':[{'process_info':{'pid':100,'memory_usage':{'vram_mem':{'unit':'B','value':200*1048576},'gtt_mem':{'unit':'B','value':0}}}}]*current_count_value}])
            with patch('workflow.common.generation_telemetry.os.getpid',return_value=100), patch('workflow.common.generation_telemetry.Path.glob',return_value=[]), patch('workflow.common.generation_telemetry.subprocess.check_output',side_effect=[current_device_sample(500),current_process_sample(1),current_device_sample(600),current_process_sample(2)]):
                current_recorder_value.capture_generation_memory()
                current_recorder_value.finish_generation_telemetry('failed')
            current_saved_metrics=json.loads((current_attempt_root/'metrics.json').read_text())
            self.assertEqual(current_saved_metrics['status'],'failed')
            gpu=current_saved_metrics['gpu_observations']['GPU-A']
            self.assertIsNone(gpu['process_current_mib'])
            self.assertEqual(gpu['process_peak_mib'], 200)
            self.assertIn('장치·PID가 중복', gpu['measurement_reason'])
            self.assertTrue(current_saved_metrics['measurement_gaps'])

    def test_tile_estimate_uses_common_schema_without_request_mtime(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from workflow.domains.tile.tile_generation import TileGenerationManager
        with tempfile.TemporaryDirectory() as current_temporary_root:
            current_job_directory = Path(current_temporary_root)
            (current_job_directory / 'request.json').write_text(json.dumps({}))
            current_service_instance = TileGenerationManager()
            with patch.object(current_service_instance, 'list_generation_history', return_value=[]):
                current_status_record = current_service_instance.enrich_generation_status(current_job_directory, {'status':'running'})
            self.assertIsNone(current_status_record['estimate']['remaining'])
            self.assertIsNone(current_status_record['estimate']['completion'])
            self.assertIn('실행 시작 시각', current_status_record['estimate']['basis'])

    def test_worker_stage_does_not_replace_full_job_memory_and_eta(self):
        from workflow.common.queue_generation_telemetry import merge_generation_worker_metrics
        current_queue_metrics = {'started_at':'2026-10-15T12:00:00+09:00', 'stage':'worker', 'gpu_observations':{'gpu':{'process_current_mib':300,'process_peak_mib':900,'scope':'실행기와 모든 자식'}}, 'estimate':{'remaining':23,'basis':'전체 작업'}}
        current_worker_metrics = {'started_at':'2026-10-15T12:00:01+09:00', 'stage':'inference','step':2,'step_total':40,'gpu_observations':{'gpu':{'process_peak_mib':400}},'estimate':{'remaining':12}}
        current_status_record = {'status':'running','metrics':current_queue_metrics,'estimate':current_queue_metrics['estimate'],'progress':{'stage':'inference','step':2,'total':40}}
        self.assertTrue(merge_generation_worker_metrics(current_status_record, current_worker_metrics))
        self.assertIs(current_status_record['metrics'], current_queue_metrics)
        self.assertIs(current_status_record['worker_metrics'], current_worker_metrics)
        self.assertEqual(current_status_record['metrics']['gpu_observations']['gpu']['process_peak_mib'], 900)
        self.assertEqual(current_status_record['estimate']['remaining'], 23)

    def test_video_worker_inference_is_bound_to_current_attempt(self):
        from workflow.common.queue_generation_telemetry import merge_generation_worker_metrics
        queue_metrics = {'started_at':'2026-10-15T12:00:00+09:00', 'estimate':{'remaining':23,'scope':'전체 작업'}}
        worker_metrics = {'started_at':'2026-10-15T12:00:01+09:00', 'estimate':{}, 'inference_estimate':{'remaining':7,'scope':'추론 종료까지', 'sample_count':5}}
        status = {'status':'running','metrics':queue_metrics,'estimate':queue_metrics['estimate']}
        self.assertTrue(merge_generation_worker_metrics(status, worker_metrics))
        self.assertEqual(status['estimate']['remaining'], 23)
        self.assertEqual(status['worker_metrics']['inference_estimate']['remaining'], 7)
        status.pop('worker_metrics')
        worker_metrics['started_at'] = '2026-10-15T11:00:00+09:00'
        self.assertFalse(merge_generation_worker_metrics(status, worker_metrics))
        self.assertNotIn('worker_metrics', status)
