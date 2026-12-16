import os
import signal
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

from workflow.domains.hermes_agent.independent_process import open_owned_hermes_process, observe_owned_group_absence


class IndependentProcessTests(unittest.TestCase):
    @unittest.skipUnless(hasattr(os, 'pidfd_open'), 'pidfd가 필요합니다')
    def test_verifies_own_child_and_rejects_wrong_identity(self):
        token = uuid.uuid4().hex
        environment = dict(os.environ, SLIME_HERMES_PROCESS_TOKEN=token)
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],
                                 env=environment, start_new_session=True)
        try:
            fields = Path(f'/proc/{child.pid}/stat').read_text().rpartition(') ')[2].split()
            record = {'worker_pgid': child.pid, 'worker_start_token': fields[19],
                      'worker_process_token': token,
                      'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                      'pid_namespace': os.readlink('/proc/self/ns/pid')}
            descriptor = open_owned_hermes_process(record)
            self.assertIsNotNone(descriptor)
            os.close(descriptor)
            for key, value in [('worker_process_token', uuid.uuid4().hex),
                               ('worker_start_token', '0'),
                               ('boot_id', str(uuid.uuid4())),
                               ('pid_namespace', 'pid:[0]')]:
                with self.subTest(key=key):
                    self.assertIsNone(open_owned_hermes_process({**record, key: value}))
            self.assertIsNone(child.poll())
            self.assertEqual(observe_owned_group_absence(record)['state'], 'unconfirmed')
            self.assertEqual(observe_owned_group_absence({**record, 'pid_namespace': 'pid:[0]'})['state'], 'unconfirmed')
        finally:
            child.terminate()
            child.wait(timeout=5)
        self.assertIsNone(open_owned_hermes_process(record))
        observation = observe_owned_group_absence(record)
        self.assertEqual(observation['state'], 'observed_absent')
        self.assertFalse(observation['detached_processes_verified'])

    def test_missing_identity_is_unverified(self):
        self.assertIsNone(open_owned_hermes_process({}))
        self.assertIsNone(open_owned_hermes_process(None))
        self.assertEqual(observe_owned_group_absence({})['state'], 'unconfirmed')

    def test_live_group_member_prevents_absence_after_leader_exit(self):
        token = uuid.uuid4().hex
        program = ('import subprocess,sys,time; '
                   'p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"]); '
                   'print(p.pid,flush=True); time.sleep(30)')
        leader = subprocess.Popen([sys.executable, '-c', program], stdout=subprocess.PIPE, text=True,
                                  env=dict(os.environ, SLIME_HERMES_PROCESS_TOKEN=token), start_new_session=True)
        member_pid = None
        try:
            member_pid = int(leader.stdout.readline())
            fields = Path(f'/proc/{leader.pid}/stat').read_text().rpartition(') ')[2].split()
            record = {'worker_pgid': leader.pid, 'worker_start_token': fields[19], 'worker_process_token': token,
                      'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                      'pid_namespace': os.readlink('/proc/self/ns/pid')}
            leader.terminate()
            leader.wait(timeout=5)
            self.assertEqual(observe_owned_group_absence(record)['state'], 'unconfirmed')
        finally:
            if leader.poll() is None:
                leader.terminate()
                leader.wait(timeout=5)
            if member_pid is not None:
                try:
                    os.kill(member_pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            leader.stdout.close()
