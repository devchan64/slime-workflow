import json
import tempfile
import unittest
from workflow.tests.retired_routes import check_retired_routes
from pathlib import Path

from workflow.common.management_catalog import load_manager_page_records


class MockValidationRetirementTests(unittest.TestCase):
    def test_retired_menu_and_real_dwpose_remain_separate(self):
        names=('mock-progress-validation','mock-dwpose-validation','mock-animate-validation')
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'menu.json'
            path.write_text(json.dumps({'pages':[{'id':name,'label':name,'path':'/old','category':'model-management','description':'old'} for name in names]}))
            ids={row['id'] for row in load_manager_page_records(path)}
        self.assertTrue(set(names).isdisjoint(ids))
        self.assertIn('dwpose-generator',ids)

    def test_old_routes_return_gone_without_legacy_dispatch(self):
        frames = ['/management/frame/' + name + suffix
                  for name in ('mock-progress-validation', 'mock-dwpose-validation', 'mock-animate-validation')
                  for suffix in ('', '/')]
        check_retired_routes(self, ['/management/assistant/mock-jobs'], get_only=frames, direct_asgi=True)
