"""폐기된 포즈 생성과 어댑터 준비의 실행 차단을 검증한다."""
import unittest
from generators.animation.qwen_pose import execute_pose_generation


class QwenPoseContractTests(unittest.TestCase):


    def test_retired_generation_rejects_output(self):
        with self.assertRaisesRegex(RuntimeError, '폐기'):
            execute_pose_generation(trial_output_root='/tmp/invalid-qwen-output', prompt_text_value='test', character_image_path='/missing.png', pose_reference_path='/missing.png', pose_reference_kind='rig')



    def test_retired_adapter_entrypoints_reject(self):
        from generators.animation.qwen_pose import anypose
        with self.assertRaisesRegex(ValueError, '폐기'):
            anypose.validate_adapter_files()
        with self.assertRaisesRegex(ValueError, '폐기'):
            anypose.validate_adapter_files(include_lightning_adapter=False)
        with self.assertRaisesRegex(ValueError, '폐기'):
            anypose.prepare_anypose_models()




if __name__ == '__main__':
    unittest.main()
