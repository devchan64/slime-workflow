import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from workflow.common.management_catalog import (
    DEFAULT_PAGE_RECORDS, NATIVE_MANAGEMENT_APPLICATIONS, load_manager_page_records,
)


class QwenBuildingRetirementTests(unittest.TestCase):
    def test_stale_menu_cannot_restore_retired_building_page(self):
        retired = 'building-generator'
        self.assertNotIn(retired, NATIVE_MANAGEMENT_APPLICATIONS)
        self.assertNotIn(retired, {row['id'] for row in DEFAULT_PAGE_RECORDS})
        old_page = dict(id=retired, label='Qwen 2.1 건물 생성기', path='/building-generator/',
                        category='image-generation', description='이전 메뉴', uiMode='archive')
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'manager-source.json'
            source.write_text(json.dumps({'pages': [old_page]}))
            ids = {row['id'] for row in load_manager_page_records(source)}
        self.assertNotIn(retired, ids)
        self.assertIn('minimax-h3-building-generator', ids)
        self.assertIn('building-editor', ids)
