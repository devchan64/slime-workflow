import unittest
from email.message import Message
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch, mock_open

from workflow.domains.hermes_agent.project_chat import project_chat, require_owner


class ProjectChatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = '/home/test/ws_slime'
        self.project = {'name':'ws_slime', 'primary_path':self.root, 'archived':False, 'id':'p_test'}
        self.row = {'id':'local-test', 'title':'hi', 'source':'local', 'model':'hermes-local'}
        self.snapshot = {'info':{'model':'hermes-local','provider':'custom'}, 'stored_session_id':'local-test',
                         'messages':[{'role':'user','content':'hi'}, {'role':'tool','content':'private'},
                                     {'role':'assistant','content':'hello'}]}
        self.responses = {'projects.for_cwd':{'project':self.project},
                          'projects.project_sessions':{'project':{'repos':[{'groups':[{'sessions':[self.row]}]}]}},
                          'session.resume':self.snapshot, 'session.create':self.snapshot, 'prompt.submit':{}}
        self.client = SimpleNamespace(rpc=AsyncMock(side_effect=lambda method,**kw:self.responses[method]))
        self.send = {'action':'send', 'text':'next', 'request_id':'a'*32}

    async def test_project_only_and_no_tools_returned(self):
        self.assertEqual((await project_chat(self.client, {'action':'list'},self.root))['sessions'],
                         [{'id':'local-test','title':'hi','model':'hermes-local'}])
        result = await project_chat(self.client, {'action':'view','session_id':'local-test'}, self.root)
        self.assertEqual([m['text'] for m in result['messages']], ['hi','hello'])
        self.assertTrue(result['local'])

    async def test_new_and_resume_preserve_request_identity(self):
        await project_chat(self.client,self.send,self.root)
        create = self.client.rpc.await_args_list[1].kwargs
        self.assertEqual((create['project_id'],create['cwd'],create['source']),('p_test',self.root,'gui'))
        self.assertEqual(create['model'],'qwen3.8-27b-local')
        for _ in range(2):
            await project_chat(self.client,dict(self.send,session_id='local-test'),self.root)
            self.client.rpc.assert_awaited_with('prompt.submit',session_id='local-test',submission_id='a'*32,text='next')

    async def test_refuse_unlisted_archived_busy_and_external_sessions(self):
        for change in ['unlisted','archive','busy','external','wrong_project']:
            self.setUp()
            sid='local-test'
            if change=='unlisted': sid='wrong'
            if change=='archive': self.row['archived']=True
            if change=='busy': self.snapshot['running']=True
            if change=='external': self.snapshot['info']['provider']='openai'
            if change=='wrong_project': self.project['primary_path']='/elsewhere'
            with self.assertRaises(ValueError):
                await project_chat(self.client,dict(self.send,session_id=sid),self.root)
            self.assertNotIn('prompt.submit',[c.args[0] for c in self.client.rpc.await_args_list])

    async def test_model_switch_requires_current_session_and_explicit_external_consent(self):
        self.snapshot.update(revision=4, execution_generation=2)
        pick = dict(action='model', session_id='local-test', model='gpt-6.2-sol',
                    request_id='b'*32, revision=4, generation=2, allow_openai=True)
        for change in [dict(allow_openai=False), dict(revision=3), dict(generation=1),
                       dict(model='unknown'), dict(session_id='other'), dict(confirm='invalid')]:
            with self.assertRaises(ValueError):
                await project_chat(self.client, dict(pick, **change), self.root)
        self.assertNotIn('session.mutate', [c.args[0] for c in self.client.rpc.await_args_list])
        token = 'f'*64
        self.responses['session.mutate'] = dict(status='confirmation_required', confirm=token, confirm_message='cost')
        result = await project_chat(self.client, pick, self.root)
        self.assertEqual(result, dict(confirm=token, message='cost'))
        self.client.rpc.assert_awaited_with('session.mutate', session_id='local-test', operation='model',
            request_id='b'*32, expected_revision=4, expected_generation=2,
            payload={'model':'gpt-6.2-sol', 'provider':'openai'})

        def apply(method, **kw):
            if method=='session.mutate':
                self.snapshot['info'] = ({'model':'qwen3.8-27b-local','provider':'custom'}
                                         if kw['payload']=={'model':'reset'} else
                                         {'model':'gpt-6.2-sol','provider':'openai'})
                return {'status':'ok'}
            return self.responses[method]
        self.client.rpc.side_effect=apply
        self.assertTrue((await project_chat(self.client,dict(pick,confirm=token,request_id='c'*32),self.root))['openai'])
        self.assertEqual(self.client.rpc.await_args_list[-2].kwargs['payload']['confirm'],token)
        local = dict(pick,model='qwen3.8-27b-local',allow_openai=False,request_id='d'*32)
        self.assertTrue((await project_chat(self.client,local,self.root))['local'])
        self.assertNotIn('prompt.submit', [c.args[0] for c in self.client.rpc.await_args_list])

    async def test_external_send_never_falls_back_or_uses_implicit_consent(self):
        send=dict(self.send,model='gpt-6.2-sol',allow_openai=True)
        with self.assertRaises(ValueError):
            await project_chat(self.client,send,self.root)
        self.snapshot['info']={'model':'gpt-6.2-sol','provider':'openai'}
        for bad in [self.send,dict(send,allow_openai='true')]:
            with self.assertRaises(ValueError):
                await project_chat(self.client,dict(bad,session_id='local-test'),self.root)
        self.assertNotIn('prompt.submit',[c.args[0] for c in self.client.rpc.await_args_list])
        await project_chat(self.client,send,self.root)
        self.assertEqual(self.client.rpc.await_args_list[-2].kwargs['provider'],'openai')
        self.client.rpc.assert_awaited_with('prompt.submit',session_id='local-test',text='next',submission_id='a'*32)

    def test_both_tcp_peers_must_belong_to_owner(self):
        h=SimpleNamespace(client_address=('127.0.0.1',10000),server=SimpleNamespace(server_port=8771),headers=Message())
        h.headers['X-Slime-Local-Peer']='10001:8770'
        rows='0: 0100007F:2710 0100007F:2243 01 x x x 1000 0 42\n1: 0100007F:2711 0100007F:2242 01 x x x 1000 0 43\n'
        with patch('os.getuid',return_value=1000):
            with patch('builtins.open',mock_open(read_data=rows)):
                require_owner(h)
            for invalid in (rows.replace('1000 0 43','1001 0 43'),rows.replace('1000 0 42','1001 0 42'), ''):
                with patch('builtins.open',mock_open(read_data=invalid)),self.assertRaises(ValueError):
                    require_owner(h)


class DesktopOnlyGatewayTests(unittest.TestCase):
    def test_catalog_separates_desktop_chat_from_legacy_operations(self):
        from workflow.domains.hermes_agent.capabilities import HERMES_CAPABILITY_RECORDS
        interfaces = {r['command']: r['interfaces'] for r in HERMES_CAPABILITY_RECORDS}
        self.assertIn('gui', interfaces['hermes-project-chat'])
        self.assertIn('cli', interfaces['hermes-project-chat'])
        self.assertIn('mcp', interfaces['hermes-chat-queue-update'])
        for name in ('hermes-chat-queue-update', 'hermes-session-archived', 'hermes-form-list',
                     'hermes-workflow-list', 'hermes-video-form-read', 'hermes-video-form-status'):
            with self.subTest(command=name):
                self.assertNotIn('gui', interfaces[name])
                self.assertIn('cli', interfaces[name])

    def test_retired_clients_cannot_write_but_history_and_cancellation_remain(self):
        from workflow.common.management_gateway import resolve_management_command
        from workflow.domains.hermes_agent import service
        from unittest.mock import Mock
        manager = Mock()
        with patch.object(service, 'validate_management_http_request'), patch.object(service, 'send_management_json_response') as send:
            def request(command, payload):
                method, path = resolve_management_command('hermes-agent', command, payload)
                handler = SimpleNamespace(path=path, command=method, management_command_payload=payload)
                service.HermesServiceManager.handle_hermes_request(manager, handler)
                return send.call_args.args[1:]

            from workflow.common.management_gateway import RETIRED_HERMES_CHAT_COMMANDS, HERMES_PAYLOAD_COMMAND_NAMES
            from workflow.domains.hermes_agent.capabilities import HERMES_CAPABILITY_RECORDS
            catalog = {row['command'] for row in HERMES_CAPABILITY_RECORDS}
            for name in RETIRED_HERMES_CHAT_COMMANDS:
                with self.subTest(name=name):
                    self.assertNotIn(name, HERMES_PAYLOAD_COMMAND_NAMES)
                    self.assertNotIn(name, catalog)
                    with self.assertRaisesRegex(ValueError, 'Desktop'):
                        resolve_management_command('hermes-agent',name,{})
                    handler = SimpleNamespace(path='/hermes-agent/'+name, command='POST', management_command_payload={})
                    service.HermesServiceManager.handle_hermes_request(manager, handler)
                    self.assertEqual(send.call_args.args[1], 400)
            manager.execute_hermes_command.assert_not_called()
            for command, payload in [('hermes-session-archived', {}), ('hermes-chat-queue-update', {'cancel': True})]:
                self.assertEqual(request(command, payload)[0], 200)
                manager.execute_hermes_command.assert_called_with(command, payload)
