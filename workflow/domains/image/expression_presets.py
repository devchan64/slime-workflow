"""공용 표정 프리셋 카탈로그."""
import yaml
from workflow.domains.image.image_generation import WORKFLOW_ROOT_PATH
EXPRESSION_CONFIGURATION_PATH = WORKFLOW_ROOT_PATH / 'generators/image/config/expression_presets.yaml'

class ExpressionConfigurationLoader(yaml.SafeLoader):
    """중복 설정 키를 거절한다."""


def construct_unique_mapping(current_yaml_loader, current_yaml_node, deep=False):
    current_mapping_value = {}
    for current_key_node, current_value_node in current_yaml_node.value:
        current_key_value = current_yaml_loader.construct_object(current_key_node, deep=deep)
        if current_key_value in current_mapping_value:
            raise ValueError(f'표정 설정 중복 키: {current_key_value}')
        current_mapping_value[current_key_value] = current_yaml_loader.construct_object(current_value_node, deep=deep)
    return current_mapping_value


ExpressionConfigurationLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_unique_mapping)


def load_expression_configuration():
    current_config_record = yaml.load(EXPRESSION_CONFIGURATION_PATH.read_text(), Loader=ExpressionConfigurationLoader)
    if not isinstance(current_config_record, dict) or set(current_config_record) != {'version','source','base_prompt','expressions'} or type(current_config_record['version']) is not int or current_config_record['version'] != 1:
        raise ValueError('표정 설정 스키마 오류')
    current_source_record = current_config_record['source']
    if not isinstance(current_source_record, dict) or set(current_source_record) != {'section','version','sha256'} or not all(isinstance(current_source_value,str) and current_source_value for current_source_value in current_source_record.values()):
        raise ValueError('표정 출처 설정 오류')
    if not isinstance(current_config_record['base_prompt'],str) or not current_config_record['base_prompt'].strip() or not isinstance(current_config_record['expressions'],list) or not current_config_record['expressions']:
        raise ValueError('표정 프롬프트 설정 오류')
    seen_expression_identifiers = set()
    for current_expression_record in current_config_record['expressions']:
        if not isinstance(current_expression_record,dict) or set(current_expression_record) != {'id','label_ko','au_hints','movement_prompt'}:
            raise ValueError('표정 항목 필드 오류')
        if not all(isinstance(current_expression_record[current_field_name],str) and current_expression_record[current_field_name].strip() for current_field_name in ('id','label_ko','movement_prompt')):
            raise ValueError('표정 항목 문자열 오류')
        if current_expression_record['id'] in seen_expression_identifiers:
            raise ValueError('표정 ID 중복')
        seen_expression_identifiers.add(current_expression_record['id'])
        if not isinstance(current_expression_record['au_hints'],list) or any(type(current_au_number) is not int or not 1 <= current_au_number <= 64 for current_au_number in current_expression_record['au_hints']):
            raise ValueError('AU 참고 목록 오류')
        if len((current_expression_record['movement_prompt']+' '+current_config_record['base_prompt']).split()) >= 100:
            raise ValueError('표정 최종 프롬프트는 100단어 미만이어야 합니다.')
    return current_config_record
