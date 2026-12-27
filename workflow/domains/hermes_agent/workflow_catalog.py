"""대화 입력폼과 단계 연결 검사가 공유하는 생성기 계약."""
from generators.music.service_constants import SOUND_EFFECT_SERVICE
from workflow.common.gpu_job_contract import KIMODO_GENERATOR_SERVICE, PROMPT_TRANSLATION_SERVICE
from workflow.domains.hermes_agent.command_ids import (
    AUDIO_CANCEL_COMMAND,
    AUDIO_STATUS_COMMAND,
    DELEGATE_AUDIO_COMMAND,
    DELEGATE_KIMODO_COMMAND,
    DELEGATE_TRANSLATION_COMMAND,
    DELEGATION_CANCEL_COMMAND,
    DELEGATION_JOB_STATUS_COMMAND,
    TRANSLATION_CANCEL_COMMAND,
    TRANSLATION_STATUS_COMMAND,
)
from workflow.domains.hermes_agent.media_result_paths import AUDIO_WAVE_FORMAT
from copy import deepcopy


WORKFLOW_INPUT_TEXT = 'text'
WORKFLOW_INPUT_INTEGER = 'integer'
WORKFLOW_INPUT_PNG_LIST = 'png_list'
WORKFLOW_INPUT_GLOSSARY = 'glossary'
WORKFLOW_IMAGE_OUTPUT = 'images'
WORKFLOW_TEXT_OUTPUT = 'text'
WORKFLOW_AUDIO_OUTPUT = 'audio'
WORKFLOW_USER_SELECTION = 'user_choice'

WORKFLOW_GENERATOR_COMMANDS = {
    KIMODO_GENERATOR_SERVICE: {"submit": DELEGATE_KIMODO_COMMAND, "status": DELEGATION_JOB_STATUS_COMMAND, "cancel": DELEGATION_CANCEL_COMMAND},
    SOUND_EFFECT_SERVICE: {
        "submit": DELEGATE_AUDIO_COMMAND, "status": AUDIO_STATUS_COMMAND, "cancel": AUDIO_CANCEL_COMMAND,
    },
    PROMPT_TRANSLATION_SERVICE: {
        "submit": DELEGATE_TRANSLATION_COMMAND, "status": TRANSLATION_STATUS_COMMAND, "cancel": TRANSLATION_CANCEL_COMMAND,
    },
}


def read_workflow_generator_catalog():
    from generators.kimodo.contracts import KIMODO_DEFAULT_SETTINGS, KIMODO_MAXIMUM_SEED_VALUE
    return {
        KIMODO_GENERATOR_SERVICE: {
            "commands": dict(WORKFLOW_GENERATOR_COMMANDS[KIMODO_GENERATOR_SERVICE]),
            "category": "motion", "version": 1, "template_version": 1, "label": "Kimodo 모션",
            "inputs": {
                "prompt": {"type": WORKFLOW_INPUT_TEXT, "required": True, "max_length": 2000, "label": "동작 설명"},
                **{key: {"type": WORKFLOW_INPUT_INTEGER, "required": True, "min": low, "max": high,
                         "default": KIMODO_DEFAULT_SETTINGS[key], "label": label}
                   for key, low, high, label in (("frames", 30, 300, "프레임 수"), ("steps", 2, 100, "생성 단계"),
                                                 ("seed", 0, KIMODO_MAXIMUM_SEED_VALUE, "시드"))},
            },
            "outputs": {WORKFLOW_IMAGE_OUTPUT: {"type": WORKFLOW_INPUT_PNG_LIST, "label": "첫 원본 포즈 프레임", "media_type": "image/png"}},
        },
        SOUND_EFFECT_SERVICE: {
            "commands": dict(WORKFLOW_GENERATOR_COMMANDS[SOUND_EFFECT_SERVICE]),
            "category": "audio", "version": 1, "template_version": 1, "label": "Dasheng 효과음",
            "inputs": {
                "prompt": {"type": WORKFLOW_INPUT_TEXT, "help": "생성할 내용을 입력하거나 선행 단계의 번역문을 연결하세요.", "required": True, "label": "효과음 설명", "max_length": 4000},
                "seed": {"type": WORKFLOW_INPUT_INTEGER, "help": "동일한 설정으로 결과를 비교하려면 같은 시드를 사용하세요.", "required": True, "min": 0, "max": 4294967295, "default": 42},
            },
            "outputs": {WORKFLOW_AUDIO_OUTPUT: {"type": AUDIO_WAVE_FORMAT, "label": "생성 효과음", "media_type": "audio/wav"}},
        },
        PROMPT_TRANSLATION_SERVICE: {
            "commands": dict(WORKFLOW_GENERATOR_COMMANDS[PROMPT_TRANSLATION_SERVICE]),
            "category": "translation", "version": 1, "template_version": 1,
            "label": "프롬프트 번역",
            "inputs": {
                "text": {"type": WORKFLOW_INPUT_TEXT, "help": "번역할 원문을 입력하세요.", "required": True, "label": "원문", "max_length": 6000},
                "target_language": {"type": WORKFLOW_INPUT_TEXT, "help": "번역 결과의 언어를 선택하세요.", "required": True, "label": "목표 언어",
                                    "choices": ["en", "zh-CN"], "default": "en"},
                "glossary": {"type": WORKFLOW_INPUT_GLOSSARY, "help": "번역에 사용할 원문과 번역어 쌍을 입력하세요.", "required": False, "label": "용어 목록"},
            },
            "outputs": {WORKFLOW_TEXT_OUTPUT: {"type": WORKFLOW_INPUT_TEXT, "label": "번역 결과", "media_type": "text/plain; charset=utf-8"}},
        },
    }


def create_workflow_step_draft(current_step_identifier, current_generator_name, supplied_input_values):
    current_generator_catalog = read_workflow_generator_catalog()
    if current_generator_name not in current_generator_catalog:
        raise ValueError("지원하지 않는 생성기입니다.")
    current_field_contracts = current_generator_catalog[current_generator_name]["inputs"]
    if supplied_input_values.keys() - current_field_contracts.keys():
        raise ValueError("등록되지 않은 입력 필드입니다.")
    default_input_values = {
        current_field_name: current_field_spec["default"]
        for current_field_name, current_field_spec in current_field_contracts.items()
        if "default" in current_field_spec
    }
    return {"id": current_step_identifier, "generator": current_generator_name,
            "generator_version": current_generator_catalog[current_generator_name]["version"],
            "template_version": current_generator_catalog[current_generator_name]["template_version"],
            "inputs": deepcopy(default_input_values | supplied_input_values), "bindings": {}}
