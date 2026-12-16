from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from workflow.common.management_asgi import build_management_application


class ChatMediaTests(TestCase):
    def test_only_local_owner_can_read_media_in_output_tree(self):
        root = Path(__file__).resolve().parents[2] / '.tmp/test'
        root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=root) as tmp, patch.dict('os.environ'):
            folder = Path(tmp)
            image = folder / '결과 #1.png'
            image.write_bytes(b'\x89PNG\r\n\x1a\n')
            link = folder / 'link.png'
            link.symlink_to(image)
            text = folder / 'notes.txt'
            text.write_text('private')
            app = build_management_application(SimpleHTTPRequestHandler, folder, folder/'source.json', 8770, [])
            with TestClient(app, base_url='http://localhost:8770', client=('127.0.0.1', 12345)) as client, \
                    patch('workflow.domains.hermes_agent.project_chat.require_local_peers') as owner:
                def get(file, **headers):
                    return client.get('/management/assistant/hermes-media', params={'path':str(file)}, headers=headers)

                response = get(image)
                owner.assert_called_once_with([(12345, 8770)])
                self.assertEqual(response.content, image.read_bytes())
                self.assertEqual(response.headers['content-type'], 'image/png')
                self.assertEqual(get(image, Range='bytes=0-3').content, b'\x89PNG')
                for bad in (link, text, folder/'missing.png', folder/'..'/folder.name/image.name, '/etc/passwd'):
                    self.assertEqual(get(bad).status_code, 404)
                self.assertEqual(get(image, **{'Sec-Fetch-Site':'cross-site'}).status_code, 403)
                owner.side_effect = ValueError
                self.assertEqual(get(image).status_code, 403)
