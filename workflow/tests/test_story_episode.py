from pathlib import Path
from unittest import TestCase, skipUnless

from workflow.common.story_episode import episode_review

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
        for episode in episode_review('MS-S01-EP01', ROOT)['episodes']:
            data = episode_review(episode, ROOT)
            self.assertTrue(data['rows'])
            self.assertTrue(all(r['asset'] in data['assets'] and r['text'] != '대본 대조 필요'
                                for r in data['rows']))
        with self.assertRaises(ValueError):
            episode_review('../MS-S01-EP01', ROOT)
