from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from scripts import story_review


class StoryReviewTests(TestCase):
    def setUp(self):
        self.records = [
            dict(classification_id=key, parent_id=parent, level=level)
            for key, parent, level in [
                ('root', None, 'story'), ('a', 'root', 'event'), ('second', 'a', 'scene'),
                ('first', 'a', 'scene'), ('b', 'root', 'event'), ('other', 'b', 'scene'),
            ]
        ]

    def test_lookup_excludes_siblings_and_preserves_register_order(self):
        selected = story_review.select_records(self.records, 'a')
        self.assertEqual(selected, self.records[:4])
        self.assertEqual(story_review.select_records(self.records, 'first'),
                         [self.records[i] for i in (0, 1, 3)])

    def test_unknown_classification_is_rejected(self):
        with self.assertRaises(ValueError):
            story_review.select_records(self.records, 'unknown')

    def test_routes_must_cover_all_scenes_even_for_filtered_lookup(self):
        with patch.object(story_review, 'reference_root') as root, \
                patch.object(story_review, 'ordered_story_records', return_value=self.records), \
                patch.object(story_review, 'story_routes') as source:
            register = root.return_value / story_review.DESIGN_ROOT / story_review.STORY_REGISTER_PATH
            register.read_bytes.return_value = b'{}'
            routes = {'first': [], 'second': [], 'other': []}
            source.return_value = {'routes': routes}
            self.assertEqual(list(story_review.review('a', True)['routes']), ['second', 'first'])
            del routes['other']
            with self.assertRaises(ValueError):
                story_review.review('a', True)

    @patch.object(story_review, 'request_story_preview')
    @patch.object(story_review, 'asset_catalog', return_value=(set(), {'image-main'}))
    @patch.object(story_review, 'GAME_RELEASE')
    def test_editor_image_rejects_unknown_or_stale_bytes(self, release, catalog, preview):
        digest = sha256(b'current').hexdigest()
        release.read_bytes.return_value = '{"assets":{"image-main":{"sha256":"' + digest + '"}}}'
        with self.assertRaises(ValueError):
            story_review.check_editor_image('unknown')
        preview.assert_not_called()
        preview.return_value = b'old'
        with self.assertRaisesRegex(ValueError, '해시 불일치'):
            story_review.check_editor_image('image-main')
        preview.return_value = b'current'
        self.assertEqual(story_review.check_editor_image('image-main')['sha256'], digest)
