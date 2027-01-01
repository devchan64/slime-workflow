"""발행 맵과 그림자 검수의 참조·지문·MCP 경계를 대조한다."""
from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

from workflow.domains.hermes_agent.asset_observer import read_hermes_billboard_catalog
from workflow.domains.map_assets.shadow_review import review_catalog


class TerrainReviewTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        environment = patch.dict(os.environ, SLIME_ASSETS_ROOT=folder.name)
        environment.start()
        self.addCleanup(environment.stop)
        image = root / 'post.png'
        Image.new('RGBA', (100, 100), 'green').save(image)
        path = 'assets/maps/field_tiles/meadow.yaml'
        source = root / path
        source.parent.mkdir(parents=True)
        source.write_text(yaml.safe_dump(dict(data=dict(objects=[
            dict(id='a', textureKey='post', position=dict(column=1, row=1)),
            dict(id='b', textureKey='post', position=dict(column=2, row=2)),
        ]))))
        self.terrain = root / 'assets/maps/terrain/maps/meadow.yaml'
        self.terrain.parent.mkdir(parents=True)
        self.set_heights([[1,1,1], [1,0,1], [1,1,1]])
        self.row = dict(texture='post', name='기둥', category='props', image=str(image),
                        maps=[dict(path=path, texture_key_occurrences=2)],
                        properties=dict(displayHeight=100, anchorX=0, anchorY=.1,
                                        billboardAnchorMode='tile-intersection', shadowCoordinateVersion=2,
                                        shadowSizeVersion=2, shadowScaleX=2, shadowScaleY=2))
        self.options = dict(mapPlacements=True, previewSurfaces=True, points=[dict(x=50, y=99.5)])
        self.request = dict(shadowTextures=['post'], shadowOptions=dict(post=self.options))

    def set_heights(self, heights):
        self.terrain.write_text(yaml.safe_dump(dict(data=dict(elevations=heights))))

    def inspect(self):
        return review_catalog(self.request, lambda _: dict(revision='r1', assets=[deepcopy(self.row)]))

    def test_actual_maps_and_public_measurements(self):
        result = self.inspect()
        review = result['assets'][0]['shadowReview']
        report = review['placementReview']
        self.assertEqual(report['lostCount'], 2)
        self.assertEqual(report['placements'][0]['directions'][0]['elevationPoints'], [1])
        self.assertEqual(report['placements'][1]['directions'][0]['boundaryPoints'], [1])
        with patch('workflow.common.management_gateway.execute_management_command', return_value=result):
            public = read_hermes_billboard_catalog(self.request)['items'][0]['shadowReview']
            self.assertNotIn('previewSurfaces', public)
            self.assertEqual(public['placementReview'], report)
            report['placements'][0]['directions'].pop()
            with self.assertRaises(ValueError):
                read_hermes_billboard_catalog(self.request)
        self.set_heights([[0,0,0]] * 3)
        self.options['reviewedFingerprint'] = review['fingerprint']
        updated = self.inspect()['assets'][0]['shadowReview']
        self.assertNotEqual(review['fingerprint'], updated['fingerprint'])
        self.assertTrue(updated['visualReviewRequired'])
        self.assertEqual(updated['placementReview']['lostCount'], 1)

    def test_missing_references_are_not_flat(self):
        self.row['maps'][0]['texture_key_occurrences'] = 3
        with self.assertRaises(ValueError):
            self.inspect()
        self.row['maps'][0]['path'] = 'assets/maps/../other.yaml'
        with self.assertRaises(ValueError):
            self.inspect()
        self.row['maps'] = []
        result = self.inspect()['assets'][0]['shadowReview']
        self.assertEqual(result['placementReview']['placements'], [])
        self.assertTrue(result['visualReviewRequired'])

    def test_invalid_placement_mode(self):
        for options in (dict(mapPlacements=1), dict(mapPlacements=True, terrain={}), dict(previewSurfaces=True)):
            with self.assertRaises(ValueError):
                review_catalog(dict(shadowTextures=['post'], shadowOptions=dict(post=options)), self.fail)


class WallReviewTests(unittest.TestCase):
    def test_mcp_wall_measurements(self):
        from workflow.domains.hermes_agent.asset_observer import public_wall_review
        placements = [dict(map='town', id='a', column=20, row=10), dict(map='town', id='b', column=23, row=11)]
        directions = [dict(rotation=r, sampleCount=63, overlapSamples=10, seamOpacity=.2, lostPoints=[])
                      for r in range(4)]
        join = dict(map='town', leftId='a', rightId='b', turn=1, directions=directions)
        report = dict(joins=[join], issueCount=0)
        self.assertEqual(public_wall_review(report, placements), report)
        for invalid in [dict(overlapSamples=21), dict(lostPoints=[64]), dict(seamOpacity=float('nan')),
                        dict(rotation=True), dict(sampleCount=61), dict(lostPoints=[1])]:
            broken = deepcopy(report)
            broken['joins'][0]['directions'][0].update(invalid)
            with self.assertRaises(ValueError):
                public_wall_review(broken, placements)
        join['rightId'] = 'absent'
        with self.assertRaises(ValueError):
            public_wall_review(report, placements)
