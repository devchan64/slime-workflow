import unittest

from workflow.domains.character_animation.sprite_sheet_editor import update_front_distance


class FrontDistanceTest(unittest.TestCase):
    def test_sheet_override(self):
        source = {}
        update_front_distance(source, {}, {'scaleX': 0.25})
        self.assertEqual(source, {})
        update_front_distance(source, {'frontDistance': 40}, {'scaleX': 0.25})
        self.assertEqual(source['frontDistance'], 10)
        update_front_distance(source, {'frontDistance': 0}, None)
        self.assertEqual(source['frontDistance'], 0)
        update_front_distance(source, {'frontDistance': None}, None)
        self.assertEqual(source, {})

    def test_invalid(self):
        for value in (-1, 3841, True, float('nan'), '10'):
            with self.assertRaises(ValueError):
                update_front_distance({}, {'frontDistance': value}, None)
