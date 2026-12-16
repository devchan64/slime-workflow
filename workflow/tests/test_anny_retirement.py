"""해부학 기준점 기능 폐기와 공유 ANNY 보존을 검증한다."""
import json
import tempfile
import unittest
from workflow.tests.retired_routes import check_retired_routes
from pathlib import Path
from workflow.common.management_gateway import MANAGEMENT_SERVICE_COMMANDS, resolve_management_command

class AnnyRetirementTests(unittest.TestCase):
    def test_retired_commands_and_shared_service(self):
        self.assertNotIn('anny',MANAGEMENT_SERVICE_COMMANDS)
        self.assertIn('kimodo',MANAGEMENT_SERVICE_COMMANDS)
        for current_command_name in ('anny-preview','anny-render','history','resume','status'):
            with self.assertRaisesRegex(ValueError,'폐기'):
                resolve_management_command('anny',current_command_name,{})

    def test_previous_routes_return_gone_without_build(self):
        check_retired_routes(self, [
            '/anny-attributes/render',
            '/management/frame/anny-attributes/',
            '/management/?tool=anny-attribute-renderer',
        ], direct_asgi=True)

    def test_stale_menu_and_shared_viewer(self):
        from workflow.common.management_catalog import load_manager_page_records
        with tempfile.TemporaryDirectory() as current_temp_name:
            current_menu_path=Path(current_temp_name)/'menu.json'
            current_menu_path.write_text(json.dumps({'pages':[{'id':'anny-attribute-renderer','label':'폐기','path':'/anny-attributes/','category':'animation-tool','description':'폐기'}]}))
            self.assertNotIn('anny-attribute-renderer',[current_page_record['id'] for current_page_record in load_manager_page_records(current_menu_path)])
        current_repository_root=Path(__file__).resolve().parents[2]
        self.assertFalse((current_repository_root/'gui/ui/anny/anny-mesh-viewer.js').exists())
        self.assertFalse((current_repository_root/'workflow/domains/anny/anny_attributes.py').exists())
