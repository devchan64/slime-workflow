import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import head_front_mapping as mapping


class MappingCacheTests(unittest.TestCase):
    def test_invalidated_before_loading(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            trial = mapping.review.trial
            inputs = root / trial.INPUTS
            depth = inputs / trial.DEPTH / trial.head_sheet.ARCHIVE
            depth.parent.mkdir(parents=True)
            (inputs / mapping.frozen_review.REFERENCE).write_bytes(b"reference")
            depth.write_bytes(b"original")
            archive = root / mapping.ARCHIVE
            archive.write_bytes(b"mapped")
            record = mapping.identity(depth.read_bytes(), archive.read_bytes())
            (root / mapping.CACHE_RECORD).write_text(json.dumps(record))
            with patch.object(mapping, "_fields") as load:
                mapping.load_fields(root, archive)
                load.assert_called_once()
                load.reset_mock()
                for raw, saved in [(b"new", b"mapped"), (b"original", b"modified")]:
                    depth.write_bytes(raw)
                    archive.write_bytes(saved)
                    with self.assertRaisesRegex(ValueError, "매핑 캐시"):
                        mapping.load_fields(root, archive)
                archive.write_bytes(b"mapped")
                with (
                    patch.object(mapping, "MAPPING_VERSION", -1),
                    self.assertRaises(ValueError),
                ):
                    mapping.load_fields(root, archive)
                load.assert_not_called()
