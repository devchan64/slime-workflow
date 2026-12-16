"""에셋 원장의 등록 행을 조회하고 편집한 행만 에셋 서비스 트랜잭션에 전달한다."""
from functools import lru_cache
from pathlib import Path
import json
from hashlib import sha256
import os
import subprocess
import sys
import yaml

from workflow.common.strict_yaml import UniqueConfigLoader

SERVICE_ROOT = Path(__file__).resolve().parents[3] / 'slime-assets'


@lru_cache(maxsize=3)
def catalog_bytes(root, generation):
    result = subprocess.run([sys.executable, '-m', 'asset_service.registrations', str(root)],
                            cwd=SERVICE_ROOT, check=True, capture_output=True)
    records = json.loads(result.stdout)
    return yaml.dump(records, Dumper=yaml.CSafeDumper, allow_unicode=True, sort_keys=False).encode()


def registration_bytes(root):
    root = Path(root).resolve()
    manifest = root / 'ledger/manifest.yaml'
    return catalog_bytes(root, manifest.read_bytes())


def registration_changes(before, after):
    def by_path(raw):
        items = yaml.load(raw, Loader=UniqueConfigLoader)['assets']
        indexed = {item['path']:item for item in items}
        if len(items) != len(indexed):
            raise ValueError('에셋 경로 중복')
        return indexed
    old, new = by_path(before), by_path(after)
    changed = sorted(path for path in old.keys() | new.keys() if old.get(path) != new.get(path))
    return {'before':[old[p] for p in changed if p in old], 'after':[new[p] for p in changed if p in new]}


class RegistrationEdit:
    """파일 편집 묶음에서 등록 변경을 식별하는 메모리 객체. 디스크 경로로 변환할 수 없다."""
    @classmethod
    def open(cls, root):
        return cls(root)

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.original = None

    def __hash__(self):
        return hash(self.root)

    def __eq__(self, other):
        return isinstance(other, RegistrationEdit) and other.root == self.root

    name = 'asset_registrations'

    def __str__(self):
        return 'content.asset_registrations'

    def __lt__(self, other):
        return str(self) < str(other)

    def __gt__(self, other):
        return str(self) > str(other)

    def resolve(self):
        return self.root / 'ledger/manifest.yaml'

    def is_symlink(self):
        return self.resolve().is_symlink()

    def exists(self):
        return self.resolve().is_file()

    def is_file(self):
        return self.exists()

    def read_bytes(self):
        raw = registration_bytes(self.root)
        if self.original is None:
            self.original = raw
        return raw

    def read_text(self, encoding='utf-8'):
        return self.read_bytes().decode(encoding)

    def write_text(self, text, encoding='utf-8'):
        self.write_bytes(text.encode(encoding))

    def write_bytes(self, raw):
        if self.original is None:
            raise ValueError('등록 정보 편집 기준이 없습니다.')
        changes = registration_changes(self.original, raw)
        if changes['before'] or changes['after']:
            if os.environ.get('SLIME_CONTENT_SERVICE_ORIGIN') and os.environ.get('SLIME_CONTENT_STORAGE') == 'database':
                from workflow.domains.map_assets.database_client import execute_content_api_request
                digest = sha256(self.resolve().read_bytes()).hexdigest()
                result = execute_content_api_request('POST', '/internal/v1/content/registrations',
                                                     dict(changes, manifest=digest))
                if result['published'] != sha256(self.resolve().read_bytes()).hexdigest():
                    raise ValueError('등록 변경 발행 해시 불일치')
                self.original = raw
                return
            if self.root != SERVICE_ROOT:
                raise ValueError('등록 정보 저장소 오류')
            interpreter = SERVICE_ROOT / '.local/venvs/asset-service/bin/python'
            subprocess.run([str(interpreter), '-m', 'asset_service.registration_store'],
                           cwd=SERVICE_ROOT, check=True, input=json.dumps(changes).encode())
        self.original = raw


def physical_files(files):
    return {path:value for path,value in files.items() if not isinstance(path, RegistrationEdit)}
