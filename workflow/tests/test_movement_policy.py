"""편집 화면과 통행 검증은 같은 서버 참조본을 사용한다."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import yaml
from slime_engine.battlefield import MOVEMENT_TILES

from workflow.common import map_asset_sources as map_sources
from workflow.domains.map_assets import map_editor


class MapMovementPolicyTests(TestCase):
    def setUp(self):
        self.current_server_root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {'SLIME_SERVER_REFERENCE_ROOT': str(self.current_server_root)}))
        self.current_policy_path = self.current_server_root / 'ledger/movement/terrain-costs.yaml'
        self.current_policy_path.parent.mkdir(parents=True)
        self.current_terrain_codes = dict(g='grass', b='boulder', y='tree-base')
        self.enterContext(patch.object(map_editor, 'read_map_editor_source_data', return_value=self.current_terrain_codes))

    def write_movement_policy(self, blocked_tile_names, *, battle_base_cost=1):
        current_tile_rows = []
        for current_tile_name in sorted(set(MOVEMENT_TILES.values())):
            current_tile_allowed = current_tile_name not in blocked_tile_names
            current_tile_rule = dict(baseCost=1, extraCost=0, extraChanceBasisPoints=0) if current_tile_allowed else None
            battle_tile_rule = dict(current_tile_rule, baseCost=battle_base_cost) if current_tile_allowed else None
            current_tile_rows.append(dict(tileId=current_tile_name, walkable=current_tile_allowed,
                                          fp=current_tile_rule, ap=battle_tile_rule))
        current_policy_data = dict(version=4, rollTarget='destination_tile', rows=current_tile_rows)
        self.current_policy_path.write_text(yaml.safe_dump(dict(data=current_policy_data)))

    def test_battle_cost_changes_revision_without_blocking_field(self):
        self.write_movement_policy(set())
        _, initial_blocked_tiles, initial_policy_revision = map_editor.editor_movement_policy(
            self.current_server_root, 'file',
        )
        self.write_movement_policy(set(), battle_base_cost=3)
        _, updated_blocked_tiles, updated_policy_revision = map_editor.editor_movement_policy(
            self.current_server_root, 'file',
        )
        self.assertEqual(initial_blocked_tiles, updated_blocked_tiles)
        self.assertNotEqual(initial_policy_revision, updated_policy_revision)
        self.write_movement_policy(set(), battle_base_cost=0)
        with self.assertRaises(ValueError):
            map_editor.editor_movement_policy(self.current_server_root, 'file')

    def test_preview_and_revision_follow_policy_changes(self):
        current_map_surface = dict(columns=3, rows=1, blocked=[], terrainCodes=self.current_terrain_codes,
                                   terrainRows=['gby'])
        current_editor_revision = '{"generation": 1, "revisions": {}}'
        for current_input_revision in ('file', current_editor_revision):
            self.write_movement_policy({'grass'})
            _, blocked_tile_names, first_policy_revision = map_editor.editor_movement_policy(
                self.current_server_root, current_input_revision,
            )
            self.assertEqual(map_sources.field_review_blocked_cells(
                current_map_surface, blocked_terrain_names=blocked_tile_names,
            ), {(0, 0), (2, 0)})
            self.write_movement_policy(set())
            _, allowed_tile_names, next_policy_revision = map_editor.editor_movement_policy(
                self.current_server_root, current_input_revision,
            )
            self.assertEqual(allowed_tile_names, {'tree-base'})
            self.assertNotEqual(first_policy_revision, next_policy_revision)
            if current_input_revision == current_editor_revision:
                self.assertEqual(json.loads(next_policy_revision)['generation'], 1)

    def test_split_studio_reads_costs_from_map_consumer(self):
        self.write_movement_policy({'boulder'})
        lock = self.current_server_root / 'map-data.lock.yaml'
        lock.touch()
        with patch.dict(os.environ, {'SLIME_MAP_CONSUMER_LOCK': str(lock),
                                     'SLIME_SERVER_REFERENCE_ROOT': str(self.current_server_root / 'reference')}):
            blocked, digest = map_sources.field_movement_policy(self.current_server_root, self.current_terrain_codes)
            self.assertEqual(blocked, {'tree-base', 'boulder'})
            self.assertTrue(digest)
            self.current_policy_path.unlink()
            with self.assertRaises(ValueError):
                map_sources.field_movement_policy(self.current_server_root, self.current_terrain_codes)

    def test_configured_missing_or_invalid_source_does_not_fall_back(self):
        with self.assertRaises(ValueError):
            map_sources.field_movement_policy(self.current_server_root, self.current_terrain_codes)
        self.current_policy_path.write_text('data: {}')
        with self.assertRaises(ValueError):
            map_sources.field_movement_policy(self.current_server_root, self.current_terrain_codes)

    def test_changed_policy_rejects_preview_before_rendering(self):
        self.write_movement_policy({'grass'})
        _, _, previous_editor_revision = map_editor.editor_movement_policy(self.current_server_root, 'base')
        self.write_movement_policy(set())
        current_map_snapshot = self.current_server_root, [], [], {}, 'base'
        current_preview_request = dict(map='sample', revision=previous_editor_revision, cells=[], objects=[])
        with patch.object(map_editor, 'read_map_editor_snapshot', return_value=current_map_snapshot), \
                patch.object(map_editor, 'load_registered_map_review') as load_review_mock:
            with self.assertRaisesRegex(ValueError, '변경되었습니다'):
                map_editor.validate_map_editor_changes(current_preview_request)
            load_review_mock.assert_not_called()
