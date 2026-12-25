"""발행 대기 중에는 작업자가 등록 잠금을 얻고, 재진입 시 발행 기준을 재검증해야 한다."""

import fcntl
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from workflow.domains.map_assets import map_ledger_save as editor


class MapPublicationLockTests(unittest.TestCase):
    def test_revision_changed_before_submission_prevents_database_write(self):
        path = 'city_layouts/example.yaml'
        request = dict(expectedGeneration=7, documents=[dict(path=path, revision=8)])
        ledger_bytes = b'updated ledger'
        ledger = ({}, {path: 9}, ledger_bytes)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.enterContext(patch.object(editor, 'configured_map_repository', return_value=root))
            self.enterContext(patch.object(editor, 'read_map_ledger', return_value=ledger))
            self.enterContext(patch.object(
                editor, 'read_map_publication', return_value=sha256(ledger_bytes).hexdigest()
            ))
            submit = self.enterContext(patch.object(editor, 'execute_content_api_request'))
            with self.assertRaisesRegex(ValueError, '편집 기준 revision'):
                editor.save_published_map_changes(root, 'example', request)
            submit.assert_not_called()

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
                patch.object(
                    editor,
                    'submit_map_changes',
                    return_value=editor.MapChangeSubmission(receipt, {}, {}, lock, {}),
                ) as submit,
                patch.object(editor, 'read_map_publication', side_effect=read_publication),
                patch.object(editor, 'execute_content_snapshot_cycle') as publish,
            ):
                with self.assertRaisesRegex(RuntimeError, 'map-7.*맵 원장 변경'):
                    editor.save_published_map_changes(root, 'lake', request)
            self.assertEqual(observations, ['published', 'rechecked'])
            submit.assert_called_once_with(root, request)
            publish.assert_not_called()

    def test_publication_wait_retries_same_generation(self):
        with (
            patch.object(
                editor, 'read_map_publication', side_effect=[None, 'published']
            ) as read_current_generation,
            patch.object(editor, 'sleep') as wait_before_retry,
        ):
            self.assertEqual(editor.wait_for_map_publication(8), 'published')
        self.assertEqual([item.args for item in read_current_generation.call_args_list], [(8,), (8,)])
        wait_before_retry.assert_called_once_with(0.25)

    def test_publication_timeout_stops_polling(self):
        with (
            patch.object(editor, 'monotonic', side_effect=[10, 40]),
            patch.object(editor, 'read_map_publication', return_value=None) as read_current_generation,
            patch.object(editor, 'sleep') as wait_before_retry,
        ):
            with self.assertRaisesRegex(ValueError, '시간 초과'):
                editor.wait_for_map_publication(8)
        read_current_generation.assert_called_once_with(8)
        wait_before_retry.assert_not_called()
