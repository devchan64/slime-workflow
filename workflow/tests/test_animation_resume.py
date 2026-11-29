"""폐기된 캐릭터 애니메이션 작업자의 직접 실행 차단."""
import unittest
from generators.animation.run_character_animation import generate_character_animation, generate_character_frame
from workflow.domains.character_animation.character_animation_jobs import supervise_animation_generation


class AnimationResumeContractTests(unittest.TestCase):
    def test_retired_workers_reject_before_access(self):
        for callback, arguments in ((generate_character_animation, (None,)), (generate_character_frame, (None, 0)), (supervise_animation_generation, (None, None))):
            with self.subTest(callback=callback.__name__), self.assertRaisesRegex(ValueError, '폐기'):
                callback(*arguments)
