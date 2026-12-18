"""Qwen-Image-Layered 고정 스냅샷과 모델 관리 계약."""
from pathlib import Path
from workflow.common.generation_storage import resolve_generation_paths
import hashlib
import json

ROOT = Path(__file__).resolve().parents[3]
SERVICE = 'qwen-image-layered'
DIRECTORY = ROOT / '.model' / SERVICE
JOBS = resolve_generation_paths(ROOT, SERVICE)[0]
REPOSITORY = 'Qwen/Qwen-Image-Layered'
REVISION = '8f0ca708dfff6ba1dd5f2d85d78f8c108a040bcf'
FILES = json.loads(Path(__file__).with_name('files.json').read_text())


def missing_files():
    return [name for name, (size, _) in FILES.items()
            if not (DIRECTORY / name).is_file() or (DIRECTORY / name).stat().st_size != size]


def validate():
    missing = missing_files()
    if missing:
        raise ValueError('모델 파일 준비 필요 · ' + ', '.join(missing))


def matches_digest(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    hasher = hashlib.sha256() if len(digest) == 64 else hashlib.sha1(f'blob {size}\0'.encode())
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 << 20), b''):
            hasher.update(block)
    return hasher.hexdigest() == digest


def prepare():
    from workflow.common.model_huggingface_download import tracked_hf_hub_download
    for name, (size, digest) in FILES.items():
        path = DIRECTORY / name
        if matches_digest(path, size, digest):
            continue
        tracked_hf_hub_download(repo_id=REPOSITORY, revision=REVISION, filename=name,
                                local_dir=DIRECTORY, force_download=path.is_file())
        if not matches_digest(path, size, digest):
            raise ValueError(f'다운로드 파일 검증 실패 · {name}')
