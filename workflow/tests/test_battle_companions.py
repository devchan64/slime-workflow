from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import yaml

from workflow.domains.character_animation.sprite_sheet_editor import battle_companions, active_companion_binding


class BattleCompanionTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.ledger = self.root / 'ledger'
        (self.ledger / 'actors').mkdir(parents=True)
        self.name = 'actors/companion-guest.yaml'
        self.profile = ['guest', 'companion', '손님', 'down_left', False]
        self.bindings = [['guest', 'story', 'idle', 'rest', 'v2', 'idle.down_left'],
                         ['guest', 'battle', 'attack', 'strike', 'v3.edit-1', 'attack.down_left']]
        self.versions = [[row[3], row[4], '', '', f'assets/characters/guest/animations/{row[3]}/sheet.animation.json']
                         for row in self.bindings]

    def publish(self):
        raw = yaml.safe_dump(dict(sprite_profiles=dict(rows=[self.profile]),
                                  sprite_action_bindings=dict(rows=self.bindings),
                                  sprite_sheet_versions=dict(rows=self.versions))).encode()
        (self.ledger / self.name).write_bytes(raw)
        (self.ledger / 'manifest.yaml').write_text(yaml.safe_dump({'actors': {self.name: sha256(raw).hexdigest()}}))

    def test_version_and_path_follow_registration(self):
        self.publish()
        actor, = battle_companions(self.root)['items']
        self.assertEqual(actor['direction'], 'down_left')
        self.assertEqual(actor['attack']['version'], 'v3.edit-1')
        self.assertEqual(actor['attack']['path'], 'assets/characters/guest/animations/strike/sheet.png')
        (self.ledger / self.name).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '해시'):
            battle_companions(self.root)

    def test_reconfirmed_sheet_displays_v1_without_changing_binding(self):
        self.bindings[1][4] = self.versions[1][1] = 'v1.edit-job'
        self.versions[1].append({'sheetHistoryId': 'job'})
        self.publish()
        actor, = battle_companions(self.root)['items']
        self.assertEqual(actor['attack']['version'], 'v1')
        preview = active_companion_binding(self.root, 'guest', 'attack')
        self.assertEqual(preview['binding'][4], 'v1.edit-job')
        self.assertEqual(preview['displayVersion'], 'v1')

    def test_retired_and_story_only_are_excluded(self):
        self.profile[4] = True
        self.publish()
        self.assertEqual(battle_companions(self.root)['items'], [])
        with self.assertRaisesRegex(ValueError, "퇴역"):
            active_companion_binding(self.root, "guest", "attack")
        self.profile[4] = False
        self.bindings.pop()
        self.publish()
        self.assertEqual(battle_companions(self.root)['items'], [])

    def test_ambiguous_binding_or_foreign_path_rejected(self):
        self.bindings.append(self.bindings[0])
        self.publish()
        with self.assertRaisesRegex(ValueError, '동작'):
            battle_companions(self.root)
        self.bindings.pop()
        self.versions[0][4] = 'assets/characters/other/animations/rest/sheet.animation.json'
        self.publish()
        with self.assertRaisesRegex(ValueError, '경로'):
            battle_companions(self.root)

    def test_only_missing_idle_can_start_a_profile(self):
        (self.ledger / 'manifest.yaml').write_text('actors: {}')
        self.assertEqual(active_companion_binding(self.root, 'guest', 'idle'),
                         {'binding': None, 'requiresNewProfile': True})
        with self.assertRaises(ValueError):
            active_companion_binding(self.root, 'guest', 'walk')
        self.publish()
        (self.ledger / self.name).unlink()
        with self.assertRaises(ValueError):
            active_companion_binding(self.root, 'guest', 'idle')

    def test_profile_only_accepts_first_idle(self):
        self.profile.append(110)
        self.bindings.clear()
        self.versions.clear()
        self.publish()
        self.assertEqual(active_companion_binding(self.root, 'guest', 'idle'), {'binding': None})
        self.assertEqual(battle_companions(self.root)['items'], [])
        with self.assertRaisesRegex(ValueError, '대기'):
            active_companion_binding(self.root, 'guest', 'attack')

    def test_first_walk_preview_preserves_idle(self):
        self.publish()
        self.assertEqual(active_companion_binding(self.root, 'guest', 'walk'), {'binding': None})
        self.assertEqual(active_companion_binding(self.root, 'guest', 'idle')['binding'], self.bindings[0])

    def test_new_companion_labels_from_verified_ledger(self):
        from workflow.common.animation_labels import add_companion_labels
        self.bindings[0][3] = 'character.guest.idle'
        self.bindings[1][3] = 'character.guest.attack'
        self.publish()
        labels = {}
        add_companion_labels(labels, self.root)
        self.assertEqual(labels, {'character.guest.idle': '손님 · 대기', 'character.guest.attack': '손님 · 공격'})
        custom = {'character.guest.idle': '손님 · 사용자 지정'}
        add_companion_labels(custom, self.root)
        self.assertEqual(custom['character.guest.idle'], '손님 · 사용자 지정')
        (self.ledger / self.name).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '해시'):
            add_companion_labels({}, self.root)

    def test_player_label_requires_active_matching_binding(self):
        from workflow.common.animation_labels import add_character_labels
        self.name = 'actors/player-guest.yaml'
        self.profile[1] = 'player'
        self.bindings[0][3] = 'character.guest.idle'
        self.publish()
        labels = {}
        add_character_labels(labels, self.root)
        self.assertEqual(labels, {'character.guest.idle': '손님 · 대기'})
        self.profile[4] = True
        self.publish()
        labels = {}
        add_character_labels(labels, self.root)
        self.assertEqual(labels, {})

    def test_pending_action_does_not_leak_into_published_labels(self):
        from workflow.common.animation_labels import add_character_labels
        self.publish()
        key = 'character.guest.walk'
        pending = {}
        add_character_labels(pending, self.root, pending_id=key)
        self.assertEqual(pending, {key: '손님 · 걷기'})
        published = {}
        add_character_labels(published, self.root)
        self.assertNotIn(key, published)
        custom = {key: '손님 · 이동'}
        add_character_labels(custom, self.root, pending_id=key)
        self.assertEqual(custom[key], '손님 · 이동')
