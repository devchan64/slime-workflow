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

    def test_choice_headings_and_inline_options(self):
        rows = episode_review('MS-S01-EP00', ROOT)['rows']
        choices = {(r['scene'], r['screen']): r['text'] for r in rows if r['actor'] == '선택'}
        self.assertEqual(choices['MS-SC0001', 'step-04'].splitlines(), [
            '상자 밑에 자루가 끼었습니다. 어떻게 도울까요?',
            '`HOLD_CARGO` 내가 같이 들게. 도윤아, 자루 좀 빼 줘.',
            '`RETIE_ROPE` 내가 자루를 뺄게. 둘이 상자 좀 들어 줘.',
        ])
        self.assertEqual(choices['MS-SC0002', 'step-02'].count('`STONE_ROAD`'), 1)
