"""격리한 큐에서 실제 실행기와 CPU 전용 작업자 프로세스로 예약 양도를 검증한다."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from workflow.common import gpu_residency as resident

RESIDENT_TEST_PROFILE = ("workflow/generators/fixture_resident/worker.py", 24576,
                         (".model/minimax-h3-experiment/.verified", "workflow/generators/fixture_resident/files.json"))
EXECUTOR = """
import sys
from pathlib import Path
from unittest.mock import Mock
from workflow.common import gpu_job_queue as queue
queue.residency.PROFILES["minimax-h3-experiment"] = """ + repr(RESIDENT_TEST_PROFILE) + """
queue.GPU_MEMORY_REQUIREMENTS["minimax-h3-experiment"] = 24576
root = Path(sys.argv[1])
queue.WORKFLOW_ROOT_DIRECTORY = root
queue.GPU_QUEUE_DIRECTORY = root/'.tmp/gpu-queue'
queue.GPU_POLL_INTERVAL = .05
queue.residency.IDLE_SECONDS = 1.5
queue.read_gpu_memory_domain = lambda:'vram'
queue.read_gpu_memory = lambda:(49152, int(sys.argv[3]))
queue.read_host_available_memory = lambda:32000
queue.read_worker_memory = lambda *a, **kw:12000
queue.estimate_required_memory = lambda *a:dict(required_memory_mib=16000,samples=1)
queue.save_memory_observation = lambda *a:{}
queue.QueueGenerationTelemetry = Mock()
sys.exit(queue.execute_queued_generation(sys.argv[2]))
"""

WORKER = """
import os,sys,time
from pathlib import Path
from workflow.common.gpu_residency import run_resident_jobs,read,write_record_atomically
from workflow.common.gpu_residency import PROFILES
PROFILES["minimax-h3-experiment"] = """ + repr(RESIDENT_TEST_PROFILE) + """
def run():
    job=Path(sys.argv[-1])
    write_record_atomically(job/'started.json',{'pid':os.getpid()})
    print('running',job.name,flush=True)
    time.sleep(.35)
    if (job/'fail').exists():raise RuntimeError('failure')
    write_record_atomically(job/'status.json',{'status':'completed'})
run_resident_jobs(run,Path(sys.argv[-1]).parent)
"""


class ResidencyTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.enterContext(patch.dict(resident.PROFILES, {"minimax-h3-experiment": RESIDENT_TEST_PROFILE}))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.queue = self.root/'.tmp/gpu-queue'
        runner, _, manifests = resident.PROFILES['minimax-h3-experiment']
        self.runner = self.root/runner
        for name in [runner,*manifests,'generators/common/reference_video_worker.py']:
            path = self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()
        self.runner.write_text(WORKER)
        self.python = self.root/'.venv/bin/python'
        self.python.parent.mkdir(parents=True)
        self.python.symlink_to(sys.executable)
        self.jobs = self.root/'.tmp/test/minimax-h3-experiment'

    def launch(self,name,free=32000,fail=False):
        job = self.jobs/name
        job.mkdir(parents=True)
        if fail:(job/'fail').touch()
        cmd = [str(self.python),str(self.runner),'--job-dir',str(job)]
        (job/'gpu-command.json').write_text(json.dumps(dict(command=cmd,service='minimax-h3-experiment')))
        (job/'status.json').write_text('{"status":"queued"}')
        env = dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[2]),SLIME_GPU_RESIDENCY='1')
        with (job/'worker.log').open('a') as log:
            proc = subprocess.Popen([sys.executable,'-c',EXECUTOR,str(self.root),str(job),str(free)],
                                    env=env,stdout=log,stderr=subprocess.STDOUT)
        self.addCleanup(self.cleanup_process,proc)
        return proc,job

    def cleanup_process(self,proc):
        if proc.poll() is None:
            proc.terminate()
            proc.wait(8)

    def started(self,job):
        for _ in range(150):
            if (job/'started.json').exists():
                return resident.read(job/'started.json')['pid']
            time.sleep(.04)
        self.fail((job/'worker.log').read_text()[-1200:])

    def test_chain(self):
        a,first=self.launch('first')
        pid=self.started(first)
        b,second=self.launch('second')
        self.assertEqual(self.started(second),pid)
        c,third=self.launch('third')
        self.assertEqual(self.started(third),pid)
        for proc,job in [(a,first),(b,second),(c,third)]:
            self.assertEqual(proc.wait(8),0,(job/'worker.log').read_text()[-800:])
            self.assertEqual(resident.read(job/'status.json')['status'],'completed')
            self.assertIn('running '+job.name,(job/'worker.log').read_text())
            self.assertTrue((job/'gpu-memory.json').exists())
        self.assertFalse(list((self.queue/'active').glob('*.json')))

    def test_low_memory_single(self):
        proc,job=self.launch('one',18000)
        self.assertEqual(proc.wait(8),0)
        self.assertFalse((job/'resident-ready.json').exists())

    def test_failed_job_not_reused(self):
        a,first=self.launch('first',fail=True)
        pid=self.started(first)
        b,second=self.launch('second')
        self.assertNotEqual(self.started(second),pid)
        self.assertNotEqual(a.wait(8),0)
        self.assertEqual(b.wait(8),0)

    def test_cancel_adopted_worker(self):
        a,first=self.launch('first')
        pid=self.started(first)
        b,second=self.launch('second')
        self.assertEqual(self.started(second),pid)
        (second/'cancel.request').touch()
        self.assertEqual(a.wait(8),0)
        b.wait(8)
        self.assertEqual(resident.read(first/'status.json')['status'],'completed')
        self.assertEqual(resident.read(second/'status.json')['status'],'cancelled')
        self.assertFalse(list((self.queue/'active').glob('*.json')))

    def test_manifest_change_reloads(self):
        a,first=self.launch('first')
        pid=self.started(first)
        (self.root/'.model/minimax-h3-experiment/.verified').write_text('changed')
        b,second=self.launch('second')
        self.assertNotEqual(self.started(second),pid)
        self.assertEqual(a.wait(8),0)
        self.assertEqual(b.wait(8),0)

    def test_key_and_priority(self):
        task=dict(pid_namespace='pid:[1]',boot_id='boot')
        record=dict(task,resident_state='idle',resident_key='a',idle_until=time.monotonic()+3,
                    worker_start_token='1',worker_process_token='token')
        self.assertTrue(resident.claimable(record,'a','t',['t'],task))
        self.assertFalse(resident.claimable(record,'b','t',['t'],task))
        self.assertFalse(resident.claimable(record,'a','t',['priority','t'],task))
        self.assertFalse(resident.claimable(record,'a','t',['t'],dict(task,boot_id='other')))
        self.assertFalse(resident.claimable(dict(record,idle_until=0),'a','t',['t'],task))
