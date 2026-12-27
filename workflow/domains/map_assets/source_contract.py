"""맵 원본과 등록 이력, 소비자 잠금 파일의 대조 기준."""

from workflow.common.asset_contract import RETIRED_LIFECYCLE_STATUS

MAP_SOURCES_MATCHED = 'matched'
MAP_SOURCES_MISMATCHED = 'mismatch'
PREVIOUS_REGISTRATIONS_FIELD = 'previousRegistrations'
SPRITE_PROPERTIES_FILENAME = 'sprite-display-properties.yaml'
SPRITE_PROPERTIES_PATH = 'assets/maps/' + SPRITE_PROPERTIES_FILENAME
LOCK_DIGEST_FIELD = 'sha256'
