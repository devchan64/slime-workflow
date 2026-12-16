"""생성기 원본 이력 관측의 지원 대상과 서비스 소유권."""
from generators.music.service_constants import AUDIO_SERVICE_NAMES

SOURCE_HISTORY_VIDEO_SERVICES = ('dwpose', 'minimax-h3-i2v', 'minimax-h3-ref2va')
SOURCE_HISTORY_ARCHIVED_IMAGE_SERVICES=('qwen-21','qwen-21-circular','mannequin-generator','billboard-generator','prop-generator','vegetation-generator','building-generator','expression','seamless-tile')
SOURCE_HISTORY_GENERATOR_SERVICES = ('minimax-h3-image', 'kimodo', *SOURCE_HISTORY_VIDEO_SERVICES, 'prompt-translation', 'writer-agent')
SOURCE_HISTORY_AUDIO_SERVICES=tuple(service for service in AUDIO_SERVICE_NAMES if service != 'music-magenta')
SOURCE_HISTORY_SERVICE_ALIASES={'building-generator':'billboard-generator'}
