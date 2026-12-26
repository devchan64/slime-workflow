"""두 자리 고도 원본과 기존 문자열 맵의 호환성을 확인한다."""
import unittest
from workflow.common.map_asset_sources import normalize_field_surface_data

class MapElevationLimitTests(unittest.TestCase):
    def test_numeric_height_roundtrip(self):
        current_map_record=dict(columns=3,rows=1,elevations=[[10,19,20]],terrainMovementVersion=2)
        normalize_field_surface_data(current_map_record)
        self.assertEqual(current_map_record['elevations'],[[10,19,20]])

    def test_legacy_height_compatibility(self):
        current_map_record=dict(columns=3,rows=1,elevations=['019'],terrainMovementVersion=2)
        normalize_field_surface_data(current_map_record)
        self.assertEqual(current_map_record['elevations'],[[0,1,9]])

    def test_invalid_height_rejected(self):
        for current_invalid_value in (21,-1,True,20.0,'20'):
            with self.subTest(value=current_invalid_value), self.assertRaises(ValueError):
                normalize_field_surface_data(dict(columns=1,rows=1,elevations=[[current_invalid_value]],terrainMovementVersion=2))

    def test_failed_movement_validation_keeps_original_rows(self):
        for change in (dict(terrainMovementVersion=1), dict(ramps=[{}]), dict(elevationTiles=[{}])):
            field = dict(columns=2, rows=1, elevations=['09'], terrainMovementVersion=2)
            field.update(change)
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    normalize_field_surface_data(field)
                self.assertEqual(field['elevations'], ['09'])

    def test_field_preview_does_not_coerce_version_two_numeric_strings(self):
        from workflow.domains.map_assets.editor import preview_field_elevations

        field = dict(columns=2, rows=1, elevations=[['1', 2]])
        self.assertEqual(preview_field_elevations(field), [[1, 2]])
        with self.assertRaises(ValueError):
            preview_field_elevations(dict(field, terrainMovementVersion=2))

    def test_overlapping_bridge_rejected_without_converting_source(self):
        from workflow.domains.map_assets.editor import preview_field_elevations

        bridge = dict(id='crossing', start=dict(column=0, row=0), end=dict(column=2, row=0), elevation=2)
        field = dict(columns=3, rows=1, elevations=['202'], terrainMovementVersion=2,
                     bridges=[bridge, dict(bridge, id='other')])
        for check in (normalize_field_surface_data, preview_field_elevations):
            with self.subTest(check=check.__name__), self.assertRaisesRegex(ValueError, '겹칩니다'):
                check(field)
            self.assertEqual(field['elevations'], ['202'])
