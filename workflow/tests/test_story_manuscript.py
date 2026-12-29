"""스토리 편집기에서 채택 원고와 가람편 실행 대본을 분리한다."""
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from workflow.common.management_asgi import build_management_application


class StoryManuscriptTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict('os.environ', {'SLIME_ASSETS_ROOT': str(root / 'slime-assets')}))
        self.folder = root / 'slime-lore/world/character-story/meari'
        self.folder.mkdir(parents=True)
        app = build_management_application(SimpleHTTPRequestHandler, root, root/'source.json', 8770, [])
        self.client = self.enterContext(TestClient(app, base_url='http://127.0.0.1:8770', client=('127.0.0.1', 12345)))
        self.url = '/management/assistant/story-manuscript/'

    def test_only_adopted_manuscripts_in_reading_order(self):
        for name in ['stairs-main.md', 'channels-main.md', 'part-00-main.md', 'pacing-main.md']:
            (self.folder / name).write_text('# 제목\n\n문서 버전: main\n')
        (self.folder / 'scenario-main.md').write_text(
            '# 메아리\n\n문서 버전: main\n[5장](stairs-main.md) [8장](channels-main.md)')
        review = self.folder / 'scenario-r1.md'
        review.write_text('검수본')
        (self.folder / 'hidden-main.md').symlink_to(review)
        response = self.client.get(self.url + 'meari')
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertEqual([doc['name'] for doc in response.json()], [
            'scenario-main.md', 'part-00-main.md', 'stairs-main.md', 'channels-main.md', 'pacing-main.md'])

    def test_saenyeok_and_legacy_key_read_the_same_adopted_story(self):
        folder = self.folder.parent / 'saenyeok'
        folder.mkdir()
        (folder / 'scenario-main.md').write_text('# 새녘\n\n문서 버전: main\n')
        for key in ('saenyeok', 'mimyeong'):
            response = self.client.get(self.url + key)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()[0]['title'], '새녘')

    def test_unknown_missing_or_unapproved_story_is_not_read(self):
        (self.folder / 'scenario-main.md').write_text('# 검수본\n문서 버전: r1')
        for key in ['garam', 'reviews', 'meari', 'signa']:
            self.assertEqual(self.client.get(self.url + key).status_code, 404)

    def test_manuscripts_require_the_same_local_origin_as_the_editor(self):
        response = self.client.get(self.url + 'signa', headers={'Sec-Fetch-Site': 'cross-site'})
        self.assertEqual(response.status_code, 403)


class RenamedTitleTests(TestCase):
    def test_only_the_registered_name_can_change(self):
        from workflow.common.story_episode import renamed_scene_title

        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'cast').mkdir()
            (root / 'cast/garam-character-names-main.md').write_text('| 도윤 | 카일 | `npc-key-figures/kyle/` |\n')
            args = (root, 'scenes/CS-GARAM-SC0059.md', '# CS-GARAM-SC0059 도윤의 이름')
            titles = {'CS-GARAM-SC0059': '도윤의 이름'}
            self.assertEqual(renamed_scene_title(*args, '# CS-GARAM-SC0059 카일의 이름', titles), '카일의 이름')
            for title in ['# CS-GARAM-SC0250 카일의 이름', '# CS-GARAM-SC0059 카일의 소식',
                          '# CS-GARAM-SC0059 다른이의 이름']:
                with self.assertRaises(ValueError):
                    renamed_scene_title(*args, title, titles)
