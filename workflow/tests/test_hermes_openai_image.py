import base64
import io
import json
import socket
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from PIL import Image
from workflow.domains.hermes_agent.openai_image import authorizes_image_request, generate_image, session_image_status


class ImageBoundaryTests(unittest.TestCase):
    def test_generation_requires_an_explicit_request(self):
        self.assertTrue(authorizes_image_request('OpenAI 이미지로 파란 원을 그려줘'))
        self.assertTrue(authorizes_image_request('갈대 여울 필드 이글아이뷰를 그려줘'))
        self.assertFalse(authorizes_image_request('필드 이글아이뷰를 그릴 수 있는지 검토해줘'))
        self.assertFalse(authorizes_image_request('OpenAI 이미지 생성 가능한지 검토해줘'))
        self.assertFalse(authorizes_image_request('OpenAI 이미지를 만들지 마'))
        self.assertFalse(authorizes_image_request('OpenAI 이미지 생성하지 말고 결과만 확인해'))
        self.assertFalse(authorizes_image_request('OpenAI 이미지 생성을 하지 마'))
        self.assertTrue(authorizes_image_request('OpenAI 이미지 편집으로 필드 이글아이뷰를 생성해줘. 없는 시설을 추가하지 말고 UI는 제외해.'))
        self.assertTrue(authorizes_image_request('OpenAI 이미지를 생성해줘. 글자는 넣지 마.'))

    def test_status_is_limited_to_the_original_session(self):
        with tempfile.TemporaryDirectory() as root:
            job = Path(root) / '2026-12-15_12-00-00-12345678'
            job.mkdir()
            (job / 'request.json').write_text(json.dumps({'context': {'session_id': 'a'}}))
            (job / 'openai-image-request.json').write_text(json.dumps({'status': 'submitted'}))
            self.assertEqual(session_image_status(job.name, 'a', root)['status'], 'submitted')
            with self.assertRaises(ValueError):
                session_image_status(job.name, 'b', root)

    def test_edit_sends_only_user_specified_workspace_png(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            job = root / '2026-12-15_12-00-00-12345678'
            job.mkdir()
            reference = root / 'reference.png'
            Image.new('RGB', (2, 2)).save(reference, format='PNG')
            png = reference.read_bytes()
            body = json.dumps({'data': [{'b64_json': base64.b64encode(png).decode()}]}).encode()
            calls = []
            def opener(request, timeout):
                calls.append(request)
                return io.BytesIO(body)
            payload = {'prompt': 'make blue', 'reference_path': 'reference.png'}
            with patch('workflow.domains.hermes_agent.openai_image.read_api_key', return_value='sk-test'):
                with self.assertRaises(ValueError):
                    generate_image(job, 'unused', payload, opener=opener, workspace=root, user_prompt='edit image')
                result = generate_image(job, 'unused', payload, opener=opener, workspace=root, user_prompt='edit reference.png')
            self.assertEqual(result['status'], 'completed')
            self.assertTrue(calls[0].full_url.endswith('/images/edits'))
            self.assertIn(png, calls[0].data)

    def test_capture_reference_requires_explicit_receipt_and_is_sent_to_edits(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            job = root / '2026-12-15_12-00-00-12345678'
            job.mkdir()
            buffer = io.BytesIO()
            Image.new('RGBA', (2, 2), (1, 2, 3, 255)).save(buffer, format='PNG')
            png = buffer.getvalue()
            response = json.dumps({'data': [{'b64_json': base64.b64encode(png).decode()}]}).encode()
            calls = []
            def opener(request, timeout):
                calls.append(request)
                return io.BytesIO(response)
            capture = {'bytes': png, 'job_id': 'capture-job', 'settings': {'map': 'meadow'}}
            payload = {'prompt': 'render meadow', 'capture_request_id': 'req_1234'}
            with patch('workflow.domains.hermes_agent.openai_image.read_api_key', return_value='sk-test'), patch('workflow.domains.hermes_agent.capture_reference.read_map_capture_reference', return_value=capture):
                with self.assertRaises(ValueError):
                    generate_image(job, 'unused', payload, opener=opener, workspace=root, user_prompt='edit meadow')
                result = generate_image(job, 'unused', payload, opener=opener, workspace=root, user_prompt='edit req_1234')
            self.assertEqual(result['status'], 'completed')
            self.assertTrue(calls[0].full_url.endswith('/images/edits'))
            self.assertIn(png, calls[0].data)
            receipt = json.loads((job / 'openai-image-request.json').read_text())
            self.assertEqual(receipt['capture_request_id'], 'req_1234')
            self.assertEqual(receipt['capture_settings']['map'], 'meadow')

    def test_repository_relative_reference_in_multi_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / '2026-12-15_12-00-00-12345678'
            job.mkdir()
            reference = root / 'slime-workflow' / 'reference-input' / 'map.png'
            reference.parent.mkdir(parents=True)
            Image.new('RGB', (2, 2)).save(reference)
            png = reference.read_bytes()
            response = json.dumps({'data': [{'b64_json': base64.b64encode(png).decode()}]}).encode()
            calls = []
            def opener(request, timeout):
                calls.append(request)
                return io.BytesIO(response)
            payload = {'prompt': 'meadow', 'reference_path': 'reference-input/map.png'}
            with patch('workflow.domains.hermes_agent.openai_image.read_api_key', return_value='sk-test'):
                result = generate_image(job, 'unused', payload, opener=opener, workspace=root, user_prompt='edit reference-input/map.png')
            self.assertEqual(result['status'], 'completed')
            self.assertIn(png, calls[0].data)
            self.assertEqual(json.loads((job / 'openai-image-request.json').read_text())['reference_path'], 'reference-input/map.png')

    def test_missing_reference_reports_cause_before_api_submission(self):
        from workflow.domains.hermes_agent.management_bridge import handle_hermes_observer_connection
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / '2026-12-15_12-00-00-12345678'
            job.mkdir()
            client, server = socket.socketpair()
            context = (job, 'unused', root, 'edit missing.png')
            thread = threading.Thread(target=handle_hermes_observer_connection, args=(server, None, context))
            thread.start()
            with client:
                client.sendall(b'openai-image {"prompt":"edit","reference_path":"missing.png"}\n')
                response = json.loads(client.recv(4096))
            thread.join()
            self.assertIn('찾을 수 없습니다', response['error'])
            self.assertFalse((job / 'openai-image-request.json').exists())

    def test_bridge_rejects_image_when_turn_was_not_authorized(self):
        from workflow.domains.hermes_agent.management_bridge import handle_hermes_observer_connection
        client, server = socket.socketpair()
        thread = threading.Thread(target=handle_hermes_observer_connection, args=(server,))
        thread.start()
        with client:
            client.sendall(b'openai-image {"prompt":"test"}\n')
            response = json.loads(client.recv(4096))
        thread.join()
        self.assertIn('error', response)

    def test_one_request_is_saved_and_duplicate_does_not_call_api(self):
        with tempfile.TemporaryDirectory() as root:
            job = Path(root) / '2026-12-15_12-00-00-12345678'
            job.mkdir()
            png = io.BytesIO()
            Image.new('RGB', (2, 2)).save(png, format='PNG')
            body = json.dumps({'data': [{'b64_json': base64.b64encode(png.getvalue()).decode()}], 'usage': {'total_tokens': 2}}).encode()
            calls = []
            def opener(request, timeout):
                calls.append(json.loads(request.data))
                return io.BytesIO(body)
            with patch('workflow.domains.hermes_agent.openai_image.read_api_key', return_value='sk-test'):
                first = generate_image(job, 'unused', {'prompt': 'a blue square'}, opener=opener)
                second = generate_image(job, 'unused', {'prompt': 'a blue square'}, opener=opener)
                with self.assertRaises(ValueError):
                    generate_image(job, 'unused', {'prompt': 'a red square'}, opener=opener)
            self.assertEqual(first, second)
            self.assertEqual(first['status'], 'completed')
            self.assertNotIn('error', first)
            self.assertTrue(first['image'].endswith('/' + job.name))
            self.assertEqual(len(calls), 1)
            self.assertEqual((job / 'openai-image.png').read_bytes(), png.getvalue())

    def test_uncertain_response_is_not_sent_again(self):
        with tempfile.TemporaryDirectory() as root:
            job = Path(root) / '2026-12-15_12-00-00-12345678'
            job.mkdir()
            calls = []
            def fail(request, timeout):
                calls.append(1)
                raise TimeoutError()
            with patch('workflow.domains.hermes_agent.openai_image.read_api_key', return_value='sk-test'):
                self.assertEqual(generate_image(job, 'unused', {'prompt': 'test'}, opener=fail)['status'], 'unknown')
                self.assertEqual(generate_image(job, 'unused', {'prompt': 'test'}, opener=fail)['status'], 'unknown')
            self.assertEqual(len(calls), 1)


if __name__ == '__main__':
    unittest.main()
