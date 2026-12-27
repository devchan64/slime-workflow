"""작업자 잠금과 저장 상태가 다를 때 워크플로 화면과 엄격한 조회의 판정."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from workflow.common.model_prepare_process import (
    hold_registered_preparation_guard,
    inspect_registered_preparation,
    inspect_registered_preparation_strict,
)


class PreparationStateTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.profile = 'hermes-model'
        self.status_path = self.root / '.local/model-preparation/hermes-model/status.json'
        self.status_path.parent.mkdir(parents=True)

    def test_running_record_requires_a_live_lock(self):
        self.status_path.write_text(json.dumps({'status': 'running'}))
        for inspect in (inspect_registered_preparation, inspect_registered_preparation_strict):
            with self.subTest(inspect=inspect.__name__):
                with hold_registered_preparation_guard(self.root, self.profile):
                    self.assertEqual(inspect(self.root, self.profile), 'running')
                self.assertEqual(inspect(self.root, self.profile), 'failed')
                self.assertEqual(json.loads(self.status_path.read_text()), {'status': 'running'})

    def test_strict_inspection_rejects_unknown_or_malformed_records(self):
        self.assertEqual(inspect_registered_preparation_strict(self.root, self.profile), 'idle')
        for content, expected in (('{"status":"other"}', 'failed'), ('{', 'idle'), ('{}', 'idle')):
            with self.subTest(content=content):
                self.status_path.write_text(content)
                self.assertEqual(inspect_registered_preparation(self.root, self.profile), expected)
                with self.assertRaises(ValueError):
                    inspect_registered_preparation_strict(self.root, self.profile)
