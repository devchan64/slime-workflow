import threading
import unittest
from types import SimpleNamespace

from workflow.domains.hermes_agent.independent_session_attach import METHOD, install_live_session_attach


class LiveSessionAttachTests(unittest.TestCase):
    def setUp(self):
        self.sid, self.key, self.epoch = 'a' * 8, '20261216_120000_abcdef', 'b' * 32
        self.transport = object()
        self.session = {'session_key': self.key, 'profile_home': None, 'history_lock': threading.Lock()}
        self.bound = []
        self.gateway = SimpleNamespace(
            _methods={}, _sessions={self.sid: self.session}, _session_resume_lock=threading.Lock(),
            current_transport=lambda: self.transport, _transport_is_dead=lambda transport: False,
            _session_lookup_key=lambda session, fallback: session['session_key'],
            _reattach_refusal=lambda rid, sid, session: None,
            _rebind_live_transport=lambda sid, session, transport: self.bound.append((sid, session, transport)),
            _ok=lambda rid, result: {'id': rid, 'result': result},
            _err=lambda rid, code, message: {'id': rid, 'error': {'code': code, 'message': message}},
        )
        self.gateway.register_method = lambda name, fn: self.gateway._methods.__setitem__(name, fn)
        install_live_session_attach(self.gateway, lambda: self.epoch)
        self.params = {'session_id': self.sid, 'stored_session_id': self.key, 'epoch': self.epoch}

    def test_identity_and_profile_mismatch_never_bind(self):
        attach = self.gateway._methods[METHOD]
        for params in ({**self.params, 'epoch': 'c' * 32},
                       {**self.params, 'stored_session_id': '20261216_120000_000000'},
                       {**self.params, 'session_id': 'd' * 8},
                       {**self.params, 'extra': True}):
            self.assertIn('error', attach('x', params))
        self.session['profile_home'] = '/other'
        self.assertIn('error', attach('x', self.params))
        self.assertEqual(self.bound, [])
        self.session['profile_home'] = None
        self.assertEqual(attach('x', self.params)['result'], self.params)
        self.assertEqual(len(self.bound), 1)

    def test_session_key_change_before_history_lock_refuses_binding(self):
        def change_key(rid, sid, session):
            session['session_key'] = '20261216_120000_000000'
            return None
        self.gateway._reattach_refusal = change_key
        self.assertIn('error', self.gateway._methods[METHOD]('x', self.params))
        self.assertEqual(self.bound, [])
