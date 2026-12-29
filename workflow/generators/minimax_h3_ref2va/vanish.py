"""Ref2VA 전용 H3-Vanish-Anything 가중치 계약."""
import hashlib
from pathlib import Path

VANISH_FIELD = "vanish_weight"
VANISH_PATH = Path(__file__).resolve().parents[3] / ".model/minimax-h3-motion-loras/h3_vanish_anything.safetensors"
VANISH_SIZE = 620285560
VANISH_SHA256 = "7ce1caaf72a2cfe90eda4ea817dfd34e679ba2a9ae3298f1c26ab94895fb97ba"


def vanish_ready():
    return not VANISH_PATH.is_symlink() and VANISH_PATH.is_file() and VANISH_PATH.stat().st_size == VANISH_SIZE


def validate_vanish_file(*, verify_hash=False):
    """접수 시 크기를 확인하고 실행 직전에는 실제 해시도 확인한다."""
    if not vanish_ready():
        raise ValueError("H3-Vanish-Anything 가중치 파일을 준비하세요.")
    if verify_hash:
        with VANISH_PATH.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != VANISH_SHA256:
                raise ValueError("H3-Vanish-Anything 가중치 해시가 일치하지 않습니다.")
