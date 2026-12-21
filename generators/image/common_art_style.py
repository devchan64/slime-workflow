"""이미지 생성의 공용 화풍 원문과 최종 조합."""
from generators.image.common_prompts import STYLE


def load_common_style_record():
    return STYLE.read()


def compose_common_style_prompt(current_prompt_text):
    if not isinstance(current_prompt_text, str):
        raise ValueError('프롬프트는 문자열이어야 합니다.')
    current_style_record = load_common_style_record()
    current_style_text = current_style_record['prompt']
    # YAML 줄바꿈과 화면 공백의 차이를 무시하고 기존 원문 중복을 방지한다.
    current_normalized_prompt = ' '.join(current_prompt_text.split())
    current_normalized_style = ' '.join(current_style_text.split())
    current_occurrence_count = current_normalized_prompt.count(current_normalized_style)
    if current_occurrence_count > 1:
        raise ValueError('공용 화풍 원문이 중복됩니다.')
    current_final_prompt = current_prompt_text.strip() if current_occurrence_count else ' '.join(filter(None, (current_prompt_text.strip(), current_style_text)))
    return current_final_prompt, {
        'id': STYLE.identifier, 'version': STYLE.version, 'supplier_version': STYLE.supplier_version,
        'source': STYLE.source, 'prompt': current_style_text, 'sha256': current_style_record['sha256'],
        'already_present': bool(current_occurrence_count), 'user_prompt': current_prompt_text,
    }
