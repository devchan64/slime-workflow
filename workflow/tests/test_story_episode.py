from io import StringIO
from pathlib import Path
import re
from unittest.mock import patch
from unittest import TestCase, skipUnless

from workflow.common.story_episode import asset_catalog, episode_review

ROOT = Path(__file__).resolve().parents[3] / 'slime-server-private/docs/design/world/main-story'


@skipUnless(ROOT.is_dir(), '공식 대본이 있는 작업공간에서 검사')
class EpisodeReviewTest(TestCase):
    def test_first_episode(self):
        data = episode_review('MS-S01-EP01', ROOT)
        rows = data['rows']
        self.assertEqual(len(data['scenes']), 19)
        self.assertEqual(len(rows), 471)
        self.assertEqual(len({(r['scene'], r['route']) for r in rows}), 24)
        self.assertEqual(len({(r['scene'], r['screen']) for r in rows}), 372)
        self.assertEqual(len({(r['scene'], r['screen']) for r in rows if r['prior']}), 77)

    def test_catalog(self):
        scenes = set()
        paths = set()
        total = 0
        for episode in episode_review('MS-S01-EP01', ROOT)['episodes']:
            data = episode_review(episode, ROOT)
            self.assertTrue(data['rows'])
            self.assertTrue(scenes.isdisjoint(data['scenes']))
            scenes.update(data['scenes'])
            total += len(data['rows'])
            paths.update((r['scene'], r['route']) for r in data['rows'])
            missing = [r for r in data['rows'] if not r['asset']]
            self.assertEqual(len(missing), 210 if episode == 'MS-S01-EP00' else 0)
            self.assertTrue(all('MS-SC0005' <= r['scene'] <= 'MS-SC0014' for r in missing))
            if episode == 'MS-S01-EP00':
                rescue = {(r['route'], r['screen']) for r in data['rows']
                          if r['scene'] == 'MS-SC0005' and r['asset'] == 'ms-s01-ep00-art-036-main'}
                self.assertEqual(rescue, {(route, screen) for route in ('DSL-01', 'DSL-02')
                                          for screen in ('step-07.1', 'step-07.2')})
            for row in data['rows']:
                if row['asset']:
                    self.assertIn(row['asset'], data['assets'])
                self.assertNotIn(row['text'], ('', '대본 대조 필요'))
        self.assertEqual((len(scenes), len(paths), total), (413, 578, 12684))
        with self.assertRaises(ValueError):
            episode_review('../MS-S01-EP01', ROOT)

    def test_choice_headings_and_inline_options(self):
        rows = episode_review('MS-S01-EP00', ROOT)['rows']
        choices = {(r['scene'], r['screen']): r['text'] for r in rows if r['actor'] == '선택'}
        self.assertEqual(choices['MS-SC0001', 'step-04'].splitlines(), [
            '상자 밑에 자루가 끼었습니다. 어떻게 도울까요?',
            '`HOLD_CARGO` 내가 같이 들게. 도윤아, 자루 좀 빼 줘.',
            '`RETIE_ROPE` 내가 자루를 뺄게. 둘이 상자 좀 들어 줘.',
        ])
        self.assertEqual(choices['MS-SC0002', 'step-02'].count('`STONE_ROAD`'), 1)

    def test_branch_pictures_and_victories(self):
        rows = episode_review('MS-S01-EP03', ROOT)['rows']
        pictures = {r['route']: r['asset'] for r in rows
                    if r['scene'] == 'MS-SC0078' and r['screen'] == 's11'}
        self.assertEqual(pictures, {'DSL-01': 'ms-s01-ep03-art-047-v1',
                                    'DSL-02': 'ms-s01-ep03-art-059-v1'})
        rows = episode_review('MS-S01-EP02', ROOT)['rows']
        self.assertTrue(any(r['scene'] == 'MS-SC0037' and r['victory'] == 'entrance;exit'
                            for r in rows))

    def test_review_does_not_use_status_labels(self):
        registered, locked = asset_catalog(ROOT)
        review_only = 'ms-s01-ep01-art-034-v1'
        self.assertIn(review_only, registered)
        self.assertNotIn(review_only, locked)
        expected = episode_review('MS-S01-EP01', ROOT)
        self.assertEqual(expected['assets'][review_only]['uses'], [])
        original_open = Path.open

        def without_labels(path, *args, **kwargs):
            if path.parent == ROOT / 'illustrations':
                with original_open(path, *args, **kwargs) as stream:
                    return StringIO(re.sub(r'^(`ms-s[^`]+`) · .+$', r'\1', stream.read(), flags=re.M))
            return original_open(path, *args, **kwargs)

        with patch.object(Path, 'open', without_labels):
            self.assertEqual(episode_review('MS-S01-EP01', ROOT), expected)
