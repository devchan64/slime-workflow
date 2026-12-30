import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow.common import map_asset_sources as sources


class StoryReviewTest(TestCase):
    def test_optional_packs_do_not_extend_editor_menu_or_expose_story_data(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = root / 'map-data.lock.yaml'
            lock.touch()
            packs = root / '.local/story-fields'
            packs.mkdir(parents=True)
            with (patch.object(sources, 'resolve_map_consumer_lock', return_value=lock),
                  patch.object(sources, 'open_registered_map_source_snapshot'),
                  patch.object(sources, 'load_registered_tiles', return_value=(root, {})),
                  patch.object(sources, 'build_registered_map_menu', side_effect=list)):
                self.assertEqual(sources.load_review_map_menu(include_story_fields=True), [])
                book = dict(story='test', places=[{}], companions=['private'],
                            fields={'ridge': dict(names=dict(ko='능선'))})
                (packs / 'test.json').write_text(json.dumps(book))
                self.assertEqual(sources.load_review_map_menu(), [])
                self.assertEqual(sources.load_review_map_menu(include_story_fields=True), [
                    dict(id='ridge', name='능선', kind='field', storyField=True, path='/management/map-assets/maps/ridge')
                ])
                with self.assertRaises(ValueError):
                    sources.story_review_fields(root, {'ridge'})
                book['fields'] = {'../outside': {}}
                (packs / 'test.json').write_text(json.dumps(book))
                with self.assertRaises(ValueError):
                    sources.story_review_fields(root, set())
                (packs / 'test.json').unlink()
                self.assertEqual(sources.with_story_menu([dict(id='ridge', storyField=True)]), [])

    def test_exploration_hides_scene_only_objects_without_changing_pack(self):
        tiles = dict(rows=['g'], objects=[dict(id='tree'), dict(id='flag', visibleDuringArt='final')])
        self.assertEqual(sources.exploration_tiles(tiles), dict(rows=['g'], objects=[dict(id='tree')]))
        self.assertEqual(len(tiles['objects']), 2)
