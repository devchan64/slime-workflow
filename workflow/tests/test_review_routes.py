"""공통 검수 서버의 진입 페이지와 파일 제공 경계를 확인한다."""
from pathlib import Path
import tempfile
import unittest

from gui import serve as server_module_value

class ReviewRouteTests(unittest.TestCase):
    def test_custom_entry_and_boundaries(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_directory_path = Path(temporary_directory_name)
            review_root_directory = temporary_directory_path / 'review'
            review_root_directory.mkdir()
            (review_root_directory / 'overlay-review.html').write_text('<html></html>')
            (review_root_directory / 'execution.log').write_text('log')
            (temporary_directory_path / 'outside.png').write_bytes(b'outside')
            (review_root_directory / 'linked.png').symlink_to(temporary_directory_path / 'outside.png')
            self.assertEqual(server_module_value.resolve_review_request(review_root_directory, '/', 'overlay-review.html'), review_root_directory / 'overlay-review.html')
            for requested_url_path in ('/../outside.png','/%2e%2e/outside.png','/linked.png','/execution.log','/.env','/missing.png','/nested/'):
                with self.subTest(requested_url_path=requested_url_path):
                    with self.assertRaises(ValueError):
                        server_module_value.resolve_review_request(review_root_directory, requested_url_path)

    def test_retired_tools_preserve_path_boundaries_and_query_precedence(self):
        from gui.review_routes import retired_review_notice

        self.assertIn('Pose transfer', retired_review_notice('/pose-transfer/old'))
        self.assertIn('HY-Motion', retired_review_notice('/?tool=momask-generator&tool=hy-motion-generator'))
        self.assertIn('editor', retired_review_notice('/character-animation/sprite-editor/'))
        self.assertIsNotNone(retired_review_notice('/image-generation/'))
        for active_review_path in ('/image-generation', '/character-animation/sheets', '/?tool=kimodo', '/sprite-editor.html'):
            self.assertIsNone(retired_review_notice(active_review_path))

    def test_style_aliases_use_the_same_registered_file(self):
        from gui.ui_assets import REVIEW_STATIC_ASSETS

        self.assertEqual(REVIEW_STATIC_ASSETS['/management/style.css'], REVIEW_STATIC_ASSETS['/management/studio.css'])


if __name__ == '__main__':
    unittest.main()
