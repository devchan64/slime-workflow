"""카탈로그의 설치본과 이전 원본을 구분하는 경로 및 복사 검증 기록."""

TRELLIS_DINO_COMPONENT = 'trellis-dinov2'
TRELLIS_IMAGE_COMPONENT = 'trellis-image-large'
MINIMAX_CACHE_COMPONENT = 'minimax-hf-cache'
ORIGINAL_DIRECTORY = 'original'
RETENTION_TRANSACTION = 'transaction.json'
RETENTION_ROOT = '.local/model-catalog/retained'
SOURCE_COPY_VERIFICATION = 'source-copy-sha256'
MIGRATION_RECORD = '.catalog-migration.json'
PENDING_MIGRATION_RECORD = '.catalog-migration.pending'


def retained_original_path(component_id: str) -> str:
    """저장된 거래 기록과 비교할 프로젝트 기준 경로를 만든다."""
    return f'{RETENTION_ROOT}/{component_id}/{ORIGINAL_DIRECTORY}'
