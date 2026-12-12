from pathlib import Path
import json
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from workflow.domains.agent_hub.service import execute_hub_command
from workflow.domains.hermes_agent.agent_hub_bridge import execute_hermes_hub_bridge
from workflow.domains.hermes_agent.management_bridge import handle_hermes_observer_connection

SESSION = 'a' * 32

def body(actor, screen, session, message, reply=False):
    return (f'[Agent Hub 협업 {"답변" if reply else "요청"} v1]\n작업 주체: {actor}\n출처 화면: {screen}\n출처 세션 ID: {session}\n응답 대상·기대 결과: 결과\n목적·내용: {message}\n관련 기록: {"message:1" if reply else "없음"}\n확인 상태: 확인')

class HermesAgentHubTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name); self.db=self.root/'runs.sqlite3'
    def gateway(self,service,command,payload):
        self.assertEqual(service,'agent-hub')
        return execute_hub_command(command.removeprefix('agent-hub-').replace('-','_'),payload,self.db,self.root)
    def test_three_way_and_replay(self):
        send={'to_agent':'codex','body':body('Hermes','Hermes 대화',SESSION,'hello'),'kind':'question','request_id':'request_123456'}
        a=execute_hermes_hub_bridge('send',send,SESSION,self.gateway)
        b=execute_hermes_hub_bridge('send',send,SESSION,self.gateway)
        self.assertEqual(a['id'],b['id'])
        received=self.gateway('agent-hub','agent-hub-read-messages',{'agent':'codex'})
        self.assertEqual(received['messages'][0]['from_agent'],'hermes')
        with self.assertRaises(ValueError):
            execute_hermes_hub_bridge('send',{**send,'body':body('Hermes','Hermes 대화',SESSION,'changed')},SESSION,self.gateway)
        self.gateway('agent-hub','agent-hub-post-message',{'agent':'codex','to_agent':'hermes','body':body('Codex','Codex 앱','확인 불가','response',True)})
        self.assertEqual(execute_hermes_hub_bridge('read',{},SESSION,self.gateway)['count'],1)
        with self.assertRaises(ValueError):
            execute_hermes_hub_bridge('send',{**send,'body':body('Hermes','Hermes 대화','b'*32,'bad')},SESSION,self.gateway)
        with self.assertRaises(ValueError):
            self.gateway('agent-hub','agent-hub-post-message',{'agent':'codex','to_agent':'hermes','body':'missing fields'})
    def test_observer_socket_uses_bound_session(self):
        left,right=socket.socketpair()
        self.addCleanup(left.close)
        with patch('workflow.domains.hermes_agent.agent_hub_bridge.execute_hermes_hub_bridge',return_value={'count':0}) as bridge:
            t=threading.Thread(target=handle_hermes_observer_connection,args=(right,SESSION));t.start();left.sendall(b'agent-hub-read\n');out=left.recv(4096);t.join(5)
        self.assertEqual(json.loads(out),{'count':0});bridge.assert_called_once_with('read',{},SESSION)

    def test_socket_send_and_receive_through_gateway(self):
        def exchange(command):
            left, right = socket.socketpair()
            try:
                thread = threading.Thread(target=handle_hermes_observer_connection, args=(right, SESSION))
                thread.start()
                left.sendall(command.encode('utf-8') + b'\n')
                chunks = []
                while True:
                    chunk = left.recv(4096)
                    if not chunk:
                        break
                    chunks.append(chunk)
                thread.join(5)
                self.assertFalse(thread.is_alive())
                return json.loads(b''.join(chunks))
            finally:
                left.close()

        from workflow.domains.hermes_agent import agent_hub_bridge
        real_bridge = agent_hub_bridge.execute_hermes_hub_bridge
        def bridge(operation, payload, session):
            return real_bridge(operation, payload, session, self.gateway)
        payload = {'to_agent':'antigravity', 'body':body('Hermes','Hermes 대화',SESSION,'socket test'),
                   'kind':'question', 'request_id':'socket_request_123'}
        with patch.object(agent_hub_bridge, 'execute_hermes_hub_bridge', side_effect=bridge):
            sent = exchange('agent-hub-send ' + json.dumps(payload, ensure_ascii=False))
            self.assertEqual(sent['from_agent'], 'hermes')
            self.gateway('agent-hub','agent-hub-post-message',{'agent':'antigravity','to_agent':'hermes',
                'body':body('Antigravity','확인 불가','확인 불가','reply',True)})
            received = exchange('agent-hub-read')
        self.assertEqual(received['messages'][0]['from_agent'], 'antigravity')

if __name__=='__main__':unittest.main()
