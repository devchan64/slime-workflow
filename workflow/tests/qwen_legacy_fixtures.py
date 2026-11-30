"""폐기된 Qwen 이력 검증에 사용하는 저장 요청 픽스처."""
from generators.image.common_art_style import compose_common_style_prompt
from workflow.domains.image.qwen_21_generation import validate_qwen_plain_request


def make_styled_request(request):
    """과거 이력 형식으로 공용 화풍 출처와 입력 값을 구성한다."""
    prompt, style = compose_common_style_prompt(request['prompt'])
    return {**validate_qwen_plain_request({**request, 'prompt': prompt}), 'common_style_v1': style}
