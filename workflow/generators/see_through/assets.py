"""See-through V3 배포본과 로컬 실행 환경을 고정한다."""
import hashlib
import json
from pathlib import Path
from workflow.common.generation_storage import resolve_generation_paths
import subprocess

from workflow.common.generation_records import write_record_atomically

ROOT = Path(__file__).resolve().parents[3]
SERVICE = 'see-through'
DIRECTORY = ROOT / '.model' / SERVICE
JOBS = resolve_generation_paths(ROOT, SERVICE)[0]
SOURCE = ROOT / '.local/see-through'
DEPS = ROOT / '.local/see-through-deps'
REVISION = 'e4cb250dc69defe6f982168dab684aa461552b5b'
MODELS = json.loads(Path(__file__).with_name('files.json').read_text())


def files():
    for component, model in MODELS.items():
        for name, (size, digest) in model['files'].items():
            yield component, name, size, digest


def identity(path, size, digest):
    if path.resolve() != path or not path.is_file():
        return None
    info = path.stat()
    if info.st_size != size:
        return None
    return [digest, info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns]


def verified_identity(path, size, digest):
    before = identity(path, size, digest)
    if not before:
        return None
    # Hub의 일반 파일은 Git blob ID, LFS 파일은 SHA-256을 사용한다.
    hasher = hashlib.sha256() if len(digest) == 64 else hashlib.sha1(f'blob {size}\0'.encode())
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 << 20), b''):
            hasher.update(block)
    if hasher.hexdigest() == digest and before == identity(path, size, digest):
        return before
    return None


def prepare():
    from workflow.common.model_huggingface_download import tracked_hf_hub_download
    verified = {}
    for component, name, size, digest in files():
        folder = DIRECTORY / component
        path = folder / name
        if path.resolve() != path:
            raise ValueError(f'모델 경로에 심볼릭 링크가 있습니다 · {component}/{name}')
        record = verified_identity(path, size, digest)
        if not record:
            model = MODELS[component]
            tracked_hf_hub_download(repo_id=model['repo'], revision=model['revision'],
                                    filename=name, local_dir=folder, force_download=path.is_file())
            record = verified_identity(path, size, digest)
        if not record:
            raise ValueError(f'다운로드 파일 검증 실패 · {component}/{name}')
        verified[f'{component}/{name}'] = record
    write_record_atomically(DIRECTORY/'.verified', verified)


def missing_files():
    try:
        verified = json.loads((DIRECTORY/'.verified').read_text())
    except (OSError, ValueError):
        verified = {}
    missing = []
    for component, name, size, digest in files():
        key = f'{component}/{name}'
        current = identity(DIRECTORY/key, size, digest)
        if not current or not isinstance(verified, dict) or current != verified.get(key):
            missing.append(key)
    return missing


def runtime_ready():
    requirements = Path(__file__).with_name('requirements.txt').read_text().splitlines()
    for requirement in requirements:
        package, version = requirement.split('==')
        if not (DEPS / f"{package.replace('-', '_')}-{version}.dist-info/METADATA").is_file():
            return False
    if not all(p.is_file() for p in (ROOT / '.venv/bin/python', SOURCE / 'common/utils/inference_utils.py',
                                     DEPS / 'psd_tools/__init__.py', DEPS / 'pycocotools/__init__.py')):
        return False
    return subprocess.run(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'], capture_output=True,
                          text=True).stdout.strip() == REVISION


def validate():
    if missing_files() or not runtime_ready():
        raise ValueError('See-through 모델 파일과 전용 실행 환경을 확인하세요.')
