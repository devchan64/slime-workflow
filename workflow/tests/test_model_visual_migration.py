from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from workflow.common.model_visual_migration import copy_published_model
from workflow.domains.trellis_experiment.offline_loader import TRELLIS_ID, TRELLIS_REVISION, resolve_trellis_model


class VisualMigrationTest(unittest.TestCase):
    def test_trellis_copy_switches_only_after_publication(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'trellis-image-large'
            source.mkdir()
            (source / 'pipeline.json').write_text('{}')
            (source / 'verified-manifest.json').write_text('{}')
            self.assertEqual(resolve_trellis_model(root), source)
            copy_published_model(root, 'trellis-image-large', TRELLIS_ID, TRELLIS_REVISION,
                                 ('pipeline.json', 'verified-manifest.json'))
            self.assertEqual(resolve_trellis_model(root), root / 'models/trellis-image-large')
            self.assertTrue((source / 'pipeline.json').exists())

    def test_trellis_retention_requires_identical_files_and_keeps_fallback(self):
        from workflow.common.model_visual_retention import retain_published_original
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / '.model'
            source = root / 'trellis-image-large'
            source.mkdir(parents=True)
            (source / 'pipeline.json').write_text('{}')
            (source / 'verified-manifest.json').write_text('{}')
            copy_published_model(root, 'trellis-image-large', TRELLIS_ID, TRELLIS_REVISION,
                                 ('pipeline.json', 'verified-manifest.json'))
            active = root / 'models/trellis-image-large'
            (active / 'pipeline.json').write_text('{"changed":true}')
            with self.assertRaises(ValueError):
                retain_published_original(root, 'trellis-image-large')
            self.assertTrue(source.is_dir())
            (active / 'pipeline.json').write_text('{}')
            retain_published_original(root, 'trellis-image-large')
            self.assertEqual(resolve_trellis_model(root), active)
            (active / '.catalog-migration.json').unlink()
            self.assertEqual(resolve_trellis_model(root), root.parent / '.local/model-catalog/retained/trellis-image-large/original')
