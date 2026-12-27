"""관리 서비스의 상태 응답과 실행기·진단·MCP가 공유하는 식별자."""

GATEWAY_ROLE = 'management-gateway'
GUI_ROLE = 'management-gui'
GATEWAY_HEALTH_PATH = '/management/health'
GUI_HEALTH_PATH = '/management/gui-health'
HEALTH_OK = 'ok'
STACK_TOKEN_ENV = 'SLIME_MANAGEMENT_STACK_TOKEN'
HERMES_QUEUE_FEATURE = 'hermes-gpu-queue-v1'

QUEUE_SUPPORTED = 'supported'
QUEUE_NOT_REPORTED = 'not_reported'
QUEUE_UNKNOWN = 'unknown'


def reported_queue_support(features):
    '''형식이 잘못된 응답과 정상 목록에 대기열 기능이 없는 경우를 구분한다.'''
    if not isinstance(features, list) or len(features) > 64:
        return QUEUE_UNKNOWN
    if any(not isinstance(feature, str) or len(feature) > 100 for feature in features):
        return QUEUE_UNKNOWN
    return QUEUE_SUPPORTED if HERMES_QUEUE_FEATURE in features else QUEUE_NOT_REPORTED
