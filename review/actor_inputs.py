"""리뷰 사본의 배우 원장과 프론트엔드 잠금을 UI 생성 전에 대조한다."""
from hashlib import sha256
import json
from pathlib import Path

import yaml

from workflow.common.asset_registrations import MANIFEST_PATH
from workflow.common.review_publication import PublicationChanged, asset_root
from workflow.common.strict_yaml import UniqueConfigLoader

ACTOR_LOCK = 'actor-ledger.lock.yaml'
ACTORS = 'actors'
TABLES = 'tables'
SPRITE_PREFIX = 'sprite_'
ACTOR_DIRECTORY = 'actors'


def verify_actor_inputs(frontend: Path) -> None:
    """파일 누락·해시 차이는 다음 발행을 기다린다. 잘못된 YAML과 경로는 오류로 남긴다."""
    manifest_path = asset_root(frontend) / MANIFEST_PATH
    try:
        manifest = yaml.load(manifest_path.read_bytes(), Loader=UniqueConfigLoader)
        lock = yaml.load((frontend / ACTOR_LOCK).read_bytes(), Loader=UniqueConfigLoader)
        actors = manifest[ACTORS]
        expected = {ACTORS: actors}
        for name, descriptor in manifest[TABLES].items():
            if name.startswith(SPRITE_PREFIX):
                # 프론트엔드 loadActorLedger의 JSON.stringify와 같은 키 순서·구분자를 쓴다.
                data = json.dumps(descriptor, ensure_ascii=False, separators=(',', ':')).encode()
                expected[name] = sha256(data).hexdigest()
        if lock != expected:
            raise PublicationChanged(f'배우 원장과 {ACTOR_LOCK} 동기화 대기')
        for name, digest in actors.items():
            path = manifest_path.parent / name
            if path.parent != manifest_path.parent / ACTOR_DIRECTORY or path.resolve() != path:
                raise ValueError(f'배우 원장 경로 오류: {name}')
            if sha256(path.read_bytes()).hexdigest() != digest:
                raise PublicationChanged(f'배우 원본 동기화 대기: {name}')
    except FileNotFoundError as error:
        raise PublicationChanged(f'배우 발행 파일 대기: {error.filename}') from error
