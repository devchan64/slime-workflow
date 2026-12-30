import base64
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from workflow.common import management_gateway as gateway
from workflow.generators.sam2 import contract, service, worker


class SamGatewayTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.video = self.root / 'source.mp4'
        self.video.write_bytes(b'\x00\x00\x00\x18ftypisom')
        self.points = self.root / 'points.json'
        self.points.write_text('[[[1,1,1]],[[2,1,1],[1,1,0]]]')
        self.args = ['generate', '--video', str(self.video), '--points', str(self.points),
                     '--tag', '검사·분리·r1', '--detach']
        (self.root / 'model.safetensors').touch()
        for target, name, value in (
            (contract, 'ROOT', self.root), (contract, 'MODEL', self.root),
            (service, 'ROCM_PYTHON_EXECUTABLE', self.video),
            (service, 'validate_video_content', Mock(return_value=(3, 2, 24, 22))),
        ):
            context = patch.object(target, name, value)
            context.start()
            self.addCleanup(context.stop)
        self.descriptors = []
        self.addCleanup(self.release)
        process = patch.object(service.cpu.subprocess, 'Popen', side_effect=self.launch)
        process.start()
        self.addCleanup(process.stop)

    def launch(self, args, **options):
        self.descriptors.extend(os.dup(fd) for fd in options['pass_fds'])
        self.job = self.root / '.local/generation-history/sam2/jobs' / args[-1]

    def release(self):
        while self.descriptors:
            os.close(self.descriptors.pop())

    def cli(self, args):
        parsed = gateway._parse_gateway_arguments('sam2', args)
        payload = gateway._build_gateway_payload('sam2', parsed)
        method, route = gateway.resolve_management_command('sam2', parsed.command, payload)
        return gateway.identify_management_command(route, method, payload if method == 'POST' else None)

    def gui(self, command, payload):
        request = Mock()
        request.path, request.command = '/management/command', 'POST'
        body = json.dumps(dict(service='sam2', command=command, payload=payload)).encode()
        request.server.server_port = 8771
        request.server.server_address = ('127.0.0.1',8771)
        request.headers = {'Host':'127.0.0.1:8771','Origin':'http://127.0.0.1:8771','Content-Length':str(len(body)), 'Content-Type':'application/json'}
        request.rfile = io.BytesIO(body)
        request.wfile = io.BytesIO()
        self.assertTrue(gateway.ManagementCommandGateway({}).handle(request))
        response = json.loads(request.wfile.getvalue())
        self.assertEqual(request.send_response.call_args.args,(200,),response)
        return response

    def start(self):
        name, command, payload = self.cli(self.args)
        self.assertEqual((name, command), ('sam2', 'generate'))
        state = self.gui(command, payload)
        self.assertEqual(state['status'], 'running')
        self.assertEqual(self.gui('history', {})['jobs'][0]['id'], state['id'])
        self.assertEqual(self.cli(['status', state['id']]), ('sam2','status',{'id':state['id']}))
        return state['id']

    def test_shared_job_and_archive(self):
        identifier = self.start()
        with self.assertRaises(ValueError):
            service.execute('generate', self.cli(self.args)[2])
        frames = [np.full((2,3,3), 110, dtype=np.uint8)] * 22
        mask = np.zeros((2,2,3), dtype=bool)
        mask[0,0,0] = True
        with patch('workflow.common.video_sam2.read_frames', return_value=frames), \
             patch('workflow.common.video_sam2.track_masks', return_value=[mask]*22):
            worker.run(self.job)
        self.release()
        state = self.gui('status', dict(id=identifier))
        self.assertEqual((state['status'], state['processed']), ('completed',22))
        self.assertEqual(state['missing'], list(range(1,23)))
        preview = self.gui('sam-preview', dict(id=identifier, frame=22))
        with Image.open(io.BytesIO(base64.b64decode(preview['png']))) as image:
            self.assertEqual(image.mode, 'RGBA')
        masks = self.gui('sam-masks', dict(id=identifier, object=1))
        self.assertEqual(len(masks['masks']),22)
        with Image.open(io.BytesIO(base64.b64decode(masks['masks'][0]))) as image:
            self.assertEqual(image.mode, 'L')
        output = self.root / 'result.zip'
        args = gateway._parse_gateway_arguments('sam2', ['sam-export', identifier, '--output', str(output)])
        with patch.object(contract, 'CHUNK', 1024), patch.object(gateway,'execute_management_command',
                side_effect=lambda name, command, payload, address:service.execute(command, payload)):
            gateway.export_cpu_archive(contract,args,None)
            with self.assertRaises(ValueError):
                gateway.export_cpu_archive(contract,args,None)
        with zipfile.ZipFile(output) as archive:
            self.assertEqual(len(archive.namelist()), 67)
            self.assertIsNone(archive.testzip())

    def test_cancel_and_crash(self):
        identifier = self.start()
        self.assertTrue(self.gui('cancel', dict(id=identifier))['cancel_requested'])
        worker.run(self.job)
        self.release()
        self.assertEqual(self.gui('status', dict(id=identifier))['status'],'cancelled')
        self.assertFalse((self.job / 'sam2.zip').exists())
        other = self.start()
        self.release()
        self.assertEqual(service.execute('status', dict(id=other))['status'],'failed')

    def test_cleanup_only_in_temporary_storage(self):
        identifier = self.start()
        with self.assertRaises(ValueError):
            service.execute('history-delete', dict(id=identifier))
        self.release()
        service.execute('status', dict(id=identifier))
        preview = self.gui('history-reset-preview', {})
        self.assertEqual(preview['job_count'], 1)
        with self.assertRaises(ValueError):
            service.execute('history-reset', dict(action='reset', expected_jobs=[]))
        self.assertEqual(self.cli(['history-delete',identifier]), ('sam2','history-delete',{'id':identifier}))
        target = self.job / 'outside'
        target.symlink_to(self.video)
        with self.assertRaises(ValueError):
            service.execute('history-delete', dict(id=identifier))
        target.unlink()
        deleted = self.gui('history-delete', dict(id=identifier))
        self.assertFalse(self.job.exists())
        self.assertTrue(self.video.exists())
        self.assertEqual(deleted['deleted_jobs'], 1)
        self.assertGreater(deleted['deleted_bytes'], 0)
        self.start()
        self.release()
        service.cpu.status(self.job)
        preview = self.gui('history-reset-preview', {})
        reset = self.gui('history-reset', dict(action='reset', expected_jobs=preview['jobs']))
        self.assertEqual(reset['deleted_jobs'], 1)
        self.assertTrue(self.video.exists())
        self.assertFalse(self.job.exists())

    def test_estimate_uses_measurements_and_stops_on_finish(self):
        from workflow.generators.sam2.progress import Progress
        identifier = self.start()
        state = service.cpu.status(self.job)
        state['started'] -= 10
        reporter = Progress(self.job, state)
        reporter.start()
        try:
            self.assertIsNone(state['estimate']['remaining'])
            reporter.update(5)
            current = self.gui('status', dict(id=identifier))
            self.assertGreater(current['estimate']['remaining'], 0)
            self.assertLess(current['estimate']['estimated_progress'], 100)
            state['status'] = 'cancelled'
        finally:
            reporter.finish()
        self.assertIsNone(state['estimate']['remaining'])

    def test_bad_inputs(self):
        payload = self.cli(self.args)[2]
        for fields in [dict(objects=[]), dict(objects=[[[0,0,0]]]),dict(objects=[[[3,0,1]]]),
                       dict(objects=[[[False,0,1]]]), dict(history_tag=''),dict(path='/tmp')]:
            with self.assertRaises(ValueError):
                service.validate({**payload,**fields})
        service.validate_video_content.return_value = (3,2,12,56)
        with self.assertRaises(ValueError):
            service.validate(payload)
        with self.assertRaises(ValueError):
            service.execute('status',dict(id='../outside'))
