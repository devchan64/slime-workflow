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
