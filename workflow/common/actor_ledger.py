"""캐릭터 원장의 버전별 출처와 이미지 참조를 함께 확인한다."""
from hashlib import sha256
import json
from pathlib import Path


def read_actor_source(current_metadata_path):
    current_metadata_path = Path(current_metadata_path).absolute()
    current_assets_root = next((current_parent_path for current_parent_path in current_metadata_path.parents
                                if current_parent_path.name=='assets'),None)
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
    current_manifest_data = json.loads(current_manifest_path.read_bytes())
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
    current_actor_document = json.loads(current_actor_bytes)
    current_metadata_hash = sha256(current_metadata_path.read_bytes()).hexdigest()
    current_sheet_rows = [current_sheet_row for current_sheet_row in current_actor_document['sprite_sheet_versions']['rows']
                          if current_sheet_row[4]==current_relative_path and current_sheet_row[6]==current_metadata_hash]
    if len(current_sheet_rows)!=1:
        raise ValueError('시트 버전과 원장이 다릅니다. DB 자동 반영 상태를 확인하세요.')
    current_sheet_row = current_sheet_rows[0]
    current_source_record = current_sheet_row[5]
    current_source_bytes = json.dumps(current_source_record,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if sha256(current_source_bytes).hexdigest()!=current_sheet_row[7]:
        raise ValueError('캐릭터 출처 해시 불일치')
    current_image_record, = [current_image_row for current_image_row in current_actor_document['image_versions']['rows']
                             if current_image_row[:2]==current_sheet_row[2:4]]
    current_image_path = Path(current_image_record[2])
    if current_image_path.parent!=Path(current_relative_path).parent or current_image_path.suffix!='.png':
        raise ValueError('캐릭터 시트 이미지 경로 오류')
    return current_source_record,current_sheet_row[7],current_image_record
