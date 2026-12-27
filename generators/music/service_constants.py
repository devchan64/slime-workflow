"""음악·효과음 서비스 이름의 의존성 없는 공용 정의."""
ACE_STEP_SERVICE = 'music-ace-step'
MINIMAX_MUSIC_SERVICE = 'music-minimax'
HEARTMULA_MUSIC_SERVICE = 'music-heartmula'
MUSIC_SERVICE_NAMES = (MINIMAX_MUSIC_SERVICE, HEARTMULA_MUSIC_SERVICE)
RETIRED_AUDIO_SERVICE_NAMES = frozenset(('music-magenta',HEARTMULA_MUSIC_SERVICE))
SOUND_EFFECT_SERVICE = 'sfx-dasheng-audiogen'
AUDIO_SERVICE_NAMES = (*MUSIC_SERVICE_NAMES, SOUND_EFFECT_SERVICE)


def inspect_retired_audio_rejection(current_service_name,current_command_name):
    """음악 서비스의 명시적 폐기 정책만 반환한다."""
    if current_service_name == HEARTMULA_MUSIC_SERVICE:
        if current_command_name in ('generate','prepare','download-model','resume','resume-preview','prioritize'):
            return 'HeartMuLa 음악 생성은 사용 중단되었습니다. MiniMax Music 3를 사용하세요.'
        return None
    if current_service_name not in RETIRED_AUDIO_SERVICE_NAMES:
        return None
    return '폐기된 음악 생성기입니다.'
