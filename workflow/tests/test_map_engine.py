"""월드맵은 연결 방향을 검증하고 필드 미리보기는 기존 관문 좌표를 보존한다."""

from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from workflow.common import map_asset_sources as maps
from workflow.domains.world_map import catalog


class MapEngineTests(TestCase):
    def test_review_start_keeps_safe_center_and_skips_blocked_neighbors(self):
        center = dict(column=1, row=1)
        surface = dict(safeTown=False, startPoint=center.copy(), columns=3, rows=3)
        blocked = {(1, 1)}
        for x, y in [(1, 2), (2, 1), (1, 0), (0, 1)]:
            self.assertEqual(maps.review_character_start(surface, blocked), dict(column=x, row=y))
            blocked.add((x, y))
        with self.assertRaisesRegex(ValueError, '귀환 가능한 칸'):
            maps.review_character_start(surface, blocked)
        self.assertEqual(surface['startPoint'], center)
        self.assertEqual(maps.review_character_start(dict(surface, safeTown=True), set()), center)


    def test_world_position_rejects_boolean_coordinates_and_foreign_thumbnails(self):
        valid = dict(column=0, row=1, thumbnailId='image.ui.world-map.a')
        for change in (dict(column=False), dict(row=True), dict(thumbnailId='image.ui.world-map.b')):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '표시 항목 형식 오류'):
                catalog._display_position('a', valid | change)

    def test_shared_thumbnail_requires_explicit_owner_and_registration(self):
        owner = dict(column=0, row=0, thumbnailId='image.ui.world-map.reedhaven')
        shared = dict(column=1, row=0, thumbnailId='image.ui.world-map.reedhaven')
        nodes = dict(reedhaven=owner, waterknot=shared)
        self.assertEqual(catalog._thumbnail_owners(nodes, {'reedhaven': {}}),
                         {'reedhaven': 'reedhaven', 'waterknot': 'reedhaven'})
        with self.assertRaisesRegex(ValueError, '소유 맵 오류'):
            catalog._thumbnail_owners({'waterknot': shared}, {'reedhaven': {}})
        with self.assertRaisesRegex(ValueError, '누락 .*reedhaven'):
            catalog._thumbnail_owners(nodes, {})
        with self.assertRaisesRegex(ValueError, '미사용 .*waterknot'):
            catalog._thumbnail_owners(nodes, {'reedhaven': {}, 'waterknot': {}})
        for invalid in ('image.ui.world-map.stonewarm', [], None):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, '표시 항목 형식 오류'):
                catalog._display_position('waterknot', dict(shared, thumbnailId=invalid))

    def test_dedicated_thumbnail_never_falls_back_to_shared_art(self):
        nodes = dict(waterknot=dict(column=0, row=0, thumbnailId='image.ui.world-map.waterknot'))
        self.assertEqual(catalog._thumbnail_owners(nodes, {'waterknot': {}}), {'waterknot': 'waterknot'})
        with self.assertRaisesRegex(ValueError, '누락 .*waterknot'):
            catalog._thumbnail_owners(nodes, {'reedhaven': {}})

    def world(self, direction='east', row=0, reverse='west', **link):
        nodes = dict(a=dict(column=0, row=0), b=dict(column=4, row=row))
        sources = {
            'world-map.yaml': dict(version=1, maps=nodes),
            'field_waypoints/a.yaml': dict(connections=[dict(id='out', target='b', direction=direction, **link)]),
            'field_waypoints/b.yaml': dict(connections=[dict(id='back', target='a', direction=reverse)]),
        }
        thumbnails = {}
        for name, node in nodes.items():
            node['thumbnailId'] = 'image.ui.world-map.' + name
            sources[f'map_names/{name}.yaml'] = dict(ko=name, en=name)
            thumbnails[name] = dict(managementId=node['thumbnailId'], version=1, sha256=name,
                                    width=256, height=256, path=name + '.png')
        assets = [(Mock(), {})] + [(Path(item['path']), item) for item in thumbnails.values()]
        with (patch.object(catalog, 'load_registered_tiles', return_value=(None, {})),
              patch.object(catalog, 'load_review_map_identifiers', return_value=([], list(nodes))),
              patch.object(catalog, 'read_registered_map_data', side_effect=lambda path, *_: sources[path]),
              patch.object(catalog, 'resolve_registered_asset', side_effect=assets),
              patch.object(catalog.yaml, 'load', return_value=dict(schema_version=1, maps=thumbnails))):
            return catalog.build_world_asset_catalog()['maps']

    def test_world_links_allow_gaps_and_resolve_reverse_ids(self):
        a, b = self.world()
        self.assertEqual(a['connections'][0]['targetWaypointId'], 'back')
        self.assertEqual(b['connections'][0]['targetWaypointId'], 'out')

    def test_world_rejects_invalid_links_before_coordinate_mismatch(self):
        with self.assertRaisesRegex(ValueError, '연결 대상·방향'):
            self.world(direction='unknown')
        with self.assertRaisesRegex(ValueError, '상대 웨이포인트 누락'):
            self.world(reverse='north')
        with self.assertRaisesRegex(ValueError, '상대 웨이포인트 불일치'):
            self.world(row=1, targetWaypointId='wrong')
        with self.assertRaisesRegex(ValueError, '표시 좌표와 이동 방향'):
            self.world(row=1)

    def field_gate(self, direction, offset):
        sources = {
            'map_names/a.yaml': dict(ko='A'),
            'map_names/b.yaml': dict(ko='B'),
            'map_spawns/a.yaml': dict(startPoint=dict(column=3, row=2), safeRadius=1),
            'terrain/maps/a.yaml': dict(columns=6, rows=4, blocked=[]),
            'field_tiles/a.yaml': dict(rows=['gggggg'] * 4),
            'field_tiles/codes.yaml': dict(g='grass'),
            'field_waypoints/a.yaml': dict(connections=[dict(direction=direction, edgeOffset=offset, target='b')]),
        }
        with (patch.object(maps, 'load_registered_tiles', return_value=(None, {})),
              patch.object(maps, 'field_movement_policy', return_value=(frozenset(), None)),
              patch.object(maps, 'load_review_map_identifiers', return_value=([], ['a'])),
              patch.object(maps, 'read_registered_map_data', side_effect=lambda path, *_: sources.get(path, {})),
              patch.object(maps, 'normalize_field_surface_data'),
              patch.object(maps, 'validate_map_cliff_texture'),
              patch('workflow.common.guard_center_assets.load_guard_center_visuals', return_value=({}, []))):
            return maps.build_registered_map_review('a')['connections'][0]

    def test_review_preserves_water_below_road_deck(self):
        from slime_engine.terrain_costs import field_tile_at

        rows = ['gwst', 'gwwg']
        codes = dict(g='grass', w='water', s='stone', t='tree-base')
        bridge = dict(start=dict(column=2, row=0), end=dict(column=0, row=0), elevation=1)
        surface = dict(columns=4, rows=2, terrainRows=rows, terrainCodes=codes,
                       blocked=[[1, 0]], bridges=[bridge])
        self.assertEqual(maps.field_review_blocked_cells(surface), {(3, 0), (1, 1), (2, 1)})
        tiles = [field_tile_at(surface, rows, codes, dict(column=x, row=0)) for x in range(3)]
        self.assertEqual(tiles, ['grass', 'road', 'stone'])
        self.assertEqual(surface['blocked'], [[1, 0]])
        self.assertEqual(surface['terrainRows'][0], 'gwst')

    def test_preview_preserves_unknown_direction_and_uses_east_edge(self):
        for direction, expected in [('north', (3, 0)), ('south', (3, 3)), ('west', (0, 2)),
                                    ('east', (5, 2)), ('unknown', (5, 2))]:
            with self.subTest(direction=direction):
                gate = self.field_gate(direction, 'center')
                self.assertEqual((gate['column'], gate['row']), expected)
                self.assertEqual(gate['direction'], direction)
        for offset in (True, -1, 4, '2'):
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, '관문 좌표 오류'):
                self.field_gate('east', offset)
