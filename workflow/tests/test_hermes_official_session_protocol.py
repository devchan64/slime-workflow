import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from workflow.domains.hermes_agent import official_session_protocol as protocol
from workflow.domains.hermes_agent.official_gateway_connection import _require_committed_environment


class OfficialSessionProtocolTests(unittest.TestCase):
    def test_only_the_committed_python_environment_is_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            active, old = Path(directory) / 'active', Path(directory) / 'old'
            active.mkdir()
            old.mkdir()
            _require_committed_environment(active, active)
            for candidate in (old, None):
                with self.subTest(committed=candidate), self.assertRaises(ValueError):
                    _require_committed_environment(active, candidate)

    def test_request_identity_is_stable_and_scoped(self):
        session, request = 'a' * 32, 'request_123'
        official = 'local-' + 'b' * 64
        create = protocol.create_params(session, request)
        first = protocol.submit_params(session, request, official, '첫 문장')
        second = protocol.submit_params(session, request, official, '수정한 문장')
        self.assertNotEqual(create['request_id'], first['submission_id'])
        self.assertEqual(first['submission_id'], second['submission_id'])
        self.assertNotEqual(first['submission_id'], protocol.submit_params(session, 'request_456', official, '첫 문장')['submission_id'])
        with self.assertRaises(ValueError):
            protocol.submit_params(session, request, 'deadbeef', '첫 문장')

    def test_receipt_preserves_unknown_and_rejects_other_sessions(self):
        official = 'local-' + 'b' * 64
        row = {'admission_id': 'receipt', 'ref': {'profile_id': 'default', 'session_id': official},
               'sequence': 1, 'status': 'unknown', 'outcome': None, 'authority_epoch': 2, 'execution_generation': 3}
        receipt = protocol.parse_receipt(row, expected_profile='default', expected_session=official)
        self.assertEqual(receipt.status, 'unknown')
        with self.assertRaises(ValueError):
            protocol.parse_receipt(row, expected_profile='default', expected_session='local-' + 'c' * 64)
        with self.assertRaises(ValueError):
            protocol.parse_receipt({**row, 'sequence': True}, expected_profile='default', expected_session=official)

    def test_qwen_route_is_loopback_and_session_scoped(self):
        creds = {'provider': 'custom', 'model': 'hermes-local', 'base_url': 'http://127.0.0.1:12345/v1', 'api_key': 'a' * 64}
        self.assertEqual(protocol.create_qwen_params('a' * 32, 'request_123', creds)['base_url'], creds['base_url'])
        for bad_url in ('http://127.0.0.1:0/v1', 'http://example.com:1234/v1',
                        'http://127.0.0.1:1234/v1?x=1', 'http://user@127.0.0.1:1234/v1'):
            with self.subTest(url=bad_url), self.assertRaises(ValueError):
                protocol.create_qwen_params('a' * 32, 'request_123', {**creds, 'base_url': bad_url})

    def test_installed_official_gateway_accepts_wire_shapes(self):
        home = Path.home()
        source = home / '.hermes/hermes-agent'
        try:
            revision = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'], capture_output=True,
                                      text=True, check=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            self.skipTest('공식 Hermes 소스를 확인할 수 없습니다.')
        if revision != '3158e0779add50282a6fa69e16e4eb2a26a9a623':
            self.skipTest('검증 대상 공식 Hermes 리비전이 아닙니다.')
        pythons = list((home / '.hermes/installs').glob('*/environments/*/venv/bin/python'))
        if len(pythons) != 1:
            self.skipTest('공식 Hermes Python 환경이 유일하지 않습니다.')
        code = '''import json, sys
from dataclasses import asdict
sys.path[:0] = [sys.argv[1], sys.argv[2]]
from gateway.session_policy import CREATE_FIELDS, SURFACES
from pm.environments import committed_venv_under
from pathlib import Path
assert committed_venv_under(Path(sys.argv[1]), Path(sys.argv[1]).parent) == Path(sys.prefix).resolve()
from gateway.session_controls import AuthorityConnection
from gateway.session_contract import SessionRef, AdmissionReceipt
from persistence.authority.bindings import local_session_id
from persistence import AuthorityRefusal
from tui_gateway.contracts.canonical import PromptReceiptParams, PromptReceiptResult
from workflow.domains.hermes_agent import official_session_protocol as p
create=p.create_params("a"*32,"request_123")
assert set(create) <= CREATE_FIELDS and create["source"] in SURFACES
qwen=p.create_qwen_params("a"*32,"request_123",{"provider":"custom","model":"hermes-local","base_url":"http://127.0.0.1:12345/v1","api_key":"a"*64})
assert set(qwen) <= CREATE_FIELDS
assert p.local_session_id("default", "owner", "a"*32, "request_123") == local_session_id("default", "owner", create["request_id"])
assert "idempotency_key" not in CREATE_FIELDS
sid="local-"+"b"*64
params=p.submit_params("a"*32,"request_123",sid,"test")
conn=AuthorityConnection.__new__(AuthorityConnection)
conn.subscriptions={sid:object()}; conn.transport=object()
submission=conn.submission(SessionRef("default",sid),params,use_staged_images=False)
assert submission.request_id==params["submission_id"] and submission.payload["text"]=="test"
try:
    conn.submission(SessionRef("default",sid),{"session_id":sid,"text":"test"},use_staged_images=False)
    raise AssertionError("기존 제출 형식이 잘못 허용됨")
except AuthorityRefusal:
    pass
raw=asdict(AdmissionReceipt("receipt",SessionRef("default",sid),1,"queued",None,1,None))
assert p.parse_receipt(raw,expected_profile="default",expected_session=sid).status=="queued"
PromptReceiptParams.model_validate({"session_id":sid,"admission_id":"receipt","include_result":True})
terminal={**raw,"status":"terminal","outcome":"completed","result":{"final_response":"answer","messages":[]}}
PromptReceiptResult.model_validate(terminal)
assert p.parse_receipt(terminal,expected_profile="default",expected_session=sid).outcome=="completed"
'''
        with tempfile.TemporaryDirectory(prefix='hermes-wire-test-') as directory:
            env = {**os.environ, 'HOME': directory, 'HERMES_HOME': directory, 'PYTHONDONTWRITEBYTECODE': '1'}
            workspace = Path(__file__).resolve().parents[2]
            result = subprocess.run([str(pythons[0]), '-B', '-c', code, str(source), str(workspace)],
                                    env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr[-1800:])
