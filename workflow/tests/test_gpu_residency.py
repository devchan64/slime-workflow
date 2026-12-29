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
        return self.start_executor(job, cmd, 'minimax-h3-experiment', free)

    def start_executor(self, job, cmd, service, free):
        (job/'gpu-command.json').write_text(json.dumps(dict(command=cmd,service=service)))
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

    def music_job(self, name, seed):
        job = self.root / '.local/generation-history/music-minimax/jobs' / name
        job.mkdir(parents=True)
        request = dict(service='music-minimax', action='generate', model_id='fixture', seed=seed)
        (job / 'request.json').write_text(json.dumps(request))
        runner = self.root / 'generators/music/worker.py'
        cmd = [str(self.python), '-u', str(runner), '--service', 'music-minimax', '--job-dir', str(job)]
        return job, cmd

    def prepare_music_fixture(self):
        model = self.root / '.model/music/music-minimax'
        model.mkdir(parents=True)
        weights = model / 'weights'
        weights.write_bytes(b'abc')
        manifest = dict(model_id='fixture', files=[dict(path='weights', size=3)])
        (model / 'prepared.json').write_text(json.dumps(manifest))
        return weights

    def test_music_reuses_pipeline_and_reads_next_seed(self):
        self.prepare_music_fixture()
        runner = self.root / 'generators/music/worker.py'
        runner.parent.mkdir(parents=True)
        runner.write_text("""
import os, sys, time
from pathlib import Path
from generators.music import worker, runtime
from workflow.common.gpu_residency import read, write_record_atomically
def load(root):
    with (root / 'loads').open('a') as log:
        print('load', file=log)
    return object()
def generate(service, job):
    runtime.load_minimax_music(job.parent)
    request = read(job / 'request.json')
    write_record_atomically(job / 'started.json', dict(pid=os.getpid(), seed=request['seed']))
    time.sleep(.4)
    write_record_atomically(job / 'status.json', dict(status='completed'))
runtime._load_minimax_pipeline = load
worker.execute_music_worker = generate
worker.run_music_jobs('music-minimax', Path(sys.argv[-1]))
""")
        first, cmd = self.music_job('first', 7)
        a, _ = self.start_executor(first, cmd, 'music-minimax', 45000)
        pid = self.started(first)
        second, cmd = self.music_job('second', 42)
        b, _ = self.start_executor(second, cmd, 'music-minimax', 45000)
        self.assertEqual(self.started(second), pid)
        self.assertEqual(resident.read(second / 'started.json')['seed'], 42)
        self.assertEqual((first.parent / 'loads').read_text().splitlines(), ['load'])
        for proc, job in [(a, first), (b, second)]:
            self.assertEqual(proc.wait(8), 0, (job / 'worker.log').read_text()[-800:])
            self.assertEqual(resident.read(job / 'status.json')['status'], 'completed')
        self.assertFalse(list((self.queue / 'active').glob('*.json')))

    def test_music_rejects_prepare_changed_weights_and_nonstandard_command(self):
        weights = self.prepare_music_fixture()
        job, cmd = self.music_job('first', 7)
        record = dict(service='music-minimax', command=cmd)
        def key():
            return resident.profile_key(self.root, job, record, 'vram')
        original = key()
        self.assertIsNotNone(original)
        weights.write_bytes(b'xyz')
        self.assertNotEqual(key(), original)
        cmd.append('--extra')
        self.assertIsNone(key())
        cmd.pop()
        path = job / 'request.json'
        path.write_text(json.dumps(dict(resident.read(path), action='prepare')))
        self.assertIsNone(key())
