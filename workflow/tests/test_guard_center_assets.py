"""게임과 맵 검수에서 경비센터의 도시별 소유권을 보존한다."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import yaml

from workflow.common.guard_center_assets import load_guard_center_visuals


class GuardCenterAssetsTests(unittest.TestCase):
    def setUp(self):
        self.cities = {'iseulon': 'iseulon', 'grainstead': 'wood'}
        self.styles = {}
        for style, version in [('iseulon', 'main'), ('wood', 'v1')]:
            self.styles[style] = dict(path=f'assets/buildings/guard-center-{style}-{version}.png',
                                      anchorX=.5, anchorY=.8, displayWidth=96, offsetX=0, offsetY=0)

    def load(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / 'guard-centers.yaml'
            source.write_text(yaml.safe_dump(dict(schema_version=1, cities=self.cities, styles=self.styles)))
            with patch('workflow.common.guard_center_assets.resolve_registered_asset', return_value=(source, {})):
                return load_guard_center_visuals((Path(folder), {}))[0]

    def test_city_and_shared_images_can_coexist(self):
        styles = self.load()['styles']
        self.assertEqual(styles['iseulon']['image'], '/management/map-assets/structures/guard-center-iseulon-main.png')
        self.assertEqual(styles['wood']['image'], '/management/map-assets/structures/guard-center-wood-v1.png')

    def test_city_cannot_use_another_city_image(self):
        self.cities['grainstead'] = 'iseulon'
        with self.assertRaises(ValueError):
            self.load()

    def test_city_cannot_redirect_the_asset_path(self):
        self.styles['iseulon']['path'] = 'assets/buildings/guard-center-grainstead-main.png'
        with self.assertRaises(ValueError):
            self.load()
