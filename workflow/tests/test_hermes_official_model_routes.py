"""설치된 공식 Hermes의 공급자 선택과 자격 증명 범위를 검증한다."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from workflow.tests.official_runtime import official_runtime


class OfficialModelRouteTests(unittest.TestCase):
    def test_local_endpoint_and_explicit_openai_do_not_share_credentials(self):
        source, python = official_runtime()
        code = """import sys
sys.path.insert(0,sys.argv[1])
from hermes_cli.config import load_env, load_config
from agent.secret_scope import set_secret_scope
from hermes_cli.runtime_provider import resolve_runtime_provider
set_secret_scope(load_env())
default = load_config()['model']['default']
assert default == 'qwen3.8-27b-local'
for provider, model in [('custom', default), ('openai', 'gpt-6.2-sol'), ('custom', default), ('custom', 'hermes-local')]:
    local = provider == 'custom'
    r=resolve_runtime_provider(requested=provider, target_model=model)
    assert r.get('base_url') == ('http://127.0.0.1:8771/hermes-local/v1' if local else 'https://api.openai.com/v1')
    assert r.get('api_key') == ('a'*64 if local else 'sk-test-placeholder')
"""
        example = Path(__file__).resolve().parents[1] / 'domains/hermes_agent/official_defaults/config.example.yaml'
        with tempfile.TemporaryDirectory(prefix='hermes-route-test-') as directory:
            Path(directory, 'config.yaml').write_bytes(example.read_bytes())
            Path(directory, '.env').write_text('OPENAI_API_KEY=sk-test-placeholder\nSLIME_QWEN_API_KEY=' + 'a'*64 + '\n')
            env = {'PATH': os.environ.get('PATH', ''), 'HOME': directory, 'HERMES_HOME': directory}
            result = subprocess.run([str(python), '-I', '-B', '-c', code, str(source)],
                                    env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr[-1000:])
