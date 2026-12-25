"""편집 요청의 DB 접수, 맵별 원장, 등록된 실행 파일까지 같은 변경인지 확인한다."""
from workflow.common.asset_registrations import registration_edit, RegistrationEdit
from workflow.common.map_consumer_lock import resolve_map_consumer_lock
from hashlib import sha256
import os
from pathlib import Path
from time import monotonic, sleep

import yaml
from workflow.common.map_ledger import MapLedgerLoader, canonical_map_bytes, read_map_ledger
from workflow.domains.map_assets.database_client import execute_content_api_request
from workflow.domains.map_assets.database_snapshot import execute_content_snapshot_cycle
from workflow.domains.map_assets.source_consistency import inspect_hermes_map_sources
from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document


def configured_map_repository():
    current_asset_location = os.environ.get('SLIME_ASSETS_ROOT')
    if (not current_asset_location or os.environ.get('SLIME_CONTENT_STORAGE') != 'database'
            or not os.environ.get('SLIME_CONTENT_SERVICE_ORIGIN')):
        return None
    current_asset_root = Path(current_asset_location).resolve()
    if not (current_asset_root / 'ledger/maps').is_dir():
        return None
    return current_asset_root


def read_map_publication(current_expected_generation):
    current_service_status = execute_content_api_request('GET', '/internal/v1/content/status')
    if current_service_status.get('generation') != current_expected_generation:
        raise ValueError('맵 DB 세대가 변경되었습니다. 원장과 실행 파일을 다시 확인하세요.')
    current_table_status = current_service_status.get('tableLedger')
    if not isinstance(current_table_status, dict) or current_table_status.get('last_error'):
        raise ValueError('맵 원장 발행 서비스 상태를 확인하세요.')
    if current_table_status.get('pending_transactions') != 0:
        return None
    return current_table_status.get('published_hash')


def save_published_map_changes(current_asset_root, current_map_id, current_database_request):
    if current_asset_root != configured_map_repository() or current_asset_root is None:
        raise ValueError('맵별 원장과 에셋 API 연결이 필요합니다.')
    with registration_edit(current_asset_root):
        (current_save_result, current_expected_revisions, current_expected_documents,
         current_consumer_lock, current_expected_sources) = submit_map_changes(
            current_asset_root, current_database_request
        )
    current_next_generation = current_database_request['expectedGeneration'] + 1
    # 발행 작업자도 등록 잠금이 필요하다. 발행을 기다린 뒤 잠금을 다시 잡고 세대와 파일을 대조한다.
    try:
        if (current_save_result.get('saved') is not True or current_save_result.get('generation') != current_next_generation
                or current_save_result.get('revisions') != current_expected_revisions):
            raise ValueError('저장 응답의 세대 또는 revision 불일치')
        current_wait_deadline = monotonic() + 30
        while True:
            current_published_hash = read_map_publication(current_next_generation)
            if current_published_hash:
                break
            if monotonic() >= current_wait_deadline:
                raise ValueError('맵 원장 발행 대기 시간 초과')
            sleep(0.25)
        with registration_edit(current_asset_root):
            if read_map_publication(current_next_generation) != current_published_hash:
                raise ValueError('등록 잠금을 다시 얻는 동안 맵 원장 변경')
            current_updated_ledger = read_map_ledger(current_asset_root)
            if current_updated_ledger is None or sha256(current_updated_ledger[2]).hexdigest() != current_published_hash:
                raise ValueError('새 맵 원장 발행 해시 불일치')
            for current_document_path, current_document_value in current_expected_documents.items():
                if (current_updated_ledger[1].get(current_document_path) != current_expected_revisions[current_document_path]
                        or canonical_map_bytes(current_updated_ledger[0].get(current_document_path)) != canonical_map_bytes(current_document_value)):
                    raise ValueError('발행된 맵과 편집 내용 불일치')
            current_sync_result = execute_content_snapshot_cycle(None, expected_map_generation=current_next_generation,
                                                                 expected_map_sources=current_expected_sources)
            if (current_sync_result.get('ledgerSynced') is not True or current_sync_result.get('generation') != current_next_generation
                    or inspect_hermes_map_sources(current_asset_root, current_consumer_lock)['status'] != 'matched'):
                raise ValueError('실행 파일과 등록부·잠금의 동기화 결과 불일치')
            for current_document_path, current_document_value in current_expected_documents.items():
                current_output_record = load_unique_yaml_document(current_asset_root / 'assets/maps' / current_document_path)
                if canonical_map_bytes(current_output_record) != canonical_map_bytes(current_document_value):
                    raise ValueError('저장한 맵 실행 파일의 내용 불일치')
            final_ledger = read_map_ledger(current_asset_root)
            if (final_ledger is None or final_ledger[:2] != current_updated_ledger[:2]
                    or read_map_publication(current_next_generation) != sha256(final_ledger[2]).hexdigest()):
                raise ValueError('저장 확인 중 맵 원장 변경')
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as current_sync_error:
        raise RuntimeError(f"DB 접수 후 동기화 확인 실패 ({current_database_request['requestId']}). "
                           f"재저장 전에 database-status와 database-sync를 확인하세요. {current_sync_error}") from current_sync_error
    return {'saved': True, 'map': current_map_id, 'generation': current_next_generation,
            'revisions': current_expected_revisions, 'ledgerSynced': True}



def submit_map_changes(current_asset_root, current_database_request):
    """등록 잠금 안에서 저장 전 원본을 확보하고 DB에 한 번만 요청한다."""
    current_expected_generation = current_database_request['expectedGeneration']
    current_original_ledger = read_map_ledger(current_asset_root)
    if (current_original_ledger is None or read_map_publication(current_expected_generation)
            != sha256(current_original_ledger[2]).hexdigest()):
        raise ValueError('DB와 로컬 맵 원장의 발행 상태가 다릅니다.')
    current_expected_revisions = {}
    current_expected_documents = {}
    for current_change_record in current_database_request['documents']:
        current_document_path = current_change_record['path']
        if current_original_ledger[1].get(current_document_path) != current_change_record['revision']:
            raise ValueError('편집 기준 revision이 변경되었습니다.')
        current_expected_revisions[current_document_path] = current_change_record['revision'] + 1
        current_expected_documents[current_document_path] = current_change_record['document']
    current_consumer_lock = resolve_map_consumer_lock(current_asset_root)
    if inspect_hermes_map_sources(current_asset_root, current_consumer_lock)['status'] != 'matched':
        raise ValueError('저장 전 맵 실행 파일과 등록부·잠금 불일치')
    current_expected_sources = {current_asset_root / current_source_name: (current_asset_root / current_source_name).read_bytes()
                                for current_source_name in [*(
                                    'assets/maps/' + current_document_path for current_document_path in current_expected_documents)]}
    registration = RegistrationEdit.open(current_asset_root)
    current_expected_sources[registration] = registration.read_bytes()
    current_expected_sources[current_consumer_lock] = current_consumer_lock.read_bytes()
    current_battlefield_documents = [current_document_record for current_document_path, current_document_record in current_expected_documents.items()
                                     if current_document_path.startswith('terrain/battlefields/')]
    if current_battlefield_documents:
        from workflow.domains.map_assets.battlefield_validation import resolve_battlefield_validation_connection, validate_battlefield_candidate_sources
        current_game_origin, current_game_secret = resolve_battlefield_validation_connection()
        current_property_path = current_asset_root / 'assets/maps/sprite-display-properties.yaml'
        for current_document_record in current_battlefield_documents:
            current_property_bytes = validate_battlefield_candidate_sources(current_asset_root, current_document_record,
                current_expected_generation, current_game_origin, current_game_secret)
            if current_property_path in current_expected_sources and current_expected_sources[current_property_path] != current_property_bytes:
                raise ValueError('전투필드 검증 중 공용 빌보드 속성이 변경되었습니다.')
            current_expected_sources[current_property_path] = current_property_bytes
    # 팔레트를 도입한 원장에서만 기존 편집기의 배치 변경을 고정 버전에 다시 연결한다.
    current_manifest_record = yaml.load(current_original_ledger[2], Loader=MapLedgerLoader)
    if 'map_palette_documents' in current_manifest_record['tables']:
        current_database_request = dict(current_database_request, documents=[
            current_change_record if 'paletteDocument' in current_change_record else dict(current_change_record, preservePalette=True)
            for current_change_record in current_database_request['documents']])
    # 접수 결과가 불명확할 때는 자동 재시도하지 않는다. 다시 쓰기 전에 requestId로 접수 기록을 확인한다.
    current_save_result = execute_content_api_request('POST', '/internal/v1/content/map-changes', current_database_request)
    return (current_save_result, current_expected_revisions, current_expected_documents,
            current_consumer_lock, current_expected_sources)
