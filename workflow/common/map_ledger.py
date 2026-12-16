"""발행된 맵 원장을 실행용 문서와 편집용 revision으로 복원한다."""
from hashlib import sha256
import json
from pathlib import Path
import re

import yaml
from workflow.common.strict_yaml import load_unique_mapping


class MapLedgerLoader(getattr(yaml, 'CSafeLoader', yaml.SafeLoader)):
    """맵 원장은 문자열 키만 허용한다."""

    def construct_mapping(self, node, deep=False):
        current_mapping_values = load_unique_mapping(self, node)
        if not all(isinstance(current_field_name, str) for current_field_name in current_mapping_values):
            raise ValueError('맵 원장 키는 문자열이어야 합니다.')
        return current_mapping_values


MAP_LEDGER_FILE = re.compile(r'maps/(outdoor|cities|battlefields|world|shared|encounters)/[a-z][a-z0-9_-]*\.yaml')
MAP_ENCOUNTER_PATH = 'battlefield_encounters.yaml'


def canonical_map_bytes(current_document_record):
    return json.dumps(current_document_record, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(',', ':')).encode()


def read_map_ledger(current_asset_root):
    current_ledger_root = Path(current_asset_root).resolve() / 'ledger'
    current_manifest_path = current_ledger_root / 'manifest.yaml'
    if not current_ledger_root.exists() and not current_ledger_root.is_symlink():
        return None
    if current_manifest_path.resolve() != current_manifest_path:
        raise ValueError('맵 매니페스트 링크 거절')
    current_manifest_bytes = current_manifest_path.read_bytes()
    current_manifest_data = yaml.load(current_manifest_bytes, Loader=MapLedgerLoader)
    if (not isinstance(current_manifest_data, dict)
            or set(current_manifest_data) != {'schemaVersion', 'generation', 'actors', 'tables'}
            or type(current_manifest_data['schemaVersion']) is not int or current_manifest_data['schemaVersion'] != 3
            or not isinstance(current_manifest_data['tables'], dict)):
        raise ValueError('맵 원장 매니페스트 형식 오류')
    current_generation_hash = current_manifest_data.pop('generation')
    if current_generation_hash != sha256(canonical_map_bytes(current_manifest_data)).hexdigest():
        raise ValueError('맵 원장 매니페스트 세대 불일치')
    current_table_record = current_manifest_data['tables']['map_documents']
    current_file_hashes = current_table_record['files']
    if set(current_file_hashes) == {'map_documents.yaml'} and not (current_ledger_root / 'maps').exists():
        return None
    current_loaded_documents = {}
    current_encounter_records = {}
    current_document_revisions = {}
    for current_file_name, current_file_hash in current_file_hashes.items():
        current_file_path = current_ledger_root / current_file_name
        if not MAP_LEDGER_FILE.fullmatch(current_file_name) or current_file_path.resolve() != current_file_path:
            raise ValueError('맵 원장 파일 경로 오류')
        current_file_bytes = current_file_path.read_bytes()
        if sha256(current_file_bytes).hexdigest() != current_file_hash:
            raise ValueError('맵 원장 파일 해시 불일치 ' + current_file_name)
        current_file_record = yaml.load(current_file_bytes, Loader=MapLedgerLoader)
        if not isinstance(current_file_record, dict) or not current_file_record:
            raise ValueError('맵 원장 파일 구조 오류')
        if current_file_name.startswith('maps/encounters/'):
            if current_file_record.keys() - {'maps', 'mapBattlefields', 'mapRegions'}:
                raise ValueError('조우 원장 필드 오류')
            current_encounter_records[current_file_path.stem] = current_file_record
            continue
        current_file_record.pop('registrations', None)
        for current_document_path, current_document_value in current_file_record.items():
            if (current_document_path in current_loaded_documents or not isinstance(current_document_value, dict)
                    or set(current_document_value) != {'managementId', 'revision', 'data'}
                    or not isinstance(current_document_value['managementId'], str)
                    or not isinstance(current_document_value['data'], dict)
                    or type(current_document_value['revision']) is not int or current_document_value['revision'] < 1):
                raise ValueError('맵 원장 경로 중복 또는 문서 형식 오류 ' + current_document_path)
            current_document_revisions[current_document_path] = current_document_value.pop('revision')
            current_loaded_documents[current_document_path] = current_document_value
    for current_map_id, current_encounter_record in current_encounter_records.items():
        for current_field_name, current_field_value in current_encounter_record.items():
            current_field_values = current_loaded_documents.get(MAP_ENCOUNTER_PATH, {}).get('data', {}).get(current_field_name)
            if not isinstance(current_field_values, dict) or current_map_id in current_field_values:
                raise ValueError('공용 조우 문서 누락 또는 중복')
            current_field_values[current_map_id] = current_field_value
    if (len(current_loaded_documents) != current_table_record['count']
            or current_manifest_path.read_bytes() != current_manifest_bytes):
        raise ValueError('맵 원장 문서 수 불일치 또는 조회 중 세대 변경')
    return current_loaded_documents, current_document_revisions, current_manifest_bytes


def project_registered_maps(current_asset_root, current_payload_record, current_registry_record):
    current_map_ledger = read_map_ledger(current_asset_root)
    if current_map_ledger is None:
        return current_payload_record['mapDocuments'], None
    current_map_documents, current_map_revisions, current_manifest_bytes = current_map_ledger
    if (current_map_revisions != current_payload_record['mapRevisions']
            or canonical_map_bytes(current_map_documents) != canonical_map_bytes(current_payload_record['mapDocuments'])):
        raise ValueError('DB와 맵별 원장의 내용 또는 revision이 다릅니다. 발행 완료 후 다시 시도하세요.')
    current_registered_paths = {current_asset_entry['path'].removeprefix('assets/maps/')
                                for current_asset_entry in current_registry_record['assets']
                                if current_asset_entry['path'].startswith('assets/maps/')
                                and current_asset_entry['path'].endswith('.yaml')}
    current_registered_paths.discard('sprite-display-properties.yaml')
    current_missing_paths = current_registered_paths - current_map_documents.keys()
    if current_missing_paths:
        raise ValueError('등록된 맵의 원장 누락 ' + min(current_missing_paths))
    # 등록부 밖의 보존 전장은 원장에서만 유지한다. 실행 인덱스가 가리키는 전장은 반드시 등록해야 한다.
    current_active_battlefields = current_map_documents.get('terrain/index.yaml', {}).get('data', {}).get('includes', {}).get('battlefields', {})
    for current_document_name in current_map_documents.keys() - current_registered_paths:
        if (not current_document_name.startswith('terrain/battlefields/')
                or current_document_name.removeprefix('terrain/') in current_active_battlefields.values()):
            raise ValueError('실행 맵 등록 누락 ' + current_document_name)
    return {current_document_name: current_map_documents[current_document_name]
            for current_document_name in sorted(current_registered_paths)}, current_manifest_bytes
