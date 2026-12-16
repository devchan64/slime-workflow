"""생성기 원본 이력 관측의 지원 대상과 서비스 소유권."""
from generators.music.service_constants import AUDIO_SERVICE_NAMES

SOURCE_HISTORY_VIDEO_SERVICES = ('dwpose', 'minimax-h3-i2v', 'minimax-h3-ref2va')
SOURCE_HISTORY_GENERATOR_SERVICES = ('minimax-h3-image', 'kimodo', *SOURCE_HISTORY_VIDEO_SERVICES, 'prompt-translation', 'writer-agent')
SOURCE_HISTORY_AUDIO_SERVICES=AUDIO_SERVICE_NAMES
SOURCE_HISTORY_SERVICE_ALIASES={}
