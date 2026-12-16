import asyncio
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from workflow.domains.hermes_agent.official_qwen_session import OfficialQwenSessionCoordinator
from workflow.domains.hermes_agent.official_session_protocol import local_session_id
from workflow.domains.hermes_agent.session_store import HermesSessionStore
from workflow.domains.hermes_agent.official_gateway_connection import VerifiedOfficialGateway


class OfficialQwenSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_environment_change_during_identity_check_is_rejected(self):
        checks = []
        def verify_install():
            checks.append('checked')
            if len(checks) == 2:
                raise ValueError('환경 변경')
        class Client:
            async def rpc(self, method, **params):
                if method == 'ping': return {'pong': True}
                return {'profile_id':'default', 'instance_id':'instance', 'authority_epoch':1,
                        'capabilities':['durable-admission-v1']}
        gateway = VerifiedOfficialGateway(Client(), SimpleNamespace(profile_id='default', instance_id='instance',
                                          authority_epoch=1), verify_install=verify_install)
        with self.assertRaisesRegex(ValueError, '환경 변경'):
            await gateway.verify_current()
        self.assertEqual(len(checks), 2)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = HermesSessionStore(Path(self.tmp.name))
        self.sid, self.rid = 'a' * 32, 'request-123'
        self.store.create_session_record(self.sid)
        self.coordinator = OfficialQwenSessionCoordinator()
        def cleanup():
            for listener in self.coordinator._listeners.values():
                listener.close(timeout=3)
        self.addCleanup(cleanup)
        self.ready = patch('workflow.domains.hermes_agent.official_qwen_session.inspect_resident', return_value={'state':'ready'})
        self.ready.start()
        self.addCleanup(self.ready.stop)

    async def run_create(self, rpc):
        return await self.coordinator.create(self.store, self.sid, self.rid, gateway=self.gateway(rpc),
                                             resident_id='resident_123', read_job=lambda _: None)

    def gateway(self, rpc):
        class Client:
            async def rpc(self, method, **params):
                if method == 'ping': return {'pong': True}
                if method == 'runtime.describe':
                    return {'profile_id':'default', 'instance_id':'instance', 'authority_epoch':1,
                            'capabilities':['durable-admission-v1']}
                return await rpc(method, **params)
        return VerifiedOfficialGateway(Client(), SimpleNamespace(profile_id='default', instance_id='instance', authority_epoch=1))

    async def test_create_binds_expected_session_and_does_not_repeat_rpc(self):
        calls = []
        async def rpc(method, **params):
            calls.append((method, params))
            expected = local_session_id('default', f'uid:{os.getuid()}', self.sid, self.rid)
            return {'session_id':expected, 'stored_session_id':expected, 'running':False,
                    'messages':[], 'pending':[], 'prompts':[], 'open_requests':[], 'subscription_id':'sub'}
        result = await self.run_create(rpc)
        self.assertEqual(result['state'], 'attached')
        self.assertTrue(self.coordinator.listener_status(self.sid, self.rid)['owned'])
        self.assertEqual(calls[0][0], 'session.create')
        self.assertEqual(calls[0][1]['model'], 'hermes-local')
        self.assertNotIn('api_key', result)
        retry = await self.run_create(rpc)
        self.assertTrue(retry['duplicate'])
        self.assertEqual(retry['state'], 'reconnect_required')
        self.assertTrue(retry['listener_owned'])
        replacement = OfficialQwenSessionCoordinator()
        after_restart = await replacement.create(self.store, self.sid, self.rid, gateway=self.gateway(rpc),
                                                 resident_id='resident_123', read_job=lambda _: None)
        self.assertEqual(after_restart['state'], 'reconnect_required')
        self.assertFalse(after_restart['listener_owned'])
        self.assertEqual(len(calls), 1)

    async def test_lost_response_keeps_listener_and_never_repeats(self):
        calls = []
        async def rpc(method, **params):
            calls.append(method)
            raise OSError('connection lost')
        self.assertEqual((await self.run_create(rpc))['state'], 'unconfirmed')
        self.assertTrue(self.coordinator.listener_status(self.sid, self.rid)['owned'])
        self.assertTrue((await self.run_create(rpc))['duplicate'])
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.store.read_session_record(self.sid)['official_hermes_binding']['dispatch_state'], 'sending')

    async def test_cancelled_coroutine_keeps_listener_for_uncertain_send(self):
        async def rpc(method, **params):
            raise asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.run_create(rpc)
        self.assertTrue(self.coordinator.listener_status(self.sid, self.rid)['owned'])
        self.assertEqual(self.store.read_session_record(self.sid)['official_hermes_binding']['dispatch_state'], 'sending')

    async def test_existing_context_is_not_silently_dropped(self):
        self.store.append_session_request(self.sid, 'oldrequest1', 'old')
        self.store.attach_session_job(self.sid, 'oldrequest1', '2026-12-16_01-02-03-abcdef12')
        async def rpc(*args, **kwargs):
            self.fail('기존 대화를 빈 공식 세션으로 연결하면 안 됩니다.')
        with self.assertRaisesRegex(ValueError, '문맥'):
            await self.coordinator.create(self.store, self.sid, self.rid, gateway=self.gateway(rpc),
                                          resident_id='resident_123',
                                          read_job=lambda _: {'status':{'status':'completed'}, 'final_response':'answer'})
        self.assertFalse(self.coordinator.listener_status(self.sid, self.rid)['owned'])
        self.assertNotIn('official_hermes_binding', self.store.read_session_record(self.sid))

    async def test_failure_before_rpc_closes_listener_and_preserves_intent(self):
        async def rpc(*args, **kwargs):
            self.fail('전송 기록 실패 뒤 호출할 수 없습니다.')
        with patch.object(self.store, 'mark_official_session_sending', side_effect=OSError('sync failed')):
            with self.assertRaises(OSError):
                await self.run_create(rpc)
        self.assertFalse(self.coordinator.listener_status(self.sid, self.rid)['owned'])
        self.assertEqual(self.store.read_session_record(self.sid)['official_hermes_binding']['state'], 'pending')

    async def test_gateway_identity_change_after_create_is_unconfirmed(self):
        expected = local_session_id('default', f'uid:{os.getuid()}', self.sid, self.rid)
        class Client:
            def __init__(self): self.created = False
            async def rpc(self, method, **params):
                if method == 'ping': return {'pong':True}
                if method == 'runtime.describe':
                    return {'profile_id':'default', 'instance_id':'new' if self.created else 'instance',
                            'authority_epoch':1, 'capabilities':['durable-admission-v1']}
                self.created = True
                return {'session_id':expected, 'stored_session_id':expected, 'running':False,
                        'messages':[], 'pending':[], 'prompts':[], 'open_requests':[], 'subscription_id':'sub'}
        gateway = VerifiedOfficialGateway(Client(), SimpleNamespace(profile_id='default', instance_id='instance', authority_epoch=1))
        result = await self.coordinator.create(self.store, self.sid, self.rid, gateway=gateway,
                                               resident_id='resident_123', read_job=lambda _: None)
        self.assertEqual(result['state'], 'unconfirmed')
        self.assertEqual(self.store.read_session_record(self.sid)['official_hermes_binding']['state'], 'pending')
        self.assertTrue(self.coordinator.listener_status(self.sid, self.rid)['owned'])

    async def test_unverified_gateway_is_refused_before_recording(self):
        with self.assertRaisesRegex(ValueError, '검증된 공식 연결'):
            await self.coordinator.create(self.store, self.sid, self.rid, gateway=object(),
                                          resident_id='resident_123', read_job=lambda _: None)
        self.assertNotIn('official_hermes_binding', self.store.read_session_record(self.sid))

    async def test_prompt_is_durably_recorded_once_and_receipt_is_session_bound(self):
        expected = local_session_id('default', f'uid:{os.getuid()}', self.sid, self.rid)
        calls = []
        async def rpc(method, **params):
            calls.append((method, params))
            if method == 'session.create':
                return {'session_id':expected, 'stored_session_id':expected, 'running':False,
                        'messages':[], 'pending':[], 'prompts':[], 'open_requests':[], 'subscription_id':'sub'}
            return {'admission_id':'admission', 'ref':{'profile_id':'default','session_id':expected},
                    'sequence':1, 'status':'queued', 'outcome':None, 'authority_epoch':1, 'execution_generation':None}
        gateway = self.gateway(rpc)
        await self.coordinator.create(self.store, self.sid, self.rid, gateway=gateway,
                                      resident_id='resident_123', read_job=lambda _: None)
        result = await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '안녕', gateway=gateway)
        self.assertEqual(result, {'state':'received', 'receipt_status':'queued', 'duplicate':False})
        row = self.store.read_session_record(self.sid)['messages'][0]
        self.assertEqual((row['execution_owner'], row['text'], row['official_turn']['admission_id']), ('official', '안녕', 'admission'))
        duplicate = await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '안녕', gateway=gateway)
        self.assertTrue(duplicate['duplicate'])
        with self.assertRaises(ValueError):
            await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '다른 본문', gateway=gateway)
        self.assertEqual([m for m, _ in calls].count('prompt.submit'), 1)

    async def test_lost_prompt_response_is_not_replayed_and_blocks_next_turn(self):
        expected = local_session_id('default', f'uid:{os.getuid()}', self.sid, self.rid)
        calls = []
        async def rpc(method, **params):
            calls.append(method)
            if method == 'session.create':
                return {'session_id':expected, 'stored_session_id':expected, 'running':False,
                        'messages':[], 'pending':[], 'prompts':[], 'open_requests':[], 'subscription_id':'sub'}
            raise OSError('response lost')
        gateway = self.gateway(rpc)
        await self.coordinator.create(self.store, self.sid, self.rid, gateway=gateway,
                                      resident_id='resident_123', read_job=lambda _: None)
        self.assertEqual((await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '안녕', gateway=gateway))['state'], 'unconfirmed')
        self.assertTrue((await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '안녕', gateway=gateway))['duplicate'])
        with self.assertRaisesRegex(ValueError, '이전 공식 대화'):
            await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_67890', '다음', gateway=gateway)
        self.assertEqual(calls.count('prompt.submit'), 1)

    async def test_explicit_recovery_reuses_exact_submission_on_owned_connection(self):
        expected = local_session_id('default', f'uid:{os.getuid()}', self.sid, self.rid)
        submissions = []
        async def rpc(method, **params):
            if method == 'session.create':
                return {'session_id':expected, 'stored_session_id':expected, 'running':False,
                        'messages':[], 'pending':[], 'prompts':[], 'open_requests':[], 'subscription_id':'sub'}
            submissions.append(params)
            if len(submissions) == 1:
                raise OSError('response lost')
            return {'admission_id':'admission', 'ref':{'profile_id':'default', 'session_id':expected},
                    'sequence':1, 'status':'queued', 'outcome':None, 'authority_epoch':1, 'execution_generation':None}
        gateway = self.gateway(rpc)
        await self.coordinator.create(self.store, self.sid, self.rid, gateway=gateway,
                                      resident_id='resident_123', read_job=lambda _: None)
        first = await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '안녕', gateway=gateway)
        self.assertEqual(first['state'], 'unconfirmed')
        changed = self.store.read_session_record(self.sid)
        changed['messages'][0]['text'] = '변경된 본문'
        with patch.object(self.store, 'read_session_record', return_value=changed):
            with self.assertRaisesRegex(ValueError, '본문이 변경'):
                await self.coordinator.recover_submission(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway)
        changed['messages'][0]['execution_prompt'] = changed['messages'][0]['text']
        with patch.object(self.store, 'read_session_record', return_value=changed):
            with self.assertRaisesRegex(ValueError, '본문이 변경'):
                await self.coordinator.recover_submission(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway)
        del changed['messages'][0]['official_prompt_sha256']
        with patch.object(self.store, 'read_session_record', return_value=changed):
            with self.assertRaisesRegex(ValueError, '본문이 변경'):
                await self.coordinator.recover_submission(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway)
        self.assertEqual(len(submissions), 1)
        recovered = await self.coordinator.recover_submission(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway)
        self.assertEqual(recovered, {'state':'received', 'receipt_status':'queued'})
        self.assertEqual(submissions[0], submissions[1])
        with self.assertRaises(ValueError):
            await self.coordinator.recover_submission(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway)
        self.assertEqual(len(submissions), 2)

    async def test_withdrawn_request_id_never_reaches_official_gateway(self):
        self.store.withdraw_unsubmitted_request(self.sid, 'turn_12345')
        expected = local_session_id('default', f'uid:{os.getuid()}', self.sid, self.rid)
        calls = []
        async def rpc(method, **params):
            calls.append(method)
            return {'session_id':expected, 'stored_session_id':expected, 'running':False,
                    'messages':[], 'pending':[], 'prompts':[], 'open_requests':[], 'subscription_id':'sub'}
        gateway = self.gateway(rpc)
        await self.coordinator.create(self.store, self.sid, self.rid, gateway=gateway,
                                      resident_id='resident_123', read_job=lambda _: None)
        with self.assertRaisesRegex(ValueError, '철회'):
            await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '안녕', gateway=gateway)
        self.assertNotIn('prompt.submit', calls)

    async def test_terminal_receipt_records_answer_once_without_claiming_cleanup(self):
        expected = local_session_id('default', f'uid:{os.getuid()}', self.sid, self.rid)
        async def rpc(method, **params):
            if method == 'session.create':
                return {'session_id':expected, 'stored_session_id':expected, 'running':False,
                        'messages':[], 'pending':[], 'prompts':[], 'open_requests':[], 'subscription_id':'sub'}
            receipt = {'admission_id':'admission', 'ref':{'profile_id':'default', 'session_id':expected},
                       'sequence':1, 'status':'queued', 'outcome':None, 'authority_epoch':1, 'execution_generation':None}
            if method == 'prompt.receipt':
                self.assertTrue(params['include_result'])
                receipt.update(status='terminal', outcome='completed', execution_generation=1,
                               result={'final_response':'완료 답변', 'messages':[]})
            return receipt
        gateway = self.gateway(rpc)
        await self.coordinator.create(self.store, self.sid, self.rid, gateway=gateway,
                                      resident_id='resident_123', read_job=lambda _: None)
        await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '안녕', gateway=gateway)
        first = await self.coordinator.observe_result(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway)
        second = await self.coordinator.observe_result(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway)
        self.assertEqual(first, {'state':'recorded', 'duplicate':False, 'restart_safe':False})
        self.assertTrue(second['duplicate'])
        messages = self.store.read_session_record(self.sid)['messages']
        self.assertEqual([row['text'] for row in messages], ['안녕', '완료 답변'])
        with self.assertRaisesRegex(ValueError, '이전 공식 대화'):
            await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_67890', '다음', gateway=gateway)

    async def test_mismatched_or_incomplete_result_is_never_recorded(self):
        expected = local_session_id('default', f'uid:{os.getuid()}', self.sid, self.rid)
        bad = {'admission_id':'other', 'status':'terminal', 'outcome':'completed',
               'result':{'final_response':'wrong'}}
        async def rpc(method, **params):
            if method == 'session.create':
                return {'session_id':expected, 'stored_session_id':expected, 'running':False,
                        'messages':[], 'pending':[], 'prompts':[], 'open_requests':[], 'subscription_id':'sub'}
            receipt = {'admission_id':'admission', 'ref':{'profile_id':'default', 'session_id':expected},
                       'sequence':1, 'status':'queued', 'outcome':None, 'authority_epoch':1, 'execution_generation':None}
            return {**receipt, **bad} if method == 'prompt.receipt' else receipt
        gateway = self.gateway(rpc)
        await self.coordinator.create(self.store, self.sid, self.rid, gateway=gateway,
                                      resident_id='resident_123', read_job=lambda _: None)
        await self.coordinator.submit(self.store, self.sid, self.rid, 'turn_12345', '안녕', gateway=gateway)
        self.assertEqual((await self.coordinator.observe_result(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway))['state'], 'unconfirmed')
        bad.update(admission_id='admission', result={'final_response':'', 'completed':True})
        self.assertEqual((await self.coordinator.observe_result(self.store, self.sid, self.rid, 'turn_12345', gateway=gateway))['state'], 'unconfirmed')
        self.assertEqual(len(self.store.read_session_record(self.sid)['messages']), 1)
