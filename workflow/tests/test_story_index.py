from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts import story_index as api


class StoryIndexTests(TestCase):
    def setUp(self):
        self.mapping = {'trace': 'CS-TRACE', 'trace/part/1': 'CS-TRACE-PT01',
                        'trace/chapter/01': 'CS-TRACE-CH001',
                        'trace/chapter/01/event/01': 'CS-TRACE-EV001',
                        'trace/scene/01.01': 'CS-TRACE-SC0009',
                        'trace/scene/01.02': 'CS-TRACE-SC0002'}
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        file = Path(directory.name) / 'chapter-01-main.md'
        file.write_text('# 트레이스 편 제1부 1장 가 · 첫 장\n## 사건 01 · 출발\n'
                        '### 01.01 · 먼저\n### 01.02 · 나중\n')
        self.rows = list(api.chapter_rows('trace', '트레이스', [file]))

    def index(self, runtime=None):
        records = api.classified('trace', self.rows, self.mapping)
        return api.checked_index('trace', records, runtime)

    def test_partial_runtime_and_stable_ids(self):
        self.rows[-2:] = self.rows[-2:][::-1]
        data = self.index({'01.01', '99.01'})
        self.assertEqual(data['registered'], 1)
        self.assertEqual(data['runtime_only'], ['99.01'])
        self.assertIsNone(data['index'][-2]['runtime_id'])
        path = api.lookup([data], 'CS-TRACE-SC0009')
        self.assertEqual([r['level'] for r in path], list(api.LEVELS))
        self.assertEqual(path[-1]['runtime_id'], '01.01')
        self.assertIsNone(self.index()['registered'])

    def test_invalid_mapping(self):
        for value in ['CS-TRACE-SC0009', 'CS-FEINN-SC0001', 'CS-TRACE-EV002', None]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.mapping['trace/scene/01.02'] = value
                self.index()

    def test_orphan_or_missing_scene(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.index()

    def test_duplicate_source_key(self):
        with self.assertRaises(ValueError):
            api.unique_pairs([('01.01', 1), ('01.01', 2)])
