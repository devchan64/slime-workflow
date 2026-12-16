"""발행된 캐릭터 원장을 복제해 편집기에서 워커로 넘기는 실제 등록 행을 검사한다."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from workflow.common.actor_ledger import read_asset_bytes
from workflow.common.asset_registrations import SERVICE_ROOT
from workflow.domains.character_animation.anchor_assets import apply_registered_anchor_document


class RegistrationDeliveryTests(unittest.TestCase):
    @unittest.skipUnless((SERVICE_ROOT/'ledger/manifest.yaml').exists()
                         and (SERVICE_ROOT.parent/'slime-frontend/sprite-assets.lock.yaml').exists(),
                         '공개 에셋 원장과 소비자 잠금이 필요합니다.')
    def test_anchor_delivery_uses_only_the_registered_sheet(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)/'slime-assets'
            shutil.copytree(SERVICE_ROOT/'ledger', root/'ledger')
            frontend = root.parent/'slime-frontend'
            frontend.mkdir()
            shutil.copy2(SERVICE_ROOT.parent/'slime-frontend/sprite-assets.lock.yaml', frontend)
            image = Path('assets/characters/default/animations/light-leather/boxing/boxing-v1.png')
            (root/image).parent.mkdir(parents=True)
            shutil.copy2(SERVICE_ROOT/image, root/image)
            metadata = image.with_suffix('.animation.json')
            record = json.loads(read_asset_bytes(root/metadata))
            source = {'animationId':record['animationId'], 'animationVersion':record['version'],
                      'sheets':[{'image':image.name, 'sha256':sha256((root/image).read_bytes()).hexdigest()}]}
            history = root.parent/'history'
            history.mkdir()
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT':str(root)}):
                apply_registered_anchor_document(
                    {'source':source, 'coordinateMode':'anchor', 'frames':record['frames']}, history)
            delivery = json.loads((root/'.local/content-ledger/sprite-ready.json').read_bytes())
            for field in ('registrations', 'previousRegistrations'):
                self.assertCountEqual([entry['path'] for entry in delivery[field]], [str(image),str(metadata)])
            self.assertFalse((root/metadata).exists())
            self.assertEqual(len(json.loads((history/'before/paths.json').read_bytes())), 2)
