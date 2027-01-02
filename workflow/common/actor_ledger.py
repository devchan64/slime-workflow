"""캐릭터 원장의 버전별 출처와 이미지 참조를 함께 확인한다."""
from workflow.common.asset_registrations import MANIFEST_PATH, RegistrationEdit
from functools import lru_cache
from copy import deepcopy
from threading import Lock
from hashlib import sha256
import json
import yaml
from workflow.common.strict_yaml import UniqueConfigLoader
from pathlib import Path


ASSETS_DIRECTORY = 'assets'


@lru_cache(maxsize=8)
def _actor_document(raw):
    """매번 해시 검증을 마친 동일 원문만 재사용하고 내부 레코드를 외부에 넘기지 않는다."""
    return yaml.load(raw, Loader=UniqueConfigLoader)


def read_actor_source(current_metadata_path, *, include_actor_height=False):
    current_metadata_path = Path(current_metadata_path).absolute()
    current_assets_root = next((current_parent_path for current_parent_path in current_metadata_path.parents
                                if current_parent_path.name == ASSETS_DIRECTORY),None)
    if not current_assets_root:
        return None
    current_repository_root = current_assets_root.parent
    current_relative_path = current_metadata_path.relative_to(current_repository_root).as_posix()
    current_path_parts = current_relative_path.split('/')
    if current_relative_path.startswith('assets/sprites/monsters/registered/'):
        current_actor_names = ['monster-'+current_path_parts[4]]
    elif current_relative_path.startswith('assets/sprites/monsters/standing-v1/'):
        current_actor_names = ['monster-'+current_metadata_path.name.rsplit('-idle-',1)[0]]
    elif current_relative_path.startswith('assets/characters/') and '/animations/' in current_relative_path:
        current_actor_names = [current_actor_kind+'-'+current_path_parts[2] for current_actor_kind in ('player','companion')]
    else:
        return None
    current_ledger_root = current_repository_root/'ledger'
    if not current_ledger_root.exists():
        return None
    current_manifest_path = current_ledger_root/'manifest.yaml'
    if current_manifest_path.resolve()!=current_manifest_path:
        raise ValueError('캐릭터 원장 경로 이탈')
    current_manifest_data = yaml.load(current_manifest_path.read_bytes(), Loader=UniqueConfigLoader)
    if current_manifest_data['schemaVersion']!=3:
        raise ValueError('캐릭터 출처 이관이 필요합니다.')
    current_file_names = ['actors/'+current_actor_name+'.yaml' for current_actor_name in current_actor_names
                          if 'actors/'+current_actor_name+'.yaml' in current_manifest_data['actors']]
    if len(current_file_names)!=1:
        raise ValueError('캐릭터 원장 누락 또는 중복 '+current_relative_path)
    current_actor_path = current_ledger_root/current_file_names[0]
    if current_actor_path.resolve()!=current_actor_path:
        raise ValueError('캐릭터 원장 링크 거절')
    current_actor_bytes = current_actor_path.read_bytes()
    if sha256(current_actor_bytes).hexdigest()!=current_manifest_data['actors'][current_file_names[0]]:
        raise ValueError('캐릭터 원장 해시 불일치')
    current_actor_document = _actor_document(current_actor_bytes)
    current_metadata_hash = sha256(read_asset_bytes(current_metadata_path)).hexdigest()
    current_sheet_rows = [current_sheet_row for current_sheet_row in current_actor_document['sprite_sheet_versions']['rows']
                          if current_sheet_row[4]==current_relative_path and current_sheet_row[6]==current_metadata_hash]
    if len(current_sheet_rows)!=1:
        raise ValueError('시트 버전과 원장이 다릅니다. DB 자동 반영 상태를 확인하세요.')
    current_sheet_row = current_sheet_rows[0]
    current_source_record = deepcopy(current_sheet_row[5])
    current_source_bytes = json.dumps(current_source_record,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if sha256(current_source_bytes).hexdigest()!=current_sheet_row[7]:
        raise ValueError('캐릭터 출처 해시 불일치')
    current_image_record, = [current_image_row for current_image_row in current_actor_document['image_versions']['rows']
                             if current_image_row[:2]==current_sheet_row[2:4]]
    current_image_record = deepcopy(current_image_record)
    current_image_path = Path(current_image_record[2])
    if current_image_path.parent!=Path(current_relative_path).parent or current_image_path.suffix!='.png':
        raise ValueError('캐릭터 시트 이미지 경로 오류')
    if include_actor_height:
        # 출처 원문과 해시는 보존하고 편집기 표시용 값만 별도로 전달한다.
        actor_profile_table = current_actor_document['sprite_profiles']
        actor_profile_row, = actor_profile_table['rows']
        if actor_profile_table['columns'] != 'profile_id actor_kind display_name artwork_direction retired height_percent'.split():
            raise ValueError('캐릭터 프로필 열 오류')
        if current_file_names[0] != f'actors/{actor_profile_row[1]}-{actor_profile_row[0]}.yaml':
            raise ValueError('캐릭터 프로필 소유자 오류')
        actor_height_percent = actor_profile_row[5]
        if actor_height_percent is not None and (type(actor_height_percent) is not int or not 0 < actor_height_percent <= 2147483647):
            raise ValueError('캐릭터 키 비율 오류')
        return current_source_record, current_sheet_row[7], current_image_record, actor_height_percent
    return current_source_record,current_sheet_row[7],current_image_record


@lru_cache(maxsize=2)
def projected_versions(root, generation):
    # 워크플로와 DB 검증기는 동일한 복원기를 사용한다.
    from runpy import run_path
    projection = Path(__file__).resolve().parents[3] / 'slime-assets/asset_service/animation_projection.py'
    versions = run_path(str(projection))['project_ledger'](root / 'ledger')
    if sha256((root / MANIFEST_PATH).read_bytes()).digest() != generation:
        raise ValueError('애니메이션 복원 중 원장 세대 변경')
    return versions


@lru_cache(maxsize=2)
def registered_hashes(root, registry_digest):
    from workflow.common.map_tile_assets import load_registered_tiles
    return {key: value['sha256'] for key, value in load_registered_tiles(root)[1].items()}


_hashes_lock = Lock()
_projection_lock = Lock()


def prepare_animation_index(root, generation):
    """전체 시트 검색에서 등록부 조회와 병행한다. 조회 도중 세대가 바뀌면 결과를 사용하지 않는다."""
    with _projection_lock:
        projected_versions(root, generation)
    if sha256((root / MANIFEST_PATH).read_bytes()).digest() != generation:
        raise ValueError('애니메이션 조회 중 원장 세대 변경')


def read_asset_bytes(path, expected=None):
    if isinstance(path, RegistrationEdit):
        return path.read_bytes()
    path = Path(path)
    if not path.name.endswith('.animation.json'):
        return path.read_bytes()
    assets = next((parent for parent in path.parents if parent.name == ASSETS_DIRECTORY), None)
    if assets is None or not (assets.parent / 'ledger/manifest.yaml').exists():
        return path.read_bytes()
    root = assets.parent.resolve()
    key = path.resolve().relative_to(root).as_posix()
    registry = root / 'ledger/manifest.yaml'
    generation = sha256(registry.read_bytes()).digest()
    if expected is None:
        with _hashes_lock:
            expected = registered_hashes(root, generation)[key]
    with _projection_lock:
        raw = projected_versions(root, generation).get(key, {}).get(expected)
    if sha256(registry.read_bytes()).digest() != generation:
        raise ValueError('애니메이션 조회 중 원장 세대 변경')
    if raw is None:
        raise ValueError('해당 버전의 애니메이션 원장이 없습니다. ' + key)
    return raw.encode()


def encode_animation_record(record):
    # 편집자가 입력한 1과 1.0은 DB의 동일한 numeric 값으로 정규화된다.
    for frame in record['frames']:
        for axis in ('x', 'y'):
            value = frame['anchor'][axis]
            if isinstance(value, float) and value.is_integer():
                frame['anchor'][axis] = int(value)
    return json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
