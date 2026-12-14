import unittest

from workflow.domains.character_animation.sprite_sheet_editor import validate_sprite_frame_markers


class SpriteFrameMarkerTest(unittest.TestCase):
    def test_marker_validation_preserves_multiple_hits_and_single_hurt(self):
        animation = {'clips': [{'clipId': 'attack', 'frames': [{}, {}, {}]}]}
        valid = [{'clipId': 'attack', 'frameIndex': 0, 'type': 'hit'},
                 {'clipId': 'attack', 'frameIndex': 2, 'type': 'hit'},
                 {'clipId': 'attack', 'frameIndex': 1, 'type': 'hurtStart'}]
        validate_sprite_frame_markers(valid, animation)
        with self.assertRaises(ValueError):
            validate_sprite_frame_markers(valid + [valid[0]], animation)
        with self.assertRaises(ValueError):
            validate_sprite_frame_markers(valid + [{'clipId': 'attack', 'frameIndex': 2, 'type': 'hurtStart'}], animation)
        with self.assertRaises(ValueError):
            validate_sprite_frame_markers([{'clipId': 'attack', 'frameIndex': 3, 'type': 'hit'}], animation)


if __name__ == '__main__':
    unittest.main()
