"""편집 요청의 DB 접수, 맵별 원장, 등록된 실행 파일까지 같은 변경인지 확인한다."""
from workflow.domains.map_assets.source_contract import MAP_SOURCES_MATCHED, SPRITE_PROPERTIES_PATH
from workflow.domains.map_assets.database_contract import CONTENT_STATUS_PATH
from workflow.common.content_storage import (
    CONTENT_STORAGE_VARIABLE, CONTENT_ORIGIN_VARIABLE, DATABASE_STORAGE_MODE, uses_content_database,
)

from workflow.common.asset_contract import ASSET_ROOT_VARIABLE
from workflow.common.asset_registrations import registration_edit, RegistrationEdit
from workflow.common.map_consumer_lock import resolve_map_consumer_lock
from hashlib import sha256
import os
from pathlib import Path
from time import monotonic, sleep
from typing import NamedTuple

import yaml
from workflow.common.map_ledger import MapLedgerLoader, canonical_map_bytes, read_map_ledger
from workflow.domains.map_assets.database_client import execute_content_api_request
from workflow.domains.map_assets.database_snapshot import execute_content_snapshot_cycle
from workflow.domains.map_assets.source_consistency import inspect_hermes_map_sources
from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document


MAP_LEDGER_DIRECTORY = 'ledger/maps'
MAP_CHANGES_PATH = '/internal/v1/content/map-changes'
MAP_ASSET_DIRECTORY = 'assets/maps'
BATTLEFIELD_DOCUMENT_PREFIX = 'terrain/battlefields/'
MAP_PALETTE_TABLE = 'map_palette_documents'
MAP_PUBLICATION_TIMEOUT_SECONDS = 30
MAP_PUBLICATION_POLL_SECONDS = 0.25


class MapChangeSubmission(NamedTuple):
    database_save_result: dict
    expected_map_revisions: dict[str, int]
    expected_map_documents: dict[str, dict]
    consumer_lock_path: Path
    expected_source_bytes: dict[Path | RegistrationEdit, bytes]


def configured_map_repository():
    current_asset_location = os.environ.get(ASSET_ROOT_VARIABLE)
    if (
        not current_asset_location
        or not uses_content_database()
        or not os.environ.get(CONTENT_ORIGIN_VARIABLE)
    ):
        return None
    current_asset_root = Path(current_asset_location).resolve()
    if not (current_asset_root / MAP_LEDGER_DIRECTORY).is_dir():
        return None
    return current_asset_root


def read_map_publication(current_expected_generation):
    current_service_status = execute_content_api_request('GET', CONTENT_STATUS_PATH)
    if current_service_status.get('generation') != current_expected_generation:
        raise ValueError('맵 DB 세대가 변경되었습니다. 원장과 실행 파일을 다시 확인하세요.')
    current_table_status = current_service_status.get('tableLedger')
    if not isinstance(current_table_status, dict) or current_table_status.get('last_error'):
        raise ValueError('맵 원장 발행 서비스 상태를 확인하세요.')
    if current_table_status.get('pending_transactions') != 0:
        return None
    return current_table_status.get('published_hash')


class MapPublicationTimeout(ValueError):
    """요청이 이미 접수된 상태에서 같은 세대의 발행 확인 시간이 지났다."""


def wait_for_map_publication(current_next_generation):
    """발행 작업자도 등록 잠금이 필요하므로 잠금 밖에서 같은 세대의 발행만 기다린다."""
    current_wait_deadline = monotonic() + MAP_PUBLICATION_TIMEOUT_SECONDS
    while True:
        current_published_hash = read_map_publication(current_next_generation)
        if current_published_hash:
            return current_published_hash
        if monotonic() >= current_wait_deadline:
            raise MapPublicationTimeout('맵 원장 발행 대기 시간 초과')
        sleep(MAP_PUBLICATION_POLL_SECONDS)


def synchronize_published_map(
    current_asset_root,
    current_map_submission: MapChangeSubmission,
    current_next_generation,
    current_published_hash,
):
    """다시 획득한 등록 잠금 안에서 원장과 편집 요청을 대조한 뒤 실행 파일까지 확인한다."""
    if read_map_publication(current_next_generation) != current_published_hash:
        raise ValueError('등록 잠금을 다시 얻는 동안 맵 원장 변경')
    current_updated_ledger = read_map_ledger(current_asset_root)
    if (
        current_updated_ledger is None
        or sha256(current_updated_ledger[2]).hexdigest() != current_published_hash
    ):
        raise ValueError('새 맵 원장 발행 해시 불일치')
    published_map_documents, published_map_revisions, _ = current_updated_ledger
    expected_map_documents = current_map_submission.expected_map_documents
    for current_document_path, current_document_value in expected_map_documents.items():
        expected_document_revision = current_map_submission.expected_map_revisions[current_document_path]
        published_document_value = published_map_documents.get(current_document_path)
        if (
            published_map_revisions.get(current_document_path) != expected_document_revision
            or canonical_map_bytes(published_document_value) != canonical_map_bytes(current_document_value)
        ):
            raise ValueError('발행된 맵과 편집 내용 불일치')
    current_sync_result = execute_content_snapshot_cycle(
        None,
        expected_map_generation=current_next_generation,
        expected_map_sources=current_map_submission.expected_source_bytes,
    )
    if (
        current_sync_result.get('ledgerSynced') is not True
        or current_sync_result.get('generation') != current_next_generation
        or inspect_hermes_map_sources(current_asset_root, current_map_submission.consumer_lock_path)['status']
        != MAP_SOURCES_MATCHED
    ):
        raise ValueError('실행 파일과 등록부·잠금의 동기화 결과 불일치')
    for current_document_path, current_document_value in expected_map_documents.items():
        current_output_record = load_unique_yaml_document(
            current_asset_root / MAP_ASSET_DIRECTORY / current_document_path
        )
        if canonical_map_bytes(current_output_record) != canonical_map_bytes(current_document_value):
            raise ValueError('저장한 맵 실행 파일의 내용 불일치')
    final_map_ledger = read_map_ledger(current_asset_root)
    if (
        final_map_ledger is None
        or final_map_ledger[:2] != current_updated_ledger[:2]
        or read_map_publication(current_next_generation) != sha256(final_map_ledger[2]).hexdigest()
    ):
        raise ValueError('저장 확인 중 맵 원장 변경')


def save_published_map_changes(current_asset_root, current_map_id, current_database_request):
    if current_asset_root != configured_map_repository() or current_asset_root is None:
        raise ValueError('맵별 원장과 에셋 API 연결이 필요합니다.')
    with registration_edit(current_asset_root):
        current_map_submission = submit_map_changes(current_asset_root, current_database_request)
    current_save_result = current_map_submission.database_save_result
    current_next_generation = current_database_request['expectedGeneration'] + 1
    try:
        if (
            current_save_result.get('saved') is not True
            or current_save_result.get('generation') != current_next_generation
            or current_save_result.get('revisions') != current_map_submission.expected_map_revisions
        ):
            raise ValueError('저장 응답의 세대 또는 revision 불일치')
        current_published_hash = wait_for_map_publication(current_next_generation)
        with registration_edit(current_asset_root):
            synchronize_published_map(
                current_asset_root, current_map_submission, current_next_generation, current_published_hash
            )
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as current_sync_error:
        raise RuntimeError(
            f'DB 접수 후 동기화 확인 실패 ({current_database_request["requestId"]}). '
            f'재저장 전에 database-status와 database-sync를 확인하세요. {current_sync_error}'
        ) from current_sync_error
    return {
        'saved': True,
        'map': current_map_id,
        'generation': current_next_generation,
        'revisions': current_map_submission.expected_map_revisions,
        'ledgerSynced': True,
    }


def submit_map_changes(current_asset_root, current_database_request) -> MapChangeSubmission:
    """등록 잠금 안에서 저장 전 원본을 확보하고 DB에 한 번만 요청한다."""
    current_expected_generation = current_database_request['expectedGeneration']
    current_original_ledger = read_map_ledger(current_asset_root)
    if (
        current_original_ledger is None
        or read_map_publication(current_expected_generation) != sha256(current_original_ledger[2]).hexdigest()
    ):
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
    if inspect_hermes_map_sources(current_asset_root, current_consumer_lock)['status'] != MAP_SOURCES_MATCHED:
        raise ValueError('저장 전 맵 실행 파일과 등록부·잠금 불일치')
    current_expected_sources = {}
    for current_document_path in current_expected_documents:
        current_source_path = current_asset_root / MAP_ASSET_DIRECTORY / current_document_path
        current_expected_sources[current_source_path] = current_source_path.read_bytes()
    current_registration_edit = RegistrationEdit.open(current_asset_root)
    current_expected_sources[current_registration_edit] = current_registration_edit.read_bytes()
    current_expected_sources[current_consumer_lock] = current_consumer_lock.read_bytes()
    current_battlefield_documents = [
        current_document_record
        for current_document_path, current_document_record in current_expected_documents.items()
        if current_document_path.startswith(BATTLEFIELD_DOCUMENT_PREFIX)
    ]
    if current_battlefield_documents:
        from workflow.domains.map_assets.battlefield_validation import (
            resolve_battlefield_validation_connection,
            validate_battlefield_candidate_sources,
        )

        current_game_origin, current_game_secret = resolve_battlefield_validation_connection()
        current_property_path = current_asset_root / SPRITE_PROPERTIES_PATH
        for current_document_record in current_battlefield_documents:
            current_property_bytes = validate_battlefield_candidate_sources(
                current_asset_root,
                current_document_record,
                current_expected_generation,
                current_game_origin,
                current_game_secret,
            )
            if (
                current_property_path in current_expected_sources
                and current_expected_sources[current_property_path] != current_property_bytes
            ):
                raise ValueError('전투필드 검증 중 공용 빌보드 속성이 변경되었습니다.')
            current_expected_sources[current_property_path] = current_property_bytes
    # 팔레트를 도입한 원장에서만 기존 편집기의 배치 변경을 고정 버전에 다시 연결한다.
    current_manifest_record = yaml.load(current_original_ledger[2], Loader=MapLedgerLoader)
    if MAP_PALETTE_TABLE in current_manifest_record['tables']:
        current_database_request = dict(
            current_database_request,
            documents=[
                current_change_record
                if 'paletteDocument' in current_change_record
                else dict(current_change_record, preservePalette=True)
                for current_change_record in current_database_request['documents']
            ],
        )
    # 접수 결과가 불명확할 때는 자동 재시도하지 않는다. 다시 쓰기 전에 requestId로 접수 기록을 확인한다.
    current_save_result = execute_content_api_request('POST', MAP_CHANGES_PATH, current_database_request)
    return MapChangeSubmission(
        database_save_result=current_save_result,
        expected_map_revisions=current_expected_revisions,
        expected_map_documents=current_expected_documents,
        consumer_lock_path=current_consumer_lock,
        expected_source_bytes=current_expected_sources,
    )
