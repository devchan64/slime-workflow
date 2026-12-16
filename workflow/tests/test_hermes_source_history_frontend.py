"""헤르메스 이력 서비스와 화면의 페이지 계약 호환성."""
from pathlib import Path
import unittest

from workflow.domains.hermes_agent.audio_operations import sanitize_hermes_source_history


class SourceHistoryFrontendTests(unittest.TestCase):
    def test_retired_history_picker_is_not_exposed(self):
        import tempfile
        from fastapi.testclient import TestClient
        from http.server import SimpleHTTPRequestHandler
        from workflow.common.management_asgi import build_management_application
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);app=build_management_application(SimpleHTTPRequestHandler,root,root/'source.json',8770,[])
            with TestClient(app) as client:
                response=client.get('/management/assistant/history-services')
        self.assertEqual(response.status_code,404)

    def test_real_sanitized_pages_are_accepted_for_image_video_and_audio(self):
        source={'records':[{'id':'job-1','recorded_status':'completed','status_source':'job'}],
                'total':1,'offset':0,'next_offset':None,'snapshot':'a'*64,'unavailable_count':0}
        pages=[sanitize_hermes_source_history(service,{'offset':0,'limit':10},source)
               for service in ('minimax-h3-image','minimax-h3-ref2va','music-heartmula')]
        for page in pages:
            self.assertEqual(page['total'], 1)
            self.assertEqual(page['records'][0]['id'], 'job-1')
            self.assertEqual(page['unavailable_count'], 0)
