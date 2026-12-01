import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from workflow.domains.minimax_h3.generation import MiniMaxH3GenerationManager
from workflow.domains.minimax_h3_ref2va.generation import MiniMaxH3Ref2VAManager


class MiniMaxSelectiveCleanupTests(unittest.TestCase):
    def test_completed_deleted_and_running_preserved(self):
        for cls in (MiniMaxH3GenerationManager, MiniMaxH3Ref2VAManager):
            with self.subTest(cls=cls), tempfile.TemporaryDirectory() as directory:
                root = Path(directory); manager = cls(); manager.job_storage_root = root / 'jobs'; manager.job_storage_root.mkdir()
                history = root / 'history'; history.mkdir()
                ids = ('2026-12-01_10-00-00-12345678', '2026-12-01_10-01-00-12345678')
                for job, status in zip(ids, ('completed', 'running')):
                    folder = manager.job_storage_root / job; folder.mkdir()
                    (folder / 'status.json').write_text(json.dumps({'status': status}))
                    (history / (job + '.json')).write_text('{}')
                manager.current_job_identifier = ids[1]
                with patch.object(manager, 'history_storage_path', return_value=history):
                    preview = manager.preview_generation_cleanup()
                    self.assertTrue(preview['can_reset'])
                    self.assertEqual(preview['job_count'], 1)
                    self.assertEqual(len(preview['blocked_jobs']), 1)
                    result = manager.clear_image_generation_files(preview['jobs'])
                self.assertEqual(result['deleted_jobs'], 1)
                self.assertFalse((manager.job_storage_root / ids[0]).exists())
                self.assertTrue((manager.job_storage_root / ids[1]).exists())
                self.assertTrue((history / (ids[1] + '.json')).exists())
                self.assertEqual(manager.current_job_identifier, ids[1])
