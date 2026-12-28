"""게임 검수 GUI와 CLI가 공유하는 명령 이름, 입력 필드와 값의 범위."""
import re

GAME_ADMIN_SERVICE = 'game-admin'
REVIEW_STATUS_COMMAND = 'review-status'
REVIEW_HEAL_COMMAND = 'review-heal'
REVIEW_HEALTH_COMMAND = 'review-health'
REVIEW_MAP_COMMAND = 'review-map'
REVIEW_MAP_RESTORE_COMMAND = 'review-map-restore'
REVIEW_STORY_COMMAND = 'review-story'
REVIEW_RESTORE_COMMAND = 'review-restore'
REVIEW_FLEE_COMMAND = 'review-flee'
REVIEW_PRESET_COMMAND = 'review-preset'
REVIEW_READY_COMMAND = 'review-ready'
REVIEW_RESTART_COMMAND = 'review-restart'
LOCAL_RESTART_CONFIRMATION = 'restart-local-game'

# 명령별 추가 필드만 기록한다. 계정 필드는 서버 대상 명령을 제외하고 공통이다.
REVIEW_COMMAND_FIELDS = {
    REVIEW_STATUS_COMMAND: (),
    REVIEW_HEAL_COMMAND: (),
    REVIEW_HEALTH_COMMAND: ('hp',),
    REVIEW_MAP_COMMAND: ('mapId',),
    REVIEW_MAP_RESTORE_COMMAND: (),
    REVIEW_STORY_COMMAND: ('sceneId', 'step'),
    REVIEW_RESTORE_COMMAND: (),
    REVIEW_FLEE_COMMAND: ('battleId',),
    REVIEW_PRESET_COMMAND: ('preset',),
    REVIEW_READY_COMMAND: (),
    REVIEW_RESTART_COMMAND: ('confirm',),
}
SERVER_REVIEW_COMMANDS = (REVIEW_READY_COMMAND, REVIEW_RESTART_COMMAND)
REVIEW_ACCOUNT_FIELD = 'account'
REVIEW_BATTLE_PRESETS = {'guard': ('CS-GARAM-SC0009', 9), 'pursuit': ('CS-GARAM-SC0011', 3)}
REVIEW_IDENTIFIER_PATTERNS = {
    REVIEW_ACCOUNT_FIELD: r'test0[0-9]',
    'mapId': r'[a-z0-9][a-z0-9_-]{0,119}',
    'sceneId': r'CS-GARAM-SC[0-9]{4}',
    'battleId': r'[A-Za-z0-9:_-]{1,80}',
}
REVIEW_INTEGER_MINIMUMS = {'step': 1, 'hp': 0}
MAX_REVIEW_INTEGER = 1_000_000


def required_review_fields(review_command_name: str) -> tuple[str, ...]:
    """CLI 표시 순서대로 요청에 필요한 전체 필드를 반환한다."""
    additional_command_fields = REVIEW_COMMAND_FIELDS[review_command_name]
    if review_command_name in SERVER_REVIEW_COMMANDS:
        return additional_command_fields
    return (REVIEW_ACCOUNT_FIELD, *additional_command_fields)


def validate(command: str, args: dict) -> None:
    """실행 전에 누락·추가 필드와 잘못된 값을 거절한다. 입력은 변경하지 않는다."""
    if command not in REVIEW_COMMAND_FIELDS or not isinstance(args, dict):
        raise ValueError('검수 명령 형식 오류')
    required_field_names = required_review_fields(command)
    if set(required_field_names) != set(args):
        raise ValueError('필수 입력만 지정하세요: ' + ', '.join(sorted(required_field_names)))

    for identifier_field_name, identifier_value_pattern in REVIEW_IDENTIFIER_PATTERNS.items():
        if identifier_field_name not in args:
            continue
        submitted_identifier_value = args[identifier_field_name]
        if not isinstance(submitted_identifier_value, str) or not re.fullmatch(identifier_value_pattern, submitted_identifier_value):
            raise ValueError('검수 입력 오류: ' + identifier_field_name)

    for integer_field_name, minimum_field_value in REVIEW_INTEGER_MINIMUMS.items():
        if integer_field_name not in args:
            continue
        submitted_integer_value = args[integer_field_name]
        # JSON의 true와 false가 HP나 단계 번호로 해석되지 않게 한다.
        if type(submitted_integer_value) is not int or not minimum_field_value <= submitted_integer_value <= MAX_REVIEW_INTEGER:
            raise ValueError('검수 정수 범위 오류: ' + integer_field_name)

    if command == REVIEW_PRESET_COMMAND and args['preset'] not in tuple(REVIEW_BATTLE_PRESETS):
        raise ValueError('guard 또는 pursuit를 지정하세요.')
    if command == REVIEW_RESTART_COMMAND and args['confirm'] != LOCAL_RESTART_CONFIRMATION:
        raise ValueError('로컬 게임 재기동 확인이 필요합니다.')
