#!/usr/bin/env python3
"""폐기된 포즈 생성의 차단 및 참조 이미지 검증."""
from pathlib import Path
import threading

WORKFLOW_REPO_ROOT = Path(__file__).resolve().parents[3]
FIXED_MODEL_REVISION = '6f3ccc0b56e431dc6a0c2b2039706d7d26f22cb9'
FIXED_MODEL_DIRECTORY = WORKFLOW_REPO_ROOT / '.model/qwen-image-edit-2511' / FIXED_MODEL_REVISION
FIXED_IMAGE_DIMENSIONS = 512
FIXED_INFERENCE_STEPS = 10
FIXED_GENERATOR_SEED = 10107


PIPELINE_EXECUTION_LOCK = threading.Lock()


def load_generation_reference_image(input_reference_path, require_pose_dimensions):
    """일반 참조는 원본 비율을 유지하고 AnyPose 입력만 고정 크기를 검사한다."""
    from PIL import Image
    with Image.open(input_reference_path) as input_reference_image:
        if input_reference_image.format != 'PNG':
            raise ValueError('입력은 PNG여야 합니다.')
        if require_pose_dimensions and input_reference_image.size != (FIXED_IMAGE_DIMENSIONS,FIXED_IMAGE_DIMENSIONS):
            raise ValueError('AnyPose 입력은 512×512 PNG여야 합니다.')
        if input_reference_image.mode not in ('RGB','RGBA'):
            raise ValueError('입력은 RGB/RGBA여야 합니다.')
        if input_reference_image.mode == 'RGBA' and input_reference_image.getextrema()[3] != (255,255):
            raise ValueError('투명 참조는 먼저 배경을 합성하세요.')
        return input_reference_image.convert('RGB')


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
