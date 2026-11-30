#!/usr/bin/env python3
"""폐기된 Qwen 포즈 생성 요청을 차단한다."""

FIXED_INFERENCE_STEPS = 10
FIXED_GENERATOR_SEED = 10107






def execute_pose_generation(*, trial_output_root, prompt_text_value,
                            character_image_path, pose_reference_path=None,
                            pose_reference_kind, selected_reference_order='standing-first',
                            selected_inference_steps=FIXED_INFERENCE_STEPS,
                            prompt_source_record=None, enable_anypose_adapter=False, enable_lightning_adapter=True,
                            selected_base_strength=0.7, selected_helper_strength=0.7,
                            enable_standalone_lightning_adapter=False,
                            additional_reference_paths=(), selected_output_width=512, selected_output_height=512, enable_text_only_generation=False, selected_generator_seed=FIXED_GENERATOR_SEED):
    """참조 원본으로 이미지를 편집한다. GPU 실행은 샌드박스 밖에서 호출한다."""
    raise RuntimeError('Qwen Image Edit 2511 생성기는 폐기되었습니다. 사용 가능한 FLUX 생성기를 확인하세요.')
