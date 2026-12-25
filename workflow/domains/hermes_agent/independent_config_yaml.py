"""Hermes 설정 YAML의 공통 키 규칙과 용도별 검증을 관리한다."""
import math

import yaml

MAX_CONFIG_NODES = 100_000
MAX_CONFIG_DEPTH = 64
CONFIG_SCALAR_TYPES = (str, int, float, bool, type(None))
DESKTOP_CONFIG_KEY = 'desktop'
AUTO_CONTINUE_KEY = 'auto_continue'
AUTO_CONTINUE_ENABLED_KEY = 'enabled'


class InvalidConfigKey(ValueError):
    """키에 포함된 실제 설정값을 오류 메시지에 노출하지 않는다."""


class HermesConfigLoader(yaml.SafeLoader):
    """다른 YAML 소비자의 SafeLoader 설정은 변경하지 않는다."""


def _construct_config_mapping(config_yaml_loader, config_mapping_node, deep=False):
    parsed_config_mapping = {}
    for mapping_key_node, mapping_value_node in config_mapping_node.value:
        config_key_name = config_yaml_loader.construct_object(mapping_key_node, deep=deep)
        if not isinstance(config_key_name, str) or config_key_name in parsed_config_mapping:
            raise InvalidConfigKey('Hermes 설정에 중복되거나 잘못된 키가 있습니다.')
        parsed_config_mapping[config_key_name] = config_yaml_loader.construct_object(mapping_value_node, deep=deep)
    return parsed_config_mapping


HermesConfigLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_config_mapping)


def _parse_config_yaml(raw_config_bytes: bytes, parse_error_message: str):
    try:
        return yaml.load(raw_config_bytes, Loader=HermesConfigLoader)
    except (yaml.YAMLError, UnicodeError, RecursionError):
        # 파서 원문에는 운영 설정값이 들어갈 수 있다.
        raise ValueError(parse_error_message) from None


def _validate_config_structure(parsed_config_data: dict) -> None:
    """별칭은 각 사용 위치에서 크기에 포함하고 현재 경로의 조상을 다시 참조할 때만 순환으로 판정한다."""
    remaining_node_count = MAX_CONFIG_NODES
    active_container_ids = set()

    def visit_config_value(current_config_value, current_node_depth):
        nonlocal remaining_node_count
        remaining_node_count -= 1
        if remaining_node_count < 0 or current_node_depth > MAX_CONFIG_DEPTH:
            raise ValueError('설정의 구조가 너무 큽니다.')
        if not isinstance(current_config_value, (dict, list)):
            if type(current_config_value) not in CONFIG_SCALAR_TYPES:
                raise ValueError('지원하지 않는 설정 값입니다.')
            if type(current_config_value) is float and not math.isfinite(current_config_value):
                raise ValueError('지원하지 않는 설정 값입니다.')
            return

        current_container_id = id(current_config_value)
        if current_container_id in active_container_ids:
            raise ValueError('설정의 순환 참조는 허용되지 않습니다.')
        active_container_ids.add(current_container_id)
        try:
            child_config_values = current_config_value.values() if isinstance(current_config_value, dict) else current_config_value
            for child_config_value in child_config_values:
                visit_config_value(child_config_value, current_node_depth + 1)
        finally:
            active_container_ids.remove(current_container_id)

    visit_config_value(parsed_config_data, 0)


def load_comparable_config(raw_config_bytes: bytes) -> dict:
    """병합·백업 비교에 사용할 수 있는 구조만 허용한다. 기동 정책은 선택할 결과에 별도로 적용한다."""
    try:
        parsed_config_data = _parse_config_yaml(raw_config_bytes, '설정 YAML을 읽을 수 없습니다.')
    except InvalidConfigKey:
        raise ValueError('설정에 중복되거나 잘못된 키가 있습니다.') from None
    if not isinstance(parsed_config_data, dict):
        raise ValueError('최상위 설정은 객체여야 합니다.')
    _validate_config_structure(parsed_config_data)
    return parsed_config_data


def require_disabled_auto_continue(parsed_config_data) -> None:
    """누락, 숫자 0, 문자열 false는 명시적으로 설정한 불리언 false와 구분한다."""
    desktop_config_data = parsed_config_data.get(DESKTOP_CONFIG_KEY) if isinstance(parsed_config_data, dict) else None
    auto_continue_config = desktop_config_data.get(AUTO_CONTINUE_KEY) if isinstance(desktop_config_data, dict) else None
    if not isinstance(auto_continue_config, dict) or auto_continue_config.get(AUTO_CONTINUE_ENABLED_KEY) is not False:
        raise ValueError('Hermes 중단 작업 자동 재실행을 명시적으로 꺼야 합니다.')


def load_runtime_config(raw_config_bytes: bytes | None) -> dict:
    """원본 정책을 통과한 설정을 반환한다. 환경과 관리 설정을 반영한 최종 정책은 별도로 확인한다."""
    if raw_config_bytes is None:
        raise ValueError('Hermes 운영 설정이 없습니다.')
    parsed_config_data = _parse_config_yaml(raw_config_bytes, 'Hermes 운영 설정을 읽을 수 없습니다.')
    require_disabled_auto_continue(parsed_config_data)
    return parsed_config_data
