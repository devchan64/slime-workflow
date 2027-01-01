"""검수 번들에서 측정한 결과와 MCP 공개 범위를 함께 검증한다."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from workflow.domains.map_assets.shadow_review import review_catalog
from workflow.domains.hermes_agent.asset_observer import read_hermes_billboard_catalog


class ShadowReviewTests(unittest.TestCase):
    def test_static_review_and_mcp(self):
        with TemporaryDirectory() as root, patch.dict(os.environ, {'SLIME_ASSETS_ROOT': root}):
            path = Path(root) / 'sample.png'
            Image.new('RGBA', (80, 100), 'green').save(path)
            properties = dict(displayHeight=100, anchorX=0, anchorY=0,
                              billboardAnchorMode='tile-intersection',
                              groundFootprintColumns=1, groundFootprintRows=1,
                              shadowOffsetColumn=0, shadowOffsetRow=0, shadowScaleX=1, shadowScaleY=1,
                              shadowCoordinateVersion=2, shadowSizeVersion=2)
            row = dict(texture='sample', image=str(path), properties=properties, name='나무', category='props')
            payload = {'shadowTextures': ['sample']}
            catalog = review_catalog(payload, lambda _: dict(assets=[row], revision='r1'))
            review = catalog['assets'][0]['shadowReview']
            self.assertEqual(review['visibleWidth'], 40)
            self.assertGreater(review['shadowWidth'], 0)
            self.assertTrue(review['visualReviewRequired'])
            review['private'] = str(path)
            with patch('workflow.common.management_gateway.execute_management_command', return_value=catalog) as gateway:
                result = read_hermes_billboard_catalog(payload)
            self.assertEqual(gateway.call_args.args[2], payload)
            self.assertNotIn(root, str(result))
            self.assertEqual(result['items'][0]['shadowReview']['widthRatio'], review['widthRatio'])

    def test_invalid_or_missing_targets(self):
        for keys in ([], ['a', 'a'], ['missing'], ['a'] * 21, 'a'):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                review_catalog({'shadowTextures': keys}, lambda _: dict(assets=[]))

    def test_ordinary_catalog_unchanged(self):
        self.assertEqual(review_catalog({'category': 'props'}, dict), {'category': 'props'})

    def test_fingerprint_is_per_asset_and_condition(self):
        with TemporaryDirectory() as root, patch.dict(os.environ, {'SLIME_ASSETS_ROOT': root}):
            path = Path(root) / 'sample.png'
            Image.new('RGBA', (80, 100), 'green').save(path)
            props = dict(anchorX=.5, anchorY=1, displayHeight=100, shadowSizeVersion=2,
                         shadowOffsetColumn=0, shadowOffsetRow=0, shadowScaleX=1, shadowScaleY=1)
            row = dict(texture='sample', image=str(path), properties=props, name='샘플', category='props')
            settings = {'points': [{'x': 12.5, 'y': 99.5}]}
            payload = {'shadowTextures': ['sample'], 'shadowOptions': {'sample': settings}}

            def inspect(revision):
                return review_catalog(payload, lambda _: dict(assets=[dict(row)], revision=revision))

            report = inspect('r1')['assets'][0]['shadowReview']
            settings['reviewedFingerprint'] = report['fingerprint']
            confirmed = inspect('r2')
            self.assertEqual(confirmed['unverifiedTextures'], [])
            settings['rotation'] = 1
            self.assertEqual(inspect('r2')['unverifiedTextures'], ['sample'])
            settings['rotation'] = 0
            props['shadowScaleY'] = .5
            self.assertEqual(inspect('r2')['unverifiedTextures'], ['sample'])
            props['shadowScaleY'] = 1
            Image.new('RGBA', (80, 100), 'red').save(path)
            self.assertEqual(inspect('r2')['unverifiedTextures'], ['sample'])
            with patch('workflow.common.management_gateway.execute_management_command', return_value=confirmed):
                page = read_hermes_billboard_catalog({**payload, 'offset': 1})
                self.assertEqual(page['unverifiedTextures'], ['sample'])
                self.assertEqual(page['items'], [])

    def test_invalid_conditions_fail_before_loading(self):
        for settings in ({'rotation': 4}, {'points': []}, {'points': [{'x': True, 'y': 0}]},
                         {'terrain': {'kind': 'town', 'elevations': [[0], []], 'position': {'column':0,'row':0}}}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                review_catalog({'shadowTextures':['a'], 'shadowOptions':{'a':settings}}, self.fail)

    def test_database_shadow_patch_preserves_anchor(self):
        from workflow.domains.map_assets import database_editor as editor
        properties = dict(anchorX=-1, anchorY=2.375, displayHeight=620, billboardAnchorMode='tile-intersection',
                          groundFootprintColumns=6, groundFootprintRows=2, billboardBlocksMovement=True,
                          shadowOffsetColumn=0, shadowOffsetRow=0, shadowScaleX=1, shadowScaleY=1,
                          shadowSizeVersion=2, shadowCoordinateVersion=2)
        request = {'revision':'{"sample":1}', 'changes':[{'texture':'sample','values':{'shadowOffsetRow':.135}}]}
        record = dict(revision=1, properties=properties, metadata={'mapReferences':[]})
        with TemporaryDirectory() as root, patch.object(editor,'EDITOR_STORAGE_DIRECTORY',Path(root)), \
                patch.object(editor,'execute_content_api_request',return_value=record):
            result = editor.preview_database_editor_changes(request)
            self.assertEqual(result['changes'][0]['after'], {**properties,'shadowOffsetRow':.14})
