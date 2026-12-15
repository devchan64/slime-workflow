import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from workflow.domains.hermes_agent.capture_reference import read_map_capture_reference


class CaptureReferenceTests(unittest.TestCase):
    def test_completed_capture_is_read_as_bytes_with_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / '.tmp/test/review-capture/2026-12-15_12-00-00-12345678'
            job.mkdir(parents=True)
            image = root / 'map.png'
            Image.new('RGBA', (2, 2), (1, 2, 3, 255)).save(image)
            (job / 'request.json').write_text(json.dumps({'request_id': 'req_1234', 'service': 'map-review', 'settings': {'map': 'meadow'}}))
            (job / 'capture-result.json').write_text(json.dumps({'images': {'map': str(image)}}))
            status = {'receipt': {'state': 'accepted', 'job_id': job.name}, 'job': {'status': 'completed', 'result_available': True}}
            with patch('workflow.domains.hermes_agent.capture_reference.read_capture_delegation_status', return_value=status), patch('workflow.domains.hermes_agent.capture_reference.verify_capture_result_files', return_value=True):
                result = read_map_capture_reference(None, 'req_1234', root)
            self.assertEqual(result['bytes'], image.read_bytes())
            self.assertEqual(result['settings']['map'], 'meadow')
            self.assertEqual(len(result['sha256']), 64)

    def test_unavailable_capture_is_not_read(self):
        with patch('workflow.domains.hermes_agent.capture_reference.read_capture_delegation_status', return_value={'receipt': {'state': 'accepted'}, 'job': {'status': 'running'}}):
            with self.assertRaises(ValueError):
                read_map_capture_reference(None, 'req_1234', '/tmp')

    def test_invalid_identifier_rejected(self):
        with self.assertRaises(ValueError):
            read_map_capture_reference(None, '../bad', '/tmp')
