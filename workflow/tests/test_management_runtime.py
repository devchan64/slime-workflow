"""서비스 조립·경로 소유권·초기화 실패와 종료 계약."""
import contextlib
import io
from pathlib import Path
import signal
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
from workflow.common.management_runtime import ManagementServiceRuntime, bind_stored_management_service
from workflow import gateway_server


class ManagementRuntimeTests(unittest.TestCase):
    def test_sam2_gateway_binding_uses_generation_history(self):
        from workflow.common.generation_storage import resolve_generation_paths
        from workflow.common.management_runtime import create_management_runtime
        from workflow.generators.sam2 import contract as sam2_service_contract

        current_runtime_manager = create_management_runtime()
        self.addCleanup(current_runtime_manager.close_runtime_services)
        service_binding_record = current_runtime_manager.service_binding_records['sam2']
        expected_job_directory, _ = resolve_generation_paths(
            sam2_service_contract.ROOT, sam2_service_contract.SERVICE
        )
        self.assertEqual(service_binding_record.record_storage_root, expected_job_directory)
        self.assertFalse(service_binding_record.request_handler_callback(Mock()))

    def test_real_runtime_binds_model_download_status(self):
        from workflow.common.management_runtime import create_management_runtime
        current_runtime_manager = create_management_runtime()
        self.addCleanup(current_runtime_manager.close_runtime_services)
        current_http_handler = SimpleNamespace(command='GET',path='/model-downloads/status',server=SimpleNamespace(server_port=8771),headers={'Host':'127.0.0.1:8771'},send_response=Mock(),send_header=Mock(),end_headers=Mock(),wfile=io.BytesIO())
        with patch('workflow.common.model_download_records.list_model_download_records',return_value=[{'status':'running'}]):
            self.assertTrue(current_runtime_manager.dispatch_runtime_request(current_http_handler))
        current_http_handler.send_response.assert_called_once_with(200)
        self.assertIn(b'running',current_http_handler.wfile.getvalue())

    def test_real_runtime_registers_and_dispatches_license_services(self):
        import json
        from workflow.common.management_gateway import LICENSE_ONLY_SERVICES
        from workflow.common.management_runtime import create_management_runtime
        from workflow.tests.test_management_gateway import GatewayContractTest
        runtime = create_management_runtime()
        self.addCleanup(runtime.close_runtime_services)
        for service in LICENSE_ONLY_SERVICES:
            with self.subTest(service=service), \
                 patch('workflow.common.model_licenses.inspect_model_licenses', return_value='missing'), \
                 patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'):
                handler = GatewayContractTest().create_request_handler('/management/command', {
                    'service': service, 'command': 'model-status', 'payload': {}})
                self.assertTrue(runtime.dispatch_runtime_request(handler))
                self.assertEqual(handler.responses, [200])
                self.assertTrue(json.loads(handler.wfile.getvalue())['license_only'])

    def create_service_bindings(self):
        return {
            service_command_name: bind_stored_management_service(Mock(return_value=True), Path('/tmp')/service_command_name)
            for service_command_name in MANAGEMENT_SERVICE_ROUTES
        }

    def test_missing_or_unknown_binding_fails_at_startup(self):
        for invalid_binding_records in ({}, self.create_service_bindings() | {'unknown': object()}):
            with self.assertRaisesRegex(ValueError, '관리 서비스 연결 불일치'):
                ManagementServiceRuntime(invalid_binding_records, Mock(), Mock())

    def test_result_file_is_dispatched_only_to_owning_service(self):
        service_binding_records = self.create_service_bindings()
        legacy_request_handler = Mock()
        runtime_service_manager = ManagementServiceRuntime(service_binding_records, legacy_request_handler, Mock())
        current_http_handler = SimpleNamespace(command='GET', path='/minimax-h3-image/jobs/2026-09-30_01-02-03-12345678/result.png')
        self.assertTrue(runtime_service_manager.dispatch_runtime_request(current_http_handler))
        for service_command_name, service_binding_record in service_binding_records.items():
            self.assertEqual(service_binding_record.request_handler_callback.call_count, int(service_command_name == 'minimax-h3-image'))
        legacy_request_handler.assert_not_called()

    def test_record_folder_uses_same_service_binding(self):
        service_binding_records = self.create_service_bindings()
        runtime_service_manager = ManagementServiceRuntime(service_binding_records, Mock(), Mock())
        current_http_handler = SimpleNamespace(command='POST', path='/management/record-folder/open')
        with patch('workflow.common.management_runtime.handle_record_folder_request', return_value=True) as record_folder_handler:
            self.assertTrue(runtime_service_manager.dispatch_runtime_request(current_http_handler))
        recorded_folder_routes = record_folder_handler.call_args.args[1]
        for service_command_name, service_route_prefix in MANAGEMENT_SERVICE_ROUTES.items():
            record_storage_root, record_path_resolver = recorded_folder_routes[service_route_prefix]
            self.assertEqual(record_storage_root, service_binding_records[service_command_name].record_storage_root)
            self.assertEqual(record_path_resolver('same-id'), record_storage_root/'same-id')

    def test_registered_writer_handler_and_close_are_explicit(self):
        legacy_request_handler = Mock(return_value=True)
        runtime_cleanup_callback = Mock()
        current_service_bindings=self.create_service_bindings()
        runtime_service_manager = ManagementServiceRuntime(current_service_bindings, legacy_request_handler, runtime_cleanup_callback)
        current_http_handler = SimpleNamespace(command='GET', path='/writer-agent/api/state',server=SimpleNamespace(server_port=8770),headers={'Host':'127.0.0.1:8770'})
        self.assertTrue(runtime_service_manager.dispatch_runtime_request(current_http_handler))
        legacy_request_handler.assert_not_called()
        current_service_bindings['writer-agent'].request_handler_callback.assert_called_once()
        runtime_service_manager.close_runtime_services()
        runtime_service_manager.close_runtime_services()
        runtime_cleanup_callback.assert_called_once_with()
        with self.assertRaisesRegex(RuntimeError, '종료된 관리 서비스'):
            runtime_service_manager.dispatch_runtime_request(current_http_handler)

    def test_initialization_failure_is_logged_and_restores_signal_handler(self):
        previous_signal_handler = signal.getsignal(signal.SIGTERM)
        with tempfile.TemporaryDirectory() as temporary_directory_name, patch.object(gateway_server, 'WORKFLOW_ROOT_DIRECTORY', Path(temporary_directory_name)), patch('workflow.common.management_runtime.create_management_runtime', side_effect=ValueError('설정 누락')), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, '설정 누락'):
                gateway_server.run_management_gateway(9871)
            gateway_log_paths = list(Path(temporary_directory_name).rglob('*.log'))
            self.assertEqual(len(gateway_log_paths), 1)
            self.assertIn('/failure Traceback', gateway_log_paths[0].read_text())
            self.assertIn('설정 누락', gateway_log_paths[0].read_text())
        self.assertEqual(signal.getsignal(signal.SIGTERM), previous_signal_handler)
