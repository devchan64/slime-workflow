from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from workflow.common.management_asgi import build_management_application
from workflow.domains.map_assets.database_client import ContentAPIError

ORIGIN = 'http://127.0.0.1:8770'
PAGE = '/management/frame/story-editor/'
API = '/management/assistant/story-'
PREVIEW = API + 'preview'
HEADERS = {'Origin': ORIGIN, 'Sec-Fetch-Site': 'same-origin'}


class StoryAccessTest(TestCase):
    def setUp(self):
        self.app = build_management_application(object, Path.cwd(), Path('gui'), 8770, {})
        self.client = TestClient(self.app, base_url=ORIGIN, client=('127.0.0.1', 50001))
        self.addCleanup(self.client.close)

    def test_local_editor_and_nested_stage(self):
        for path in (PAGE, PAGE.rstrip('/'), PAGE + '?storyStage=1'):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn("frame-ancestors 'self'", response.headers['content-security-policy'])
            self.assertEqual(response.headers['cross-origin-resource-policy'], 'same-origin')
            self.assertIn('no-store', response.headers['cache-control'])

    def test_private_get_routes(self):
        for path in (PAGE, API+'episode/CS-GARAM-EP01', API+'image/example', API+'music/example'):
            for headers in ({'Sec-Fetch-Site': 'cross-site'}, {'Sec-Fetch-Site': 'same-site'},
                            {'Origin': 'null'}, {'Host': 'other.invalid:8770'}, {'Host': 'localhost:8000'}):
                self.assertEqual(self.client.get(path, headers=headers).status_code, 403)
        with TestClient(self.app, base_url=ORIGIN, client=('192.0.2.1', 50001)) as remote:
            self.assertEqual(remote.get(PAGE).status_code, 403)

    @patch('workflow.common.story_preview.request_story_preview')
    def test_preview_source_and_limits(self, preview):
        for headers in ({}, {'Origin': 'null'}, {'Origin': 'http://localhost:8770'},
                        {'Origin': ORIGIN, 'Sec-Fetch-Site': 'cross-site'}):
            self.assertEqual(self.client.post(PREVIEW, headers=headers, json={}).status_code, 403)
        for data, status in [('[]', 422), ('{"a":1,"a":2}', 422), ('['*1500, 422), (' '*500001, 413)]:
            response = self.client.post(PREVIEW, headers={**HEADERS, 'Content-Type':'application/json'}, content=data)
            self.assertEqual(response.status_code, status)
        preview.assert_not_called()
        preview.return_value = {'scenes': []}
        self.assertEqual(self.client.post(PREVIEW, headers=HEADERS, json={'catalog':True}).json(), {'scenes':[]})

    @patch('workflow.common.story_preview.request_story_preview')
    def test_private_errors(self, preview):
        for error in (OSError('/private/path/file'), RuntimeError('internal'),
                      ContentAPIError(500, 'internal'), ContentAPIError(422, '{"detail":"/private/path/file"}')):
            preview.side_effect = error
            response = self.client.post(PREVIEW, headers=HEADERS, json={})
            self.assertEqual(response.status_code, 502)
            self.assertNotIn('private', response.text)
            self.assertNotIn('internal', response.text)
        preview.side_effect = ContentAPIError(422, '{"detail":"대본 3행 확인"}')
        response = self.client.post(PREVIEW, headers=HEADERS, json={})
        self.assertEqual(response.json(), {'error':'대본 3행 확인'})

    def test_episode_frame_diagnostic_and_recovery(self):
        from tempfile import TemporaryDirectory
        from workflow.common.story_episode import production_frames

        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'illustrations/00-prologue.md'
            path.parent.mkdir()
            key = 'cs-garam-ep00-art-058'
            path.write_text(f'### art-058\n\n`{key}-main`\n\n통로\n', encoding='utf-8')
            with patch('workflow.common.story_episode.episode_review', side_effect=lambda _: production_frames(root)):
                url = API + 'episode/CS-GARAM-EP01'
                response = self.client.get(url)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()['code'], 'invalid_frame')
                for part in ('00-prologue.md', '1행', key, '-main'):
                    self.assertIn(part, response.json()['error'])
                self.assertNotIn(folder, response.text)
                path.write_text(f'### art-058\n\n`{key}` · `{key}-main`\n\n통로\n', encoding='utf-8')
                self.assertEqual(self.client.get(url).json(), {key: '통로'})

    def test_episode_errors_hide_raw_details(self):
        from subprocess import TimeoutExpired
        for exc, status in [(TimeoutExpired('secret', 60), 504), (OSError('secret'), 500), (ValueError('secret'), 422)]:
            with patch('workflow.common.story_episode.episode_review', side_effect=exc):
                response = self.client.get(API + 'episode/CS-GARAM-EP01')
                self.assertEqual(response.status_code, status)
                self.assertNotIn('secret', response.json()['error'])


class PublishedPictureTest(TestCase):
    def test_replaced_bytes_are_checked_on_every_request(self):
        from hashlib import sha256
        import json
        from tempfile import TemporaryDirectory
        from workflow.common.story_preview import published_image

        key = 'cs-garam-ep01-art-093-main'
        filename = f'assets/story/illustrations/garam/ep01-footprints/{key}.webp'
        with TemporaryDirectory() as folder, patch.dict('os.environ', {'SLIME_ASSETS_ROOT': folder + '/slime-assets'}):
            root = Path(folder)
            image = root / 'slime-assets' / filename
            release = root / 'slime-server/ledger/story/garam-main.json'
            catalog = root / 'slime-assets/ledger/catalog/story-garam-ep01.yaml'
            for path in (image, release, catalog):
                path.parent.mkdir(parents=True, exist_ok=True)
            for content in (b'first', b'replacement'):
                image.write_bytes(content)
                item = dict(path=filename, sha256=sha256(content).hexdigest())
                release.write_text(json.dumps({'assets': {key: item}}))
                catalog.write_text(json.dumps({'registrations': [
                    dict(item, managementId='image.backend.story.cs-garam-ep01-art-093', version='main')]}))
                self.assertEqual(published_image(key), content)
            image.write_bytes(b'stale')
            with self.assertRaisesRegex(ValueError, '해시'):
                published_image(key)
            catalog.write_text('registrations: []')
            with self.assertRaisesRegex(ValueError, '등록 원장'):
                published_image(key)
            self.assertIsNone(published_image('cs-garam-ep01-art-093-v1'))
