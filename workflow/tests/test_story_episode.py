from io import StringIO
import json
from tempfile import TemporaryDirectory
from pathlib import Path
import re
from unittest.mock import patch
from unittest import TestCase, skipUnless

from workflow.common.story_episode import (
    EpisodeReviewError, additional_release_locks, asset_catalog, episode_display_titles, episode_review, pending_frames, production_frames,
    published_pictures, published_screen_pictures, resolve_locked_picture, story_progress, story_routes, verify_picture_file,
)

ROOT = Path(__file__).resolve().parents[3] / 'slime-lore/world/character-story/garam'


class EpisodeDisplayTitleTest(TestCase):
    def test_index_renames_registered_episodes_without_changing_route_order(self):
        archived = {'CS-GARAM-EP00': '첫 편', 'CS-GARAM-EP01': '이전 제목'}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            index = root / 'episodes/README.md'
            self.assertEqual(episode_display_titles(root, archived), archived)
            index.parent.mkdir()
            index.write_text(
                '| CS-GARAM-PT01 | [새 제목](01-test.md) | 설명 |\n'
                '| CS-GARAM-PT02 | [미등록](02-test.md) | 설명 |\n',
                encoding='utf-8',
            )
            titles = episode_display_titles(root, archived)
            self.assertEqual(list(titles.items()), [('CS-GARAM-EP00', '첫 편'), ('CS-GARAM-EP01', '새 제목')])
            self.assertEqual(archived['CS-GARAM-EP01'], '이전 제목')


class PictureReleaseTest(TestCase):
    def test_only_explicit_exclusions_allow_an_empty_frame(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'illustrations/00-test.md'
            source.parent.mkdir()
            key = 'cs-garam-ep00-art-037'
            header = f'### art-037\n\n`{key}`'
            source.write_text(header + ' · 재생 및 제작 대상 제외\n')
            excluded = set()
            self.assertEqual(production_frames(root, excluded=excluded), {key: ''})
            self.assertEqual(excluded, {key})
            for invalid in (header, header + ' · 제외 검토', header.replace('ep00', 'ep01') + ' · 별도 제작 제외'):
                source.write_text(invalid)
                with self.assertRaises(EpisodeReviewError):
                    production_frames(root)

    def test_hold_preserves_route_and_explicit_narration_picture(self):
        scene = dict(
            pictures={'road': dict(asset='forest')},
            bindings=dict(illustrations=dict(screens={'join': 'hold', 'go': 'road', 'pause': 'text-only'}),
                          narration={'join': [{}, {'picture': 'road'}], 'go': [{'picture': 'hold'}, {'picture': 'text-only'}], 'pause': [{}, {'picture': 'road'}]}),
        )
        with TemporaryDirectory() as folder:
            release = Path(folder) / 'slime-server/ledger/story/garam-main.json'
            release.parent.mkdir(parents=True)
            release.write_text(json.dumps(dict(scenes={'scene': scene})))
            pictures, narration, _ = published_screen_pictures(Path(folder) / 'slime-lore/world/character-story/garam')
        self.assertEqual(pictures, {('scene', 'go'): 'forest', ('scene', 'pause'): None})
        self.assertEqual(narration, {('scene', 'join.2'): 'forest', ('scene', 'go.2'): None,
                                     ('scene', 'pause.1'): None, ('scene', 'pause.2'): 'forest'})

    old = 'ep01/cs-garam-ep01-art-093-v1.webp'
    main = 'ep01/cs-garam-ep01-art-093-main.webp'

    def test_new_lock_requires_both_releases(self):
        game = {self.main: 'adopted'}
        self.assertEqual(additional_release_locks(set(), game, game), {Path(self.main).stem})
        self.assertEqual(additional_release_locks(set(), {}, game), set())
        for catalog in ({}, {self.main: 'different'}, {self.old: 'adopted'}):
            with self.assertRaises(EpisodeReviewError):
                additional_release_locks(set(), game, catalog)

    def test_only_retired_picture_can_be_absent(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            item = dict(path='old.webp', sha256='0' * 64, source={})
            with self.assertRaises(FileNotFoundError):
                verify_picture_file(root, item)
            item['source']['lifecycle_status'] = 'retired'
            verify_picture_file(root, item)
            (root / item['path']).write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                verify_picture_file(root, item)

    def test_registration_alone_does_not_promote_a_candidate(self):
        registered = {self.old: 'original', self.main: 'candidate'}
        for published in ({}, registered):
            self.assertEqual(resolve_locked_picture(self.old, 'original', registered, published),
                             'cs-garam-ep01-art-093-v1')

    def test_removed_version_requires_matching_main_evidence(self):
        registered = {self.main: 'new'}
        expected = 'cs-garam-ep01-art-093-main'
        self.assertEqual(resolve_locked_picture(self.old, 'original', registered, registered), expected)
        self.assertEqual(resolve_locked_picture(self.old, 'new', registered, {}), expected)
        self.assertEqual(resolve_locked_picture(self.old, 'original', registered, {},
                                                catalog_releases=registered), expected)
        for published, catalog in (({}, {}), ({self.main: 'other'}, registered),
                                   ({self.old: 'original'}, registered), ({}, {self.main: 'other'})):
            with self.assertRaises(EpisodeReviewError):
                resolve_locked_picture(self.old, 'original', registered, published, catalog_releases=catalog)

    def test_repeated_main_adoption_requires_matching_release(self):
        registered = {self.main: 'new'}
        self.assertEqual(resolve_locked_picture(self.main, 'previous', registered, {self.main: 'new'}),
                         'cs-garam-ep01-art-093-main')
        for published in ({}, {self.main: 'previous'}, {self.main: 'unregistered'}):
            with self.assertRaises(EpisodeReviewError):
                resolve_locked_picture(self.main, 'previous', registered, published)

    def test_missing_or_mismatched_registration_stops_promotion(self):
        for registered in ({self.old: 'original'}, {self.old: 'original', self.main: 'other'}):
            with self.assertRaises(EpisodeReviewError):
                resolve_locked_picture(self.old, 'original', registered, {self.main: 'published'})


@skipUnless(ROOT.is_dir(), '공식 대본이 있는 작업공간에서 검사')
class EpisodeReviewTest(TestCase):
    def test_prologue_rename_and_removed_frame_in_episode_one(self):
        review = episode_review('CS-GARAM-EP01', ROOT)
        self.assertIn('CS-GARAM-SC0004/step-02', review['assets']['cs-garam-ep00-art-029-main']['uses'])
        self.assertNotIn('cs-garam-ep00-art-029-v1', review['assets'])
        self.assertNotIn('cs-garam-ep01-art-121-v1', review['assets'])

    def test_text_only_at_relay_scene_boundary(self):
        rows = episode_review('CS-GARAM-EP01', ROOT)['rows']
        steps = {('CS-GARAM-SC0021', 'step-05'), ('CS-GARAM-SC0022', 'step-01')}
        images = {(row['scene'], row['screen']): row['asset'] for row in rows
                  if (row['scene'], row['screen']) in steps}
        self.assertEqual(images, dict.fromkeys(steps, None))

    def test_dami_call_waits_for_threshold_picture(self):
        rows = episode_review('CS-GARAM-EP01', ROOT)['rows']
        images = {row['screen']: row['asset'] for row in rows if row['scene'] == 'CS-GARAM-SC0021'}
        self.assertIsNone(images['step-03.7'])
        self.assertEqual(images['step-03.6'], images['step-03.7'])
        self.assertIsNone(images['step-03.8'])
        self.assertEqual(images['step-03.10'], 'cs-garam-ep01-art-109-main')

    def test_retired_pictures_follow_narration_and_parent_screen(self):
        rows = episode_review('CS-GARAM-EP01', ROOT)['rows']
        images = {(row['scene'], row['screen']): row['asset'] for row in rows}
        self.assertEqual(images['CS-GARAM-SC0021', 'step-03.10'], 'cs-garam-ep01-art-109-main')
        self.assertIsNone(images['CS-GARAM-SC0023', 'step-01.2'])
        self.assertIsNone(images['CS-GARAM-SC0023', 'step-05.10'])
        self.assertIsNone(images['CS-GARAM-SC0024', 'step-04.8'])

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

    def test_cli_routes_use_published_version(self):
        rows = story_routes(ROOT)['routes']['CS-GARAM-SC0015']
        self.assertEqual({row['asset'] for row in rows if row['screen'] == 'step-04.3'},
                         {'cs-garam-ep01-art-002-main'})

    def test_published_picture_replaces_snapshot_in_rows_and_usage(self):
        review = episode_review('CS-GARAM-EP01', ROOT)
        current = 'cs-garam-ep01-art-002-main'
        self.assertNotIn('cs-garam-ep01-art-002-v1', review['assets'])
        self.assertTrue(review['assets'][current]['uses'])
        self.assertTrue(any(row['screen'] == 'step-04.3' and row['asset'] == current
                            for row in review['rows'] if row['scene'] == 'CS-GARAM-SC0015'))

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
            missing = [r for r in data['rows'] if not r['asset'] and not r.get('textOnly')]
            self.assertEqual(missing, [])
            if episode == 'CS-GARAM-EP00':
                retreat = {(r['route'], r['screen']) for r in data['rows']
                           if r['asset'] == 'cs-garam-ep00-art-037-main'}
                self.assertEqual(retreat, set())
                rescue = {(r['route'], r['screen']) for r in data['rows']
                          if r['scene'] == 'CS-GARAM-SC0005' and r['asset'] == 'cs-garam-ep00-art-036-main'}
                self.assertEqual(rescue, {(route, screen) for route in ('DSL-01', 'DSL-02')
                                          for screen in ('step-07.3', 'step-07.4')})
            for row in data['rows']:
                if row['asset']:
                    self.assertIn(row['asset'], data['assets'])
                self.assertNotIn(row['text'], ('', '대본 대조 필요'))
        self.assertEqual((len(scenes), len(paths), total), (413, 578, 12789))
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
        # 공통 대본 구간 뒤에 그림이 다시 나오는 시점은 두 경로가 같다.
        pictures = {(r['route'], r['screen']): r['asset'] for r in rows
                    if r['scene'] == 'CS-GARAM-SC0078' and r['screen'] in ('s07', 's09', 's11', 's16')}
        self.assertEqual(pictures, {
            ('DSL-01', 's07'): None, ('DSL-02', 's09'): None,
            ('DSL-01', 's11'): None, ('DSL-02', 's11'): None,
            ('DSL-01', 's16'): 'cs-garam-ep03-art-061-main',
            ('DSL-02', 's16'): 'cs-garam-ep03-art-061-main',
        })
        rows = episode_review('CS-GARAM-EP06', ROOT)['rows']
        held = {r['route']: r['asset'] for r in rows
                if r['scene'] == 'CS-GARAM-SC0371' and r['screen'] == 'answer'}
        self.assertEqual(held, {'DSL-01': 'cs-garam-ep06-art-160-main',
                                'DSL-02': 'cs-garam-ep06-art-162-main'})
        rows = episode_review('CS-GARAM-EP02', ROOT)['rows']
        self.assertTrue(any(r['scene'] == 'CS-GARAM-SC0037' and r['victory'] == 'entrance;exit'
                            for r in rows))

    def test_review_does_not_use_status_labels(self):
        registered, locked = asset_catalog(ROOT)
        review_only = 'cs-garam-ep01-art-034-v1'
        self.assertIn(review_only, registered)
        self.assertNotIn(review_only, locked)
        expected = episode_review('CS-GARAM-EP01', ROOT)
        self.assertNotIn(review_only, expected['assets'])
        self.assertEqual(set(expected['assets']), locked)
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
        # 제작 제외 원본은 등록 이력에만 남고 실행 잠금과 첫 노출에서 빠진다.
        published = {Path(filename).stem for filename in published_pictures(ROOT)}
        self.assertEqual(locked, published)
        self.assertEqual(report['unused'], [])
        self.assertEqual(report['published_only'], ['cs-garam-ep02-art-176-main'])
        self.assertEqual(set(report['first']), published - set(report['published_only']))
        self.assertIn('cs-garam-ep04-art-121-main', registered)
        self.assertNotIn('cs-garam-ep04-art-121-main', locked)
        self.assertEqual(report['first']['cs-garam-ep04-art-120-main'], {
            'CS-GARAM-SC0180/DSL-01': 's16', 'CS-GARAM-SC0180/DSL-02': 's16',
        })
        self.assertEqual(report['first']['cs-garam-ep05-art-658-main'], {
            'CS-GARAM-SC0270/DSL-01': 's01',
            'CS-GARAM-SC0270/DSL-02': 's01',
        })
        self.assertEqual(report['first']['cs-garam-ep00-art-001-main']['opening'], 'sunrise')
        prologue = report['episodes']['CS-GARAM-EP00']
        self.assertEqual((prologue['planned'], prologue['registered'], prologue['percent']), (43, 43, 100.0))
        self.assertFalse(any('garam-ep00-' in key for key in report['unused']))
        excluded = set()
        frames = production_frames(ROOT, excluded=excluded)
        self.assertIn('cs-garam-ep00-art-037', excluded)
        self.assertEqual(frames.keys() - excluded, {key.rsplit('-', 1)[0] for key in published})
        self.assertEqual(sum(row['planned'] for row in report['episodes'].values()), 614)
        self.assertEqual(sum(row['routes'] for row in report['episodes'].values()), 578)

    def test_infeasible_paths_keep_original_route_numbers(self):
        data = episode_review('CS-GARAM-EP03', ROOT)
        self.assertEqual({row['route'] for row in data['rows'] if row['scene'] == 'CS-GARAM-SC0074'},
                         {'DSL-01', 'DSL-08'})
        self.assertNotIn('cs-garam-ep00-art-009-v1', data['assets'])
