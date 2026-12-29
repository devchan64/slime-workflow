"""게임과 맵 검수에서 사용하는 이슬온 첫빛탑의 배치와 원본을 대조한다."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from workflow.build_block_map_review import build_managed_tower_visuals


class ManagedTowerVisualTests(unittest.TestCase):
    def test_first_light_tower_uses_registered_city_art(self):
        with tempfile.TemporaryDirectory() as temporary_texture_directory:
            current_texture_directory = Path(temporary_texture_directory)
            current_managed_towers = build_managed_tower_visuals(current_texture_directory)
            first_light_tower = current_managed_towers['tower-iseulon']
            self.assertIn('meadow', first_light_tower['fields'])
            self.assertEqual(first_light_tower['properties']['anchorY'], 230 / 256)
            self.assertEqual(first_light_tower['sourceSize'], [256, 256])
            self.assertEqual(first_light_tower['provenance']['managementId'], 'sprite.structures.ward-tower-iseulon')
            exported_tower_path = current_texture_directory / 'ward-tower-iseulon-main.png'
            self.assertEqual(hashlib.sha256(exported_tower_path.read_bytes()).hexdigest(), first_light_tower['provenance']['sha256'])
