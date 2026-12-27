"""Dasheng 경로 상수 정리 전후의 준비 기록 호환 범위."""

BEFORE_LAYOUT_REFACTOR = 'a879cae7f5d242aa79e2592a37202ae37e8fc402cbea177c1909db0f6f24a437'
AFTER_LAYOUT_REFACTOR = '164e4c84878e07d3786650fd4d0ec2631845bdc8d154b438f6f69a7eef049269'


def compatible_effects_preparation(prepared: str, runtime: str) -> bool:
    """검토한 두 버전 사이에서만 이전 기록을 읽는다. 모델 ID와 파일 해시는 별도로 검사한다."""
    return prepared == runtime or (prepared == BEFORE_LAYOUT_REFACTOR and runtime == AFTER_LAYOUT_REFACTOR)
