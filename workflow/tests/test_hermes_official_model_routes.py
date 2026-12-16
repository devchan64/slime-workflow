"""설치된 공식 Hermes의 공급자 선택과 자격 증명 범위를 검증한다."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class OfficialModelRouteTests(unittest.TestCase):
    def test_local_endpoint_and_explicit_openai_do_not_share_credentials(self):
        home = Path.home()
        source = home / '.hermes/hermes-agent'
        try:
            revision = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'],
                                      capture_output=True, text=True, check=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            self.skipTest('공식 Hermes 소스를 확인할 수 없습니다.')
        if revision != '3158e0779add50282a6fa69e16e4eb2a26a9a623':
            self.skipTest('검증 대상 공식 Hermes 리비전이 아닙니다.')
        pythons = list((home / '.hermes/installs').glob('*/environments/*/venv/bin/python'))
        if len(pythons) != 1:
            self.skipTest('공식 Hermes Python 환경이 유일하지 않습니다.')
        code = '''import sys
sys.path.insert(0,sys.argv[1])
from hermes_cli.runtime_provider import resolve_runtime_provider
r=resolve_runtime_provider(requested=sys.argv[2],target_model=sys.argv[3])
assert r.get('base_url')==sys.argv[4]
assert (r.get('api_key')=='sk-test-placeholder') == (sys.argv[2]=='openai')
'''
        scenarios = [
            ('model:\n  default: hermes-local\n  provider: custom\n  base_url: http://127.0.0.1:0/v1\n',
             'custom', 'hermes-local', 'http://127.0.0.1:0/v1'),
            ('model:\n  default: hermes-local\n  provider: custom\n  base_url: http://127.0.0.1:0/v1\n',
             'openai', 'gpt-6.2-sol', 'https://api.openai.com/v1'),
        ]
        for config, provider, model, expected in scenarios:
            with self.subTest(provider=provider), tempfile.TemporaryDirectory(prefix='hermes-route-test-') as directory:
                Path(directory, 'config.yaml').write_text(config)
                env = {'PATH': os.environ.get('PATH', ''), 'HOME': directory, 'HERMES_HOME': directory,
                       'OPENAI_API_KEY': 'sk-test-placeholder', 'PYTHONDONTWRITEBYTECODE': '1'}
                result = subprocess.run([str(pythons[0]), '-B', '-c', code, str(source), provider, model, expected],
                                        env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr[-1000:])
