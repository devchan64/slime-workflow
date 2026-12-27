"""음악·효과음 서비스 이름의 의존성 없는 공용 정의."""
ACE_STEP_SERVICE = 'music-ace-step'
MINIMAX_MUSIC_SERVICE = 'music-minimax'
MUSIC_SERVICE_PREFIX = 'music-'
MUSIC_SERVICE_NAMES = (MINIMAX_MUSIC_SERVICE,)
SOUND_EFFECT_SERVICE = 'sfx-dasheng-audiogen'
AUDIO_SERVICE_NAMES = (*MUSIC_SERVICE_NAMES, SOUND_EFFECT_SERVICE)


def is_unregistered_music_service(service: str) -> bool:
    """저장된 메뉴와 이전 요청은 현재 등록된 음악 서비스에만 연결한다."""
    return isinstance(service, str) and service.startswith(MUSIC_SERVICE_PREFIX) and service not in MUSIC_SERVICE_NAMES


def inspect_retired_audio_rejection(current_service_name,current_command_name):
    """음악 서비스의 명시적 폐기 정책만 반환한다."""
    if not is_unregistered_music_service(current_service_name):
        return None
    return '폐기된 음악 생성기입니다.'
