import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from workflow.common.history_summaries import handle_history_tag_request, read_history_summary


class VideoHistoryTagTests(unittest.TestCase):
    def test_marker_persists_and_can_be_removed_without_changing_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); job_id='2026-12-15_07-10-04-1234abcd'; job=root/job_id; job.mkdir()
            original='{"tag":"qwen-image-layered","seed":42}'
            (job/'request.json').write_text(original)
            (job/'status.json').write_text('{"status":"completed"}')
            routes={'/qwen-image-layered':(root,lambda identifier:root/identifier)}
            def post(value, origin='http://127.0.0.1:8770'):
                payload=json.dumps({'service':'qwen-image-layered','id':job_id,'marked':value}).encode(); statuses=[]
                handler=SimpleNamespace(path='/management/history-marker',server=SimpleNamespace(server_port=8770),headers={'Host':'127.0.0.1:8770','Origin':origin,'Content-Type':'application/json','Content-Length':str(len(payload))},rfile=io.BytesIO(payload),wfile=io.BytesIO(),send_response=statuses.append,send_header=lambda *args:None,end_headers=lambda:None)
                self.assertTrue(handle_history_tag_request(handler,routes)); return statuses[0]
            self.assertEqual(post(True),200)
            self.assertTrue(read_history_summary(job)['marked'])
            self.assertEqual(post('true'),400)
            self.assertEqual(post(False,'http://example.com'),400)
            self.assertEqual(post(False),200)
            self.assertFalse(read_history_summary(job)['marked'])
            self.assertEqual((job/'request.json').read_text(),original)

    def test_tag_is_separate_persistent_and_can_be_cleared(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); job_id='2026-12-15_07-10-04-1234abcd'; job=root/job_id; job.mkdir()
            original='{"tag":"minimax-h3-i2v","history_tag":"최초 태그","seed":42}'
            (job/'request.json').write_text(original)
            (job/'status.json').write_text('{"status":"completed"}')
            routes={'/minimax-h3-i2v':(root,lambda identifier:root/identifier)}
            self.assertEqual(read_history_summary(job)['history_tag'],'최초 태그')
            def post(tag):
                payload=json.dumps({'service':'minimax-h3-i2v','id':job_id,'tag':tag}).encode(); statuses=[]
                handler=SimpleNamespace(path='/management/history-tag',server=SimpleNamespace(server_port=8770),headers={'Host':'127.0.0.1:8770','Origin':'http://127.0.0.1:8770','Content-Type':'application/json','Content-Length':str(len(payload))},rfile=io.BytesIO(payload),wfile=io.BytesIO(),send_response=statuses.append,send_header=lambda *args:None,end_headers=lambda:None)
                self.assertTrue(handle_history_tag_request(handler,routes)); return statuses[0]
            self.assertEqual(post('걷기 · 라이트아머'),200)
            self.assertEqual(read_history_summary(job)['history_tag'],'걷기 · 라이트아머')
            self.assertEqual((job/'request.json').read_text(),original)
            self.assertEqual(post('bad\nvalue'),400)
            self.assertEqual(post(''),200)
            self.assertEqual(read_history_summary(job)['history_tag'],'')
