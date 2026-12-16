import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from workflow.domains.hermes_agent.official_context_snapshot import (
    build_official_import_params, context_snapshot_digest, prepare_context_snapshot, verify_official_import_result,
)


class OfficialContextSnapshotTests(unittest.TestCase):
    def test_import_result_refuses_collision_and_mismatched_receipts(self):
        sid = 'slime-history-' + 'a' * 64
        result = {'session_id':sid, 'operation':'import', 'ok':True, 'revision':1, 'execution_generation':0,
                  'imported':1, 'skipped':0, 'detached':0, 'imported_ids':[sid], 'skipped_ids':[], 'errors':[]}
        self.assertEqual(verify_official_import_result(result, expected_session_id=sid)['revision'], 1)
        for changes in ({'skipped':1}, {'imported_ids':[]}, {'session_id':'other'}, {'revision':True},
                        {'detached':1}, {'errors':['error']}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                verify_official_import_result({**result, **changes}, expected_session_id=sid)

    def test_import_params_bind_context_and_request_identity(self):
        snapshot = prepare_context_snapshot({'messages': [{'role':'user', 'text':'질문', 'job_id':'job1'}]},
                                            lambda _: {'status':{'status':'completed'}, 'final_response':'답변'})
        digest = context_snapshot_digest(snapshot)
        params = build_official_import_params('a' * 32, 'request_123', snapshot, expected_snapshot_sha256=digest,
                                              workspace=Path.cwd())
        self.assertEqual(params['payload']['sessions'][0]['messages'], snapshot['messages'])
        self.assertEqual(params['session_id'], params['payload']['sessions'][0]['id'])
        self.assertNotEqual(params['session_id'], build_official_import_params('a' * 32, 'request_456', snapshot,
                                                                                expected_snapshot_sha256=digest,
                                                                                workspace=Path.cwd())['session_id'])
        with self.assertRaises(ValueError):
            build_official_import_params('a' * 32, 'request_123', snapshot, expected_snapshot_sha256=digest,
                                         workspace='relative/path')
        snapshot['messages'][0]['content'] = '변경'
        with self.assertRaises(ValueError):
            build_official_import_params('a' * 32, 'request_123', snapshot, expected_snapshot_sha256=digest,
                                         workspace=Path.cwd())

    def test_preserves_completed_text_and_notice_without_checkpoint_compression(self):
        session = {'messages': [{'role': 'user', 'text': '질문', 'job_id': 'job1'},
                                {'role': 'assistant', 'text': '알림', 'result_notice': True}],
                   'context_checkpoint': {'messages': [{'role': 'system', 'content': '요약'}]}}
        snapshot = prepare_context_snapshot(session, lambda _: {'status': {'status': 'completed'}, 'final_response': '답변'})
        self.assertEqual(snapshot['messages'], [{'role': 'user', 'content': '질문'},
                                                 {'role': 'assistant', 'content': '답변'},
                                                 {'role': 'assistant', 'content': '알림'}])
        other = prepare_context_snapshot(session, lambda _: {'status': {'status': 'completed'}, 'final_response': '변경'})
        self.assertNotEqual(snapshot['context_sha256'], other['context_sha256'])
        self.assertNotEqual(snapshot['jobs'][0]['response_sha256'], other['jobs'][0]['response_sha256'])

    def test_rejects_pending_ambiguous_and_unrepresented_inputs(self):
        base = {'messages': [{'role': 'user', 'text': '질문', 'job_id': 'job1'}]}
        done = lambda _: {'status': {'status': 'completed'}, 'final_response': '답변'}
        for queue in ([{'state': 'queued'}], [{'state': 'unknown'}], [{'state': 'dispatched', 'job_id': 'other'}]):
            with self.subTest(queue=queue), self.assertRaises(ValueError):
                prepare_context_snapshot({**base, 'chat_queue': queue}, done)
        for job in ({'status': {'status': 'running'}}, {'status': {'status': 'completed'}, 'final_response': ''},
                    {'status': {'status': 'completed'}, 'final_response': '답변', 'final_response_truncated': True}):
            with self.subTest(job=job), self.assertRaises(ValueError):
                prepare_context_snapshot(base, lambda _: job)
        with self.assertRaises(ValueError):
            prepare_context_snapshot({'messages': [{'role': 'user', 'text': '폼', 'form_id': 'x'}]}, done)
        with self.assertRaises(ValueError):
            prepare_context_snapshot({**base, 'context_operation': {'job_id': 'context-job'}},
                                     lambda _: {'status': {'status': 'running'}})

    def test_failed_or_cancelled_work_is_not_claimed_successful(self):
        session = {'messages': [{'role': 'user', 'text': '질문', 'job_id': 'job1', 'request_id': 'req'}],
                   'chat_queue': [{'state': 'dispatched', 'job_id': 'job1', 'request_id': 'req'}]}
        snapshot = prepare_context_snapshot(session, lambda _: {'status': {'status': 'failed'}, 'final_response': None})
        self.assertEqual(snapshot['messages'][1]['content'], '[최종 응답 없음: failed]')
        self.assertEqual(snapshot['jobs'][0]['status'], 'failed')

    def test_installed_official_import_is_durable_and_does_not_replace_existing_history(self):
        home = Path.home()
        source = home / '.hermes/hermes-agent'
        pythons = list((home / '.hermes/installs').glob('*/environments/*/venv/bin/python'))
        try:
            revision = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'],
                                      check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            self.skipTest('공식 Hermes 설치를 확인할 수 없습니다.')
        if revision != '3158e0779add50282a6fa69e16e4eb2a26a9a623' or len(pythons) != 1:
            self.skipTest('검증 대상 공식 Hermes 환경이 유일하지 않습니다.')
        program = r'''
import asyncio
from pathlib import Path
from types import SimpleNamespace
from gateway.session_authority import SessionAuthority
from gateway.session_contract import SessionActor, SessionRef
from gateway.session_mutations import mutate_session
from persistence_assembly import open_persistence, profile_scope

async def main():
    home = Path.cwd()
    db = open_persistence(profile_scope(home=home))
    try:
        epoch = db.runtime.begin_epoch(instance_id='isolated-import-test')
        authority = SessionAuthority(SimpleNamespace(_draining=False), profile_id='p',
                                     instance_id='isolated-import-test', epoch=epoch, persistence=db)
        actor = SessionActor('owner', 'p', frozenset({'session:read', 'session:control', 'session:create'}), 'owner')
        ref = SessionRef('p', 'slime-history-test')
        params = {'session_id': ref.session_id, 'request_id':'first-import', 'expected_revision':0,
                  'operation':'import', 'payload':{'sessions':[{'id':ref.session_id, 'source':'cli',
                  'messages':[{'role':'user','content':'질문'}, {'role':'assistant','content':'답변'}]}]}}
        first = await mutate_session(authority, actor, ref, params)
        assert first['imported'] == 1 and first['skipped'] == 0, first
        replay = await mutate_session(authority, actor, ref, params)
        assert replay['imported'] == 1, replay
        collision = {**params, 'request_id':'different-import',
                     'expected_revision':db.sessions.get(ref.session_id).runtime_revision,
                     'payload':{'sessions':[{'id':ref.session_id, 'source':'cli',
                     'messages':[{'role':'user','content':'덮어쓰기'}]}]}}
        skipped = await mutate_session(authority, actor, ref, collision)
        assert skipped['imported'] == 0 and skipped['skipped'] == 1, skipped
        rows = db.messages.read_conversation(ref.session_id)
        assert [(x.role, x.content) for x in rows] == [('user','질문'),('assistant','답변')]
    finally:
        db.close()
    db = open_persistence(profile_scope(home=home))
    try:
        rows = db.messages.read_conversation('slime-history-test')
        assert [(x.role, x.content) for x in rows] == [('user','질문'),('assistant','답변')]
    finally:
        db.close()
asyncio.run(main())
'''
        with tempfile.TemporaryDirectory(prefix='slime-official-import-') as directory:
            env = dict(os.environ, HOME=directory, HERMES_HOME=directory,
                       PYTHONPATH=str(source), PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([str(pythons[0]), '-c', program], cwd=directory, env=env,
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])

    def test_installed_official_imported_cli_history_can_resume(self):
        home = Path.home()
        source = home / '.hermes/hermes-agent'
        pythons = list((home / '.hermes/installs').glob('*/environments/*/venv/bin/python'))
        try:
            revision = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'],
                                      check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            self.skipTest('공식 Hermes 설치를 확인할 수 없습니다.')
        if revision != '3158e0779add50282a6fa69e16e4eb2a26a9a623' or len(pythons) != 1:
            self.skipTest('검증 대상 공식 Hermes 환경이 유일하지 않습니다.')
        program = r'''
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from gateway import run
from gateway.config import GatewayConfig
from gateway.owner_identity import host_owner_subject
from gateway.session import SessionStore
from gateway.session_authority import initialize_session_authority
from gateway.session_controls import AuthorityConnection
from gateway.session_policy import policy_for_source
import sys
sys.path.insert(0, sys.argv[1])
from workflow.domains.hermes_agent.official_context_snapshot import (
    build_official_import_params, context_snapshot_digest, prepare_context_snapshot, verify_official_import_result)

async def main():
    home = Path.cwd()
    workspace = home / 'isolated-workspace'
    workspace.mkdir()
    store = SessionStore(home / 'sessions', GatewayConfig())
    runner = SimpleNamespace(session_store=store, _session_db=store.persistence, adapters={}, _draining=False,
        _cached_agent_for=lambda route: None, _restored_source=lambda entry: entry.origin,
        _delivery_adapter_for=lambda source: None)
    runner._adapter_for_source = lambda source: runner.adapters.get(source.platform)
    with patch.object(run, '_load_gateway_config', return_value={'platform_toolsets': {'cli': []},
            'model': {'default':'hermes-local', 'provider':'custom', 'base_url':'http://127.0.0.1:12345/v1'}}):
        authority = await initialize_session_authority(runner, profile_id=str(home), instance_id='i')
        conn = AuthorityConnection(authority, object(), {'provider':'local', 'user_id':host_owner_subject(),
            'profile_id':str(home), 'instance_id':'i', 'capabilities':['session:create','session:read',
            'session:submit','session:control','session:approve','session:respond']})
        snapshot = prepare_context_snapshot({'messages':[{'role':'user', 'text':'질문', 'job_id':'job1'}]},
            lambda _: {'status':{'status':'completed'}, 'final_response':'답변'})
        params = build_official_import_params('a' * 32, 'request_123', snapshot,
                                              expected_snapshot_sha256=context_snapshot_digest(snapshot),
                                              workspace=workspace)
        sid = params['session_id']
        imported = await conn.dispatch({'id':1, 'method':'session.mutate', 'params':params})
        assert verify_official_import_result(imported.get('result'), expected_session_id=sid)['session_id'] == sid
        repeated = await conn.dispatch({'id':3, 'method':'session.mutate', 'params':params})
        assert verify_official_import_result(repeated.get('result'), expected_session_id=sid)['session_id'] == sid
        resumed = await conn.dispatch({'id':2, 'method':'session.resume', 'params':{'session_id':sid}})
        assert resumed.get('result', {}).get('session_id') == sid, resumed
        assert [m['content'] for m in resumed['result']['messages']] == ['질문', '답변'], resumed
        policy = policy_for_source(runner, authority.sessions[sid].source)
        assert policy is not None and Path(policy.cwd).is_dir()
        assert policy.cwd == str(workspace), (policy.cwd, workspace)
        assert policy.model == 'hermes-local'
        # 공식 접수 로직은 사용하되 실행 스케줄을 막아 모델·GPU 작업을 시작하지 않는다.
        with patch.object(authority, '_schedule_admitted', lambda *args: None):
            submit = {'session_id':sid, 'submission_id':'retry-test', 'text':'같은 요청'}
            first = await conn.dispatch({'id':4, 'method':'prompt.submit', 'params':submit})
            retry = await conn.dispatch({'id':5, 'method':'prompt.submit', 'params':submit})
            assert first.get('result', {}).get('admission_id'), first
            assert retry.get('result', {}).get('admission_id') == first['result']['admission_id'], retry
            changed = await conn.dispatch({'id':6, 'method':'prompt.submit',
                                           'params':{**submit, 'text':'변경된 요청'}})
            assert changed.get('error', {}).get('data', {}).get('reason') == 'admission_conflict', changed
    store.persistence.close()
asyncio.run(main())
'''
        with tempfile.TemporaryDirectory(prefix='slime-official-resume-') as directory:
            env = dict(os.environ, HOME=directory, HERMES_HOME=directory,
                       PYTHONPATH=os.pathsep.join((str(source), str(Path(__file__).resolve().parents[2]))),
                       PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([str(pythons[0]), '-c', program, str(Path(__file__).resolve().parents[2])], cwd=directory, env=env,
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
