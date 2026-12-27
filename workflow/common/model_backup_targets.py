"""Stable backup names for selected catalog installations."""
from pathlib import Path

from workflow.common.model_catalog_ids import (
    DASHENG_TARGET,
    DEMUCS_TARGET,
    HEARTMULA_TARGET,
    HERMES_CODING_TARGET,
    MODELS_DIRECTORY,
    TRELLIS_DINO_TARGET,
    TRELLIS_IMAGE_TARGET,
)

CATALOG_TARGETS = {
    DEMUCS_TARGET: ('audio', 'demucs'),
    TRELLIS_DINO_TARGET: (MODELS_DIRECTORY, 'trellis-dinov2'),
    TRELLIS_IMAGE_TARGET: (MODELS_DIRECTORY, 'trellis-image-large'),
    HERMES_CODING_TARGET: (MODELS_DIRECTORY, 'hermes-coding'),
    'catalog-writer-agent': (MODELS_DIRECTORY, 'qwen3-embedding-0.6b'),
    'catalog-translation-model': (MODELS_DIRECTORY, 'translategemma-4b'),
    HEARTMULA_TARGET: (MODELS_DIRECTORY, 'audio', 'heartmula'),
    DASHENG_TARGET: (MODELS_DIRECTORY, 'audio', 'dasheng-audiogen'),
    'catalog-heartcodec-oss': ('heartcodec-oss',),
    'catalog-flan-t5-large': ('flan-t5-large',),
    'catalog-dasheng-tokenizer': ('dasheng-tokenizer',),
    'catalog-heartcodec-reference-encoder': ('heartcodec-reference-encoder',),
    'catalog-minimax-hf-cache': ('cache', 'huggingface')}
LEGACY_TARGETS = {
    DEMUCS_TARGET: ('audio', 'heartmula', 'demucs'),
    TRELLIS_DINO_TARGET: 'trellis-dinov2',
    TRELLIS_IMAGE_TARGET: 'trellis-image-large',
    HERMES_CODING_TARGET: 'hermes-agent',
    'catalog-writer-agent': 'writer-agent',
    'catalog-translation-model': 'prompt-translation',
    HEARTMULA_TARGET: ('music', 'music-heartmula'),
    DASHENG_TARGET: ('music', 'sfx-dasheng-audiogen'),
    'catalog-minimax-hf-cache': 'huggingface'}


FLATTENED_TARGETS = {name: parts[1:] for name, parts in CATALOG_TARGETS.items()
                     if parts[0] == MODELS_DIRECTORY and name not in (TRELLIS_DINO_TARGET, TRELLIS_IMAGE_TARGET)}
FLATTENED_TARGETS[DEMUCS_TARGET] = ('demucs',)
FLATTENED_TARGETS[HERMES_CODING_TARGET] = ('qwen3.8-27b-iq4-xs',)
FLATTENED_TARGETS[HEARTMULA_TARGET] = ('heartmula-oss-3b',)
FLATTENED_TARGETS[DASHENG_TARGET] = ('dasheng-audiogen',)


# 이 세 모델은 models/ 접두어만 제거한 중간 설치 경로도 사용했다.
INTERMEDIATE_TARGETS = {
    name: CATALOG_TARGETS[name][1:]
    for name in (HEARTMULA_TARGET, DASHENG_TARGET, HERMES_CODING_TARGET)
}


def target_parts(root, name):
    """여러 설치본이 있으면 거부한다. 미설치 시 기본 경로는 이전 배치 이력에 따라 다르다."""
    if isinstance(name, tuple):
        return name
    nested = CATALOG_TARGETS.get(name, (name,))
    flat = FLATTENED_TARGETS.get(name)
    if flat is None:
        return nested
    root = Path(root)
    if name in INTERMEDIATE_TARGETS:
        candidates = (nested, INTERMEDIATE_TARGETS[name], flat)
        existing = [candidate for candidate in candidates if _checked_path(root, candidate).exists()]
        if len(existing) > 1:
            raise ValueError('이전 경로와 새 경로가 모두 존재해 모델 설치본을 결정할 수 없습니다.')
        return existing[0] if existing else flat
    nested_path = _checked_path(root, nested)
    flat_path = _checked_path(root, flat)
    if nested_path.exists() and flat_path.exists():
        raise ValueError('이전 경로와 새 경로가 모두 존재해 모델 설치본을 결정할 수 없습니다.')
    return flat if flat_path.exists() else nested


def _checked_path(root, parts):
    root = Path(root)
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise ValueError('모델 대상 경로에 심볼릭 링크를 사용할 수 없습니다.')
    return path


def target_path(root, name, *, layout_root=None):
    return _checked_path(root, target_parts(layout_root if layout_root is not None else root, name))
