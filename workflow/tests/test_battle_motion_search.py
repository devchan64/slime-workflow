"""공격자별 검색 범위와 게이트웨이 오류 구분."""
import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock, patch
from workflow.common import management_transport as transport
from workflow.domains.character_animation import sprite_sheet_editor as editor


class BattleMotionSearch(TestCase):
    def test_folder_validation(self):
        for folder in ('', 'assets/', 'assets/characters/../animations/', 'assets/sprites/monsters/registered/'):
            with self.assertRaises(ValueError):
                editor.execute_sprite_asset_command('sheet-search', {'source':'battle-motions','query':folder})

    def test_index_tracks_contents(self):
        for identifier in ['a','b','a']:
            raw = json.dumps({'animationId':identifier}).encode()
            self.assertEqual(editor._animation_index(raw)[0], identifier)

    def test_timeout_and_connection_errors_are_distinct(self):
        for error, status in [(TimeoutError(),504),(ConnectionRefusedError(),502)]:
            with self.subTest(status=status), patch.object(transport.http.client, 'HTTPConnection') as connection:
                handler = Mock(path='/management/command',command='POST',rfile=BytesIO(b'{}'),wfile=BytesIO(),
                               headers={'Content-Length':'2'},client_address=('127.0.0.1',1234))
                connection.return_value.getresponse.side_effect=error
                with patch.object(transport,'validate_management_http_request',return_value=2):
                    transport.proxy_management_request(handler,'http://127.0.0.1:8771')
                handler.send_response.assert_called_once_with(status)
                connection.return_value.request.assert_called_once()
                connection.return_value.close.assert_called_once()

    def test_only_requested_folder_is_read(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from hashlib import sha256
        raw = b'{"animationId":"monster.guard.attack"}'
        folder = 'assets/sprites/monsters/registered/guard/'
        other = folder.replace('guard', 'captain')
        image = folder+'attack-v1/sheet.png'
        metadata = folder+'attack-v1/sheet.animation.json'
        records = {prefix+'attack-v1/sheet'+extension:dict(sha256=sha256(raw).hexdigest(),managementId='sprite')
                   for prefix in [folder,other] for extension in ['.png','.animation.json']}
        with TemporaryDirectory() as tmp, patch('workflow.common.map_tile_assets.load_registered_tiles', return_value=(Path(tmp),records)), \
             patch.object(editor,'read_asset_bytes',return_value=raw) as read, patch.object(editor.card_preview,'describe',return_value=None):
            items = editor.execute_sprite_asset_command('sheet-search',{'source':'battle-motions','query':folder})['items']
            self.assertEqual([item['path'] for item in items],[image])
            read.assert_called_once_with(Path(tmp)/metadata,sha256(raw).hexdigest())

    def test_concurrent_reads_share_one_projection_per_generation(self):
        from concurrent.futures import ThreadPoolExecutor
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from threading import Barrier
        from time import sleep
        from workflow.common import actor_ledger
        key = 'assets/test.animation.json'
        calls = []

        def project(ledger):
            calls.append(ledger)
            sleep(0.03)
            return {key: {'version': (ledger/'manifest.yaml').read_text()}}

        with TemporaryDirectory() as tmp, patch('runpy.run_path',return_value={'project_ledger':project}), ThreadPoolExecutor(6) as pool:
            root = Path(tmp)
            (root/'ledger').mkdir()
            self.addCleanup(actor_ledger.projected_versions.cache_clear)
            for generation in (b'first', b'second'):
                (root/'ledger/manifest.yaml').write_bytes(generation)
                start = Barrier(6)
                def read(_):
                    start.wait(timeout=5)
                    return actor_ledger.read_asset_bytes(root/key,'version')
                self.assertEqual(list(pool.map(read, range(6))),[generation]*6)
            self.assertEqual(len(calls),2)
