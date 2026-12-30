"""리뷰가 읽는 활성 PNG는 배치 전 등록 단계부터 규격을 지킨다."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from workflow.common.asset_registrations import registration_changes
from workflow.domains.map_assets import registration


def catalog(*rows):
    return json.dumps(dict(assets=rows)).encode()


class MapSpriteSizeTests(TestCase):
    path = 'assets/billboards/stand.png'

    def test_registration_and_replacement(self):
        original = dict(path=self.path, width=512, height=512)
        registration_changes(catalog(), catalog(original))
        for width, height in [(1254, 1254), (513, 1), (1, 513)]:
            for before in [catalog(), catalog(original)]:
                with self.subTest(width=width, height=height), self.assertRaisesRegex(ValueError, '512px'):
                    registration_changes(before, catalog(dict(original, width=width, height=height)))

    def test_history_repair_and_animation(self):
        large = dict(path=self.path, width=768, height=512)
        metadata = dict(path='assets/billboards/stand.animation.json')
        retired = dict(large, source=dict(lifecycle_status='retired'))
        registration_changes(catalog(), catalog(large, metadata))
        with self.assertRaisesRegex(ValueError, '512px'):
            registration_changes(catalog(large, metadata), catalog(large))
        registration_changes(catalog(large), catalog(retired))
        registration_changes(catalog(large), catalog(large, dict(large, path='assets/art/source.png')))
        registration_changes(catalog(large), catalog(dict(large, width=256, height=256)))
        with self.assertRaisesRegex(ValueError, '512px'):
            registration_changes(catalog(), catalog(dict(large, path='assets/buildings/house.png')))

    def test_existing_oversized_png_cannot_be_attached(self):
        with TemporaryDirectory() as root:
            path = Path(root) / self.path
            path.parent.mkdir(parents=True)
            Image.new('RGBA', (513, 1)).save(path)
            image = dict(path=self.path, version='v1', width=513, height=1, sha256=sha256(path.read_bytes()).hexdigest())
            rows = {self.path: dict(image, managementId='stand')}
            request = dict(requestId='test', expectedGeneration=1, asset=dict(image=dict(image, imageId='stand')))
            with patch.object(registration, 'load_registered_tiles', return_value=(root, rows)), \
                    patch.object(registration, 'execute_content_api_request') as send:
                with self.assertRaisesRegex(ValueError, '512px'):
                    registration.register_billboard_asset(request)
                send.assert_not_called()
