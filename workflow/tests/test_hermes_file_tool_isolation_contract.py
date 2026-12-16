"""고정 Hermes 파일 도구의 호스트 접근 경계를 문서화한다."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class HermesFileToolIsolationContractTests(unittest.TestCase):
    def test_file_version_reads_host_file_without_terminal_backend(self):
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        python = runtime / '.venv/bin/python'
        if not python.is_file():
            self.skipTest('고정 Hermes 실행 환경이 없습니다.')
        program = '''from tools.file_tools_read_tracking import _file_version
import sys
version = _file_version(sys.argv[1])
assert version is not None and version[-1].hex() == sys.argv[2]
'''
        with tempfile.TemporaryDirectory(prefix='hermes-file-contract-') as directory:
            path = Path(directory) / 'fixture.txt'
            content = b'isolated contract fixture\n'
            path.write_bytes(content)
            env = dict(os.environ, HOME=directory, HERMES_HOME=str(Path(directory) / 'hermes'),
                       PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([str(python), '-c', program, str(path), hashlib.sha256(content).hexdigest()],
                                    cwd=runtime, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
