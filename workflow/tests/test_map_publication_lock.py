"""발행 대기 중에는 작업자가 등록 잠금을 얻고, 재진입 시 발행 기준을 재검증해야 한다."""
import fcntl
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from workflow.domains.map_assets import map_ledger_save as editor


class MapPublicationLockTests(unittest.TestCase):
    def test_changed_publication_after_relocking_stops_snapshot(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = root / '.local/content-ledger/registration.lock'
            request = {'expectedGeneration': 7, 'requestId': 'map-7'}
            receipt = {'generation': 8, 'saved': True, 'revisions': {}}
            observations = []

            def read_publication(generation):
                self.assertEqual(generation, 8)
                with lock.open('a') as writer:
                    if not observations:
                        fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        observations.append('published')
                        return 'original'
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    observations.append('rechecked')
                    return 'changed'

            with (
                patch.object(editor, 'configured_map_repository', return_value=root),
                patch.object(editor, 'submit_map_changes', return_value=(receipt, {}, {}, None, {})) as submit,
                patch.object(editor, 'read_map_publication', side_effect=read_publication),
                patch.object(editor, 'execute_content_snapshot_cycle') as publish,
            ):
                with self.assertRaisesRegex(RuntimeError, 'map-7.*맵 원장 변경'):
                    editor.save_published_map_changes(root, 'lake', request)
            self.assertEqual(observations, ['published', 'rechecked'])
            submit.assert_called_once_with(root, request)
            publish.assert_not_called()
