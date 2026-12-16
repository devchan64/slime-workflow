"""요청에 고정된 OpenAI 모델만 실제 API 모델로 전달한다."""
import json
import tempfile
import unittest
from pathlib import Path
from workflow.common.hermes_model_routing import OPENAI_MODELS, saved_model_profile
from workflow.domains.hermes_agent.openai_bridge import prepare_chat_request, open_chat, read_api_key


class OpenAIModelSelectionTests(unittest.TestCase):
    def test_chat_key_matches_runtime_without_fallback(self):
        from unittest.mock import patch
        from workflow.domains.hermes_agent.openai_bridge import chat_key_path
        root = Path('/workflow')
        with patch.dict('os.environ', {'HOME': '/owner'}, clear=True):
            self.assertEqual(chat_key_path(root), Path('/owner/.hermes/.env'))
        with patch.dict('os.environ', {'SLIME_HERMES_RUNTIME': 'legacy'}):
            self.assertEqual(chat_key_path(root), root / '.env')
        with patch.dict('os.environ', {'SLIME_HERMES_RUNTIME': 'unknown'}):
            with self.assertRaises(ValueError):
                chat_key_path(root)

    def test_env_key_requires_private_file_and_unambiguous_value(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            path.write_text('SLIME_HERMES_WORKSPACE=~/ws_slime\nOPENAI_API_KEY="sk-test"\n')
            path.chmod(0o600)
            self.assertEqual(read_api_key(path), 'sk-test')
            path.write_text('OPENAI_API_KEY=sk-test\nOPENAI_API_KEY=sk-other\n')
            with self.assertRaisesRegex(ValueError, '중복'):
                read_api_key(path)
            path.write_text('OPENAI_API_KEY=sk-test\n')
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                read_api_key(path)
            link = Path(directory) / 'link'
            link.symlink_to(path)
            with self.assertRaises(OSError):
                read_api_key(link)

    def test_selected_profile_controls_request_model(self):
        for profile, model in OPENAI_MODELS.items():
            with self.subTest(profile=profile):
                self.assertEqual(saved_model_profile({'model_profile': profile}), profile)
                payload = json.loads(prepare_chat_request(b'{"model":"hermes-local","messages":[],"reasoning_effort":"low"}', model))
                self.assertEqual(payload['model'], model)
                if model == 'gpt-6.2-sol':
                    self.assertEqual(payload['reasoning_effort'], 'low')
                else:
                    self.assertNotIn('reasoning_effort', payload)

    def test_unapproved_model_is_rejected(self):
        with self.assertRaises(ValueError):
            prepare_chat_request(b'{"messages":[]}', 'unknown')
        with self.assertRaises(ValueError):
            saved_model_profile({'model_profile': 'openai-unknown'})

    def test_sol_responses_bind_model_and_valid_reasoning(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'key'
            path.write_text('OPENAI_API_KEY=sk-test\n')
            path.chmod(0o600)
            requests = []
            def opener(request, timeout):
                requests.append(request)
                return object()
            open_chat(b'{"model":"other","input":"hello"}', path, model='gpt-6.2-sol', responses=True, opener=opener)
            record = json.loads(requests[0].data)
            self.assertEqual(record['model'], 'gpt-6.2-sol')
            self.assertEqual(record['reasoning']['effort'], 'low')
            self.assertEqual(requests[0].full_url, 'https://api.openai.com/v1/responses')
            with self.assertRaises(ValueError):
                open_chat(b'{"input":"hello","reasoning":{"effort":"none"}}', path, model='gpt-6.2-sol', responses=True, opener=opener)

    def test_sol_chat_summary_uses_completion_token_limit(self):
        record = json.loads(prepare_chat_request(b'{"messages":[],"max_tokens":128}', 'gpt-6.2-sol'))
        self.assertNotIn('max_tokens', record)
        self.assertEqual(record['max_completion_tokens'], 128)
