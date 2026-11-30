import unittest
from unittest.mock import patch


class WriterGatewayClientTests(unittest.TestCase):
    def test_cli_uses_same_payload_and_http_client_preserves_token(self):
        import contextlib
        import io
        import json
        import tempfile
        from pathlib import Path
        from workflow.common.management_gateway import execute_gateway_cli,execute_management_command
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_payload_path=Path(current_directory_name)/'request.json'
            current_payload_path.write_text('{"mode":"learn","prompt":""}')
            with patch('workflow.common.management_gateway.execute_management_command',return_value={'id':'mock'}) as current_command_mock,contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(execute_gateway_cli(['command','writer-agent','writer-submit','--payload-file',str(current_payload_path)]),0)
                self.assertEqual(current_command_mock.call_args.args[:3],('writer-agent','writer-submit',{'mode':'learn','prompt':''}))
        current_http_requests=[]
        def respond_mock_request(current_request_value,**current_request_options):
            current_http_requests.append(current_request_value)
            current_envelope_record=json.loads(current_request_value.data)
            return io.BytesIO(json.dumps({'csrf_token':'mock-token'} if current_envelope_record['command']=='writer-state' else {'id':'mock'}).encode())
        with patch('urllib.request.urlopen',side_effect=respond_mock_request):
            execute_management_command('writer-agent','writer-submit',{'mode':'learn','prompt':''},'http://127.0.0.1:8770')
        self.assertEqual(len(current_http_requests),2)
        self.assertEqual(current_http_requests[-1].get_header('X-writer-token'),'mock-token')

