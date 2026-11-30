"""과거 타일 작업의 저장된 크롭 결과 조회를 검증한다."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.domains.tile.tile_generation import TileGenerationManager


class TileResultStorageTests(unittest.TestCase):
    def test_history_and_status_share_saved_crop_url(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / '2026-09-29_12-00-00-abcdef12'
            job.mkdir()
            (job / 'request.json').write_text(json.dumps({'action': 'generate'}))
            (job / 'status.json').write_text(json.dumps({'status': 'completed'}))
            (job / 'border-crop.png').write_bytes(b'saved crop')
            manager = TileGenerationManager()
            with patch.object(manager, 'job_storage_root', root), patch.object(manager, 'history_storage_path', return_value=root / 'history'):
                history = manager.list_generation_history()
                status = manager.enrich_generation_status(job, {'status': 'completed'})
            self.assertEqual(history[0]['cropped_image'], status['cropped_image'])
            self.assertTrue(status['cropped_image'].endswith('/border-crop.png'))
