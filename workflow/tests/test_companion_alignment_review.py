"""동료 시트는 좌표 검수 없이 게임 바인딩을 만들지 않는다."""
import unittest

from workflow.domains.character_animation.sprite_sheet_editor import register_new_companion_sprite


class CompanionAlignmentReviewTests(unittest.TestCase):
    def test_unreviewed_alignment_is_rejected_before_processing(self):
        request = {'companion': 'mire', 'action': 'attack', 'version': 'v1',
                   'source': 'slime-workflow', 'rightsConfirmed': True, 'payload': {},
                   'referenceBodyHeight': 630, 'expectedBinding': None, 'alignmentReviewed': False}
        with self.assertRaisesRegex(ValueError, '검수'):
            register_new_companion_sprite(request)
        del request['alignmentReviewed']
        with self.assertRaises(ValueError):
            register_new_companion_sprite(request)


if __name__ == '__main__':
    unittest.main()
