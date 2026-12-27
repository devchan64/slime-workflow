"""모델 저장소 경로와 백업 대상 등록에 쓰는 카탈로그 식별자."""

MODELS_DIRECTORY = 'models'
HERMES_CODING_TARGET = 'catalog-hermes-coding'
DASHENG_TARGET = 'catalog-dasheng-audiogen'
TRELLIS_DINO_TARGET = 'catalog-trellis-dinov2'
TRELLIS_IMAGE_TARGET = 'catalog-trellis-image-large'
DEMUCS_COMPONENT = 'demucs'
DEMUCS_TARGET = f'catalog-{DEMUCS_COMPONENT}'

# 과거 설치본과 스냅샷은 원래 식별자로 검증한다. 새 기록에는 현재 이름을 쓴다.
LEGACY_DEMUCS_COMPONENT = 'heartmula-demucs'
LEGACY_DEMUCS_TARGET = f'catalog-{LEGACY_DEMUCS_COMPONENT}'
LEGACY_DEMUCS_PATH = ('audio', 'heartmula', DEMUCS_COMPONENT)
LEGACY_DEMUCS_PATHS = (
    LEGACY_DEMUCS_PATH,
    (MODELS_DIRECTORY, *LEGACY_DEMUCS_PATH),
    ('music', 'music-heartmula', DEMUCS_COMPONENT),
)


def current_backup_target(name: str) -> str:
    return DEMUCS_TARGET if name == LEGACY_DEMUCS_TARGET else name


def snapshot_targets(name: str) -> tuple[str, ...]:
    """직접 백업 demucs와 카탈로그 백업의 이력은 섞지 않는다."""
    if current_backup_target(name) == DEMUCS_TARGET:
        return DEMUCS_TARGET, LEGACY_DEMUCS_TARGET
    return (name,)
