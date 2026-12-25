from io import StringIO
from pathlib import Path
import re
from unittest.mock import patch
from unittest import TestCase, skipUnless

from workflow.common.story_episode import asset_catalog, episode_review, pending_frames, production_frames, story_progress

ROOT = Path(__file__).resolve().parents[3] / 'slime-lore/world/character-story'


@skipUnless(ROOT.is_dir(), '공식 대본이 있는 작업공간에서 검사')
class EpisodeReviewTest(TestCase):
    def test_prologue_battle_flow(self):
        rows = episode_review('CS-GARAM-EP00', ROOT)['rows']
        battles = [r for r in rows if r['op'] == 'battle']
        self.assertEqual({r['battle']['encounter'] for r in battles}, {'passive', 'story-escort', 'story-passage', 'story-courtyard'})
        for r in battles:
            flow = r['battle']
            self.assertEqual((flow['defeat'], flow['escape']), (r['screen'], r['screen']))
            self.assertTrue(any(x['scene'] == r['scene'] and x['route'] == r['route']
                                and x['screen'] == flow['victory'] and r['screen'] in x['victory'] for x in rows))

    def test_owner_frame_after_production_note(self):
        frames = production_frames(ROOT)
        self.assertTrue(frames['cs-garam-ep00-art-052'].startswith('가람이 몸을 거두기 직전'))
        for key, frame in frames.items():
            self.assertNotIn(key, frame)

    def test_candidate_does_not_override_a_live_screen(self):
        row = dict(route='DSL-01', screen='step-01', asset='')
        text = ('**미연결 제작 후보**\n\n| 소유 구도 | 검수 경로 | 예정 화면 |\n|---|---|---|\n'
                '| [art-001](../illustrations/00-prologue.md#art-001) | `DSL-01` | `step-01` |')
        frame = 'cs-garam-ep00-art-001'
        routes = {'CS-GARAM-SC0001': [row]}
        with patch.object(Path, 'read_text', return_value=text):
            self.assertEqual(pending_frames(ROOT, routes, {frame}), {'CS-GARAM-SC0001/DSL-01/step-01': frame})
            with self.assertRaisesRegex(ValueError, '누락'):
                pending_frames(ROOT, routes, set())
            row['asset'] = frame + '-main'
            with self.assertRaisesRegex(ValueError, '연결 완료'):
                pending_frames(ROOT, routes, {frame})

    def test_first_episode(self):
        data = episode_review('CS-GARAM-EP01', ROOT)
        rows = data['rows']
        self.assertEqual(len(data['scenes']), 19)
        self.assertEqual(len(rows), 479)
        self.assertEqual(len({(r['scene'], r['route']) for r in rows}), 24)
        self.assertEqual(len({(r['scene'], r['screen']) for r in rows}), 378)
        self.assertEqual(len({(r['scene'], r['screen']) for r in rows if r['prior']}), 77)

    def test_missing_git_history_keeps_current_review(self):
        current = episode_review('CS-GARAM-EP01', ROOT)
        self.assertFalse(current['archiveUnavailable'])
        original = Path.is_file

        def available(path):
            return path.name != 'prior.json' and original(path)

        with patch.object(Path, 'is_file', available):
            without_archive = episode_review('CS-GARAM-EP01', ROOT)
        self.assertTrue(without_archive['archiveUnavailable'])
        for row in current['rows']:
            row['prior'] = None
        current['archiveUnavailable'] = True
        self.assertEqual(without_archive, current)

    def test_catalog(self):
        scenes = set()
        paths = set()
        total = 0
        for episode in episode_review('CS-GARAM-EP01', ROOT)['episodes']:
            data = episode_review(episode, ROOT)
            self.assertTrue(data['rows'])
            self.assertTrue(scenes.isdisjoint(data['scenes']))
            scenes.update(data['scenes'])
            total += len(data['rows'])
            paths.update((r['scene'], r['route']) for r in data['rows'])
            missing = [r for r in data['rows'] if not r['asset']]
            self.assertEqual(len(missing), 28 if episode == 'CS-GARAM-EP00' else 0)
            self.assertTrue(all('CS-GARAM-SC0005' <= r['scene'] <= 'CS-GARAM-SC0014' for r in missing))
            if episode == 'CS-GARAM-EP00':
                retreat = {(r['route'], r['screen']) for r in data['rows']
                           if r['asset'] == 'cs-garam-ep00-art-037-main'}
                self.assertEqual(retreat, {('DSL-01', 'step-08'), ('DSL-02', 'step-08'),
                                           ('DSL-01', 'approach'), ('DSL-01', 'step-01')})
                rescue = {(r['route'], r['screen']) for r in data['rows']
                          if r['scene'] == 'CS-GARAM-SC0005' and r['asset'] == 'cs-garam-ep00-art-036-main'}
                self.assertEqual(rescue, {(route, screen) for route in ('DSL-01', 'DSL-02')
                                          for screen in ('step-07.1', 'step-07.2')})
            for row in data['rows']:
                if row['asset']:
                    self.assertIn(row['asset'], data['assets'])
                self.assertNotIn(row['text'], ('', '대본 대조 필요'))
        self.assertEqual((len(scenes), len(paths), total), (413, 578, 12738))
        with self.assertRaises(ValueError):
            episode_review('../CS-GARAM-EP01', ROOT)

    def test_choice_headings_and_inline_options(self):
        rows = episode_review('CS-GARAM-EP00', ROOT)['rows']
        choices = {(r['scene'], r['screen']): r['text'] for r in rows if r['actor'] == '선택'}
        self.assertEqual(choices['CS-GARAM-SC0001', 'step-04'].splitlines(), [
            '상자 밑에 자루가 끼었습니다. 어떻게 도울까요?',
            '`HOLD_CARGO` 제가 같이 들게요. 선배, 자루 좀 빼 주세요.',
            '`RETIE_ROPE` 제가 자루를 뺄게요. 두 분이 상자 좀 들어 주세요.',
        ])
        self.assertEqual(choices['CS-GARAM-SC0002', 'step-02'].count('`STONE_ROAD`'), 1)

    def test_branch_pictures_and_victories(self):
        rows = episode_review('CS-GARAM-EP03', ROOT)['rows']
        pictures = {r['route']: r['asset'] for r in rows
                    if r['scene'] == 'CS-GARAM-SC0078' and r['screen'] == 's11'}
        self.assertEqual(pictures, {'DSL-01': 'cs-garam-ep03-art-047-v1',
                                    'DSL-02': 'cs-garam-ep03-art-059-v1'})
        rows = episode_review('CS-GARAM-EP02', ROOT)['rows']
        self.assertTrue(any(r['scene'] == 'CS-GARAM-SC0037' and r['victory'] == 'entrance;exit'
                            for r in rows))

    def test_review_does_not_use_status_labels(self):
        registered, locked = asset_catalog(ROOT)
        review_only = 'cs-garam-ep01-art-034-v1'
        self.assertIn(review_only, registered)
        self.assertNotIn(review_only, locked)
        expected = episode_review('CS-GARAM-EP01', ROOT)
        self.assertEqual(expected['assets'][review_only]['uses'], [])
        original_open = Path.open

        def without_labels(path, *args, **kwargs):
            if path.parent == ROOT / 'illustrations':
                with original_open(path, *args, **kwargs) as stream:
                    return StringIO(re.sub(r'^(`ms-s[^`]+`)(?: · .+)?$', r'\1 · 임의 검수 표시', stream.read(), flags=re.M))
            return original_open(path, *args, **kwargs)

        with patch.object(Path, 'open', without_labels):
            self.assertEqual(episode_review('CS-GARAM-EP01', ROOT), expected)

    def test_registered_versions_and_first_use(self):
        report = story_progress(ROOT)
        registered, locked = asset_catalog(ROOT)
        self.assertEqual(report['registered_versions'], len(registered))
        self.assertEqual(set(report['first']) | set(report['unused']), locked)
        self.assertFalse(set(report['first']) & set(report['unused']))
        self.assertEqual(len(report['first']), 2939)
        self.assertEqual(report['first']['cs-garam-ep00-art-001-v1']['opening'], 'sunrise')
        prologue = report['episodes']['CS-GARAM-EP00']
        self.assertEqual((prologue['planned'], prologue['registered'], prologue['percent']), (78, 78, 100.0))
        self.assertFalse(any('garam-ep00-' in key for key in report['unused']))
        excluded = set()
        frames = production_frames(ROOT, excluded=excluded)
        expected = {f'cs-garam-ep00-art-{number:03}' for number in (13, 14, 15, 16, 40, 43, 44, 47, 54)}
        self.assertEqual({key for key in excluded if key.startswith('cs-garam-ep00-')}, expected)
        self.assertTrue(expected <= frames.keys())
        self.assertEqual(sum(row['routes'] for row in report['episodes'].values()), 578)

    def test_infeasible_paths_keep_original_route_numbers(self):
        data = episode_review('CS-GARAM-EP03', ROOT)
        self.assertEqual({row['route'] for row in data['rows'] if row['scene'] == 'CS-GARAM-SC0074'},
                         {'DSL-01', 'DSL-08'})
        self.assertNotIn('cs-garam-ep00-art-009-v1', data['assets'])
