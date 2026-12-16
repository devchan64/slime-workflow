"""마네킨 제작 단계별 MiniMax H3 입력."""
from pathlib import Path

from PIL import Image

MANNEQUIN_BASELINE_DIRECTORY = Path(__file__).resolve().parents[2] / 'baseline/mannequin'
MANNEQUIN_PRESET_RECORDS = {
    'jointed': ('관절 신체 조정', 'neutral-body-four-directions-6.4heads-v1.png', None, 'Edit image 1 as an articulated neutral body mannequin. Preserve head size, body proportions and pose unless requested. Four views: front, front-quarter, profile, back, in a 2x2 grid. Plain background.'),
}


def load_mannequin_preset(current_preset_identifier):
    """선택한 기준 이미지를 복사해 반환하고 기존 입력을 명시적으로 교체한다."""
    if current_preset_identifier not in MANNEQUIN_PRESET_RECORDS:
        raise ValueError('등록되지 않은 마네킨 제작 단계입니다.')
    current_label_text, current_first_name, current_second_name, current_prompt_text = MANNEQUIN_PRESET_RECORDS[current_preset_identifier]
    current_image_values = []
    for current_image_name in (current_first_name, current_second_name):
        if current_image_name is None:
            current_image_values.append(None)
        else:
            with Image.open(MANNEQUIN_BASELINE_DIRECTORY / current_image_name) as current_image_value:
                current_image_values.append(current_image_value.convert('RGB').copy())
    return current_prompt_text, *current_image_values
