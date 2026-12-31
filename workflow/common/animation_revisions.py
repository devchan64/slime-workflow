"""생성기와 등록기의 동작별 검수 회차를 하나의 잠금 아래 배정한다."""
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo
import fcntl
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re

from workflow.common.asset_contract import ASSET_REPOSITORY_NAME
from workflow.domains.character_animation.anchor_contract import (
    ANCHOR_REQUEST_FILENAME, ANCHOR_RESULT_FILENAME, COORDINATES_FILENAME,
)
from workflow.common.generation_records import write_record_atomically

AUTO_REVISION = 'test'
MAIN_VERSION = 'main'
ADOPTED_VERSIONS = (MAIN_VERSION, 'v1')
ANCHOR_ENTRY_PAGE = 'anchors.html'
ANIMATION_REVIEW_ROOT = Path(__file__).resolve().parents[2] / '.tmp/test'
DEFAULT_ASSET_REPOSITORY = Path(__file__).resolve().parents[3] / ASSET_REPOSITORY_NAME
REVIEW_TIME_ZONE = ZoneInfo('Asia/Seoul')
CANDIDATE_VERSION_PATTERN = re.compile(
    r'(?:(?:v1-)?r|r(?P<year>[0-9]{2})[.])(?P<number>[1-9][0-9]{0,8})'
)


def current_review_year():
    return datetime.now(REVIEW_TIME_ZONE).strftime('%y')


def revision_sort_key(match):
    """연도 없는 과거 후보는 연도별 후보보다 앞에 둔다."""
    return (int(match['year']) if match['year'] else -1, int(match['number']))


def annual_revision_number(match, year):
    """과거 회차는 재사용할 수 있지만 올해의 새 번호를 점유하지 않는다."""
    return int(match['number']) if match and match['year'] == year else 0


def validate_animation_identifier(animation_asset_identifier):
    if not isinstance(animation_asset_identifier, str) or not re.fullmatch(
            r'[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*', animation_asset_identifier):
        raise ValueError('애니메이션 ID 형식 오류')


def checked_history_directory(history_directory_path):
    if history_directory_path.resolve() != history_directory_path.absolute():
        raise ValueError('검수 이력 링크 경로 오류')
    history_directory_path.mkdir(parents=True, exist_ok=True)
    return history_directory_path


def anchor_source_digest(source, frames, artifact_type, coordinate_mode):
    # 앵커와 접점은 편집 대상이다. 시트와 셀 배치는 발급 시점에 고정한다.
    cells = [{key: frame[key] for key in ('frameId', 'direction', 'image', 'rect')} for frame in frames]
    return sha256(json.dumps([source, cells, artifact_type, coordinate_mode], sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def anchor_receipt_path(source):
    identifier = source['animationId']
    validate_animation_identifier(identifier)
    version = source['animationVersion']
    if not CANDIDATE_VERSION_PATTERN.fullmatch(version):
        raise ValueError('확정본 main·v1 또는 발급된 리비전이 필요합니다.')
    root = Path(os.environ.get('SLIME_ASSETS_ROOT', DEFAULT_ASSET_REPOSITORY)).resolve()
    path = root / '.local/sprite-revisions' / identifier / 'generated' / (version + '.json')
    if path.resolve() != path or not path.is_file():
        raise ValueError('앵커 회차 발급 기록이 없습니다. 검수 화면을 다시 생성하세요.')
    return path


def unique_receipt_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError('회차 발급 기록에 중복 필드가 있습니다.')
    return fields


def read_generated_receipt(path, identifier):
    receipt = json.loads(path.read_bytes(), object_pairs_hook=unique_receipt_fields)
    if (not isinstance(receipt, dict) or receipt.get('animationId') != identifier
            or receipt.get('version') != path.stem or 'sourceKey' not in receipt):
        raise ValueError('회차 발급 정보 불일치')
    return receipt


def read_anchor_receipt(path, source):
    receipt = read_generated_receipt(path, source['animationId'])
    if receipt['version'] != source['animationVersion'] or receipt['sourceKey'] is not None:
        raise ValueError('앵커 회차 발급 정보 불일치')
    return receipt


REVIEW_FILE_ROOT = Path(__file__).resolve().parents[2] / '.tmp'


def verify_sheet_files(directory, sheets):
    if directory.resolve() != directory or not directory.is_relative_to(REVIEW_FILE_ROOT):
        raise ValueError('검수 시트 폴더 경로 오류')
    for sheet in sheets:
        path = directory / sheet['image']
        if (path.name != sheet['image'] or path.is_symlink() or not path.is_file()
                or sha256(path.read_bytes()).hexdigest() != sheet['sha256']):
            raise ValueError('검수 시트 파일이 변경되었거나 없습니다. 검수 화면을 다시 생성하세요.')


def bind_anchor_revision(source, frames, directory, artifact_type, coordinate_mode):
    """생성기가 배정 잠금을 보유한 동안 새 검수 회차에만 출처를 기록한다."""
    path = anchor_receipt_path(source)
    receipt = read_anchor_receipt(path, source)
    if 'anchorSourceSha256' in receipt:
        raise ValueError('이미 발급된 앵커 회차입니다.')
    verify_sheet_files(directory, source['sheets'])
    receipt['sheetDirectory'] = directory.relative_to(REVIEW_FILE_ROOT).as_posix()
    receipt['anchorSourceSha256'] = anchor_source_digest(source, frames, artifact_type, coordinate_mode)
    write_record_atomically(path, receipt)


def verify_anchor_revision(document):
    source = document['source']
    path = anchor_receipt_path(source)
    descriptor = os.open(path.parent.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # 생성 도중 실패하여 회수된 번호는 저장할 수 없다.
        fcntl.flock(descriptor, fcntl.LOCK_SH)
        receipt = read_anchor_receipt(anchor_receipt_path(source), source)
        directory = receipt.get('sheetDirectory')
        if (not isinstance(directory, str) or not directory or Path(directory).is_absolute()
                or receipt.get('anchorSourceSha256') != anchor_source_digest(
                    source, document['frames'], document['artifactType'], document['coordinateMode'])):
            raise ValueError('앵커 발급 기록과 시트·프레임·좌표 형식 불일치. 검수 화면을 다시 생성하세요.')
        verify_sheet_files(REVIEW_FILE_ROOT / directory, source['sheets'])
    finally:
        os.close(descriptor)


def saved_anchor_source(directory):
    # 결과 파일이 손상되면 같은 저장의 좌표와 요청 사본에서 회차만 읽는다.
    for name in (ANCHOR_RESULT_FILENAME, COORDINATES_FILENAME, ANCHOR_REQUEST_FILENAME):
        path = directory / name
        if not path.exists() or path.is_symlink():
            continue
        try:
            record = json.loads(path.read_bytes())
            if name == ANCHOR_REQUEST_FILENAME:
                record = record['document']
            source = record['source']
            if isinstance(source['animationId'], str) and isinstance(source['animationVersion'], str):
                return source
        except (ValueError, KeyError, TypeError, OSError):
            pass
        logging.getLogger(__name__).warning('손상된 앵커 이력 확인 필요 %s', path)
    logging.getLogger(__name__).warning('회차 확인 불가, 원본 보존 %s', directory)
    return None


def previous_anchor_revision(identifier, year):
    # 공통 발급 이전의 저장 기록과 화면에서 숨긴 기록도 회차를 점유한다.
    history = ANIMATION_REVIEW_ROOT / 'animation-anchor-edits'
    greatest = 0
    for directory in history.glob('*/*'):
        if not directory.is_dir() or directory.resolve() != directory.absolute():
            continue
        source = saved_anchor_source(directory)
        if source and source['animationId'] == identifier:
            match = CANDIDATE_VERSION_PATTERN.fullmatch(source['animationVersion'])
            if match:
                greatest = max(greatest, annual_revision_number(match, year))
    return greatest


@contextmanager
def allocate_animation_revision(animation_asset_identifier, requested_version_label=AUTO_REVISION, *,
                                asset_repository_root=None, output_history_root=None, candidate_source_key=None,
                                imported_coordinate_path=None):
    """등록 영수증과 생성 기록을 구분해 생성 기록만으로 등록을 승인하지 않는다."""
    validate_animation_identifier(animation_asset_identifier)
    if candidate_source_key is not None and (not isinstance(candidate_source_key, str) or not candidate_source_key.strip()):
        raise ValueError('후보 출처 키 오류')
    asset_repository_root = Path(asset_repository_root or os.environ.get('SLIME_ASSETS_ROOT', DEFAULT_ASSET_REPOSITORY)).resolve()
    generated_candidate_request = output_history_root is not None or candidate_source_key is not None
    revision_history_root = checked_history_directory(
        asset_repository_root / '.local/sprite-revisions' / animation_asset_identifier)
    history_directory_descriptor = os.open(revision_history_root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(history_directory_descriptor, fcntl.LOCK_EX)
        generated_history_root = checked_history_directory(revision_history_root / 'generated')
        year = current_review_year()
        greatest_revision_number = previous_anchor_revision(animation_asset_identifier, year)
        # 다른 출력 루트에서 가져온 좌표도 원본 검증에 성공한 경우에만 회차에 반영된다.
        if imported_coordinate_path:
            imported_coordinate_data = json.loads(Path(imported_coordinate_path).read_bytes())
            imported_source_record = imported_coordinate_data.get('source', {}) if isinstance(imported_coordinate_data, dict) else {}
            if isinstance(imported_source_record, dict) and imported_source_record.get('animationId') == animation_asset_identifier:
                imported_version_match = CANDIDATE_VERSION_PATTERN.fullmatch(str(imported_source_record.get('animationVersion')))
                if imported_version_match:
                    greatest_revision_number = max(greatest_revision_number, annual_revision_number(imported_version_match, year))
        reusable_version = None
        for receipt_directory_path in (revision_history_root, generated_history_root):
            for existing_receipt_path in receipt_directory_path.glob('*.json'):
                existing_revision_match = CANDIDATE_VERSION_PATTERN.fullmatch(existing_receipt_path.stem)
                if not existing_revision_match:
                    continue
                if existing_receipt_path.is_symlink() or not existing_receipt_path.is_file():
                    raise ValueError('테스트 회차 링크 또는 파일 오류')
                greatest_revision_number = max(greatest_revision_number, annual_revision_number(existing_revision_match, year))
                if candidate_source_key is None or receipt_directory_path != generated_history_root:
                    continue
                # 손상된 기록도 번호를 점유한다. 다른 후보에 같은 번호를 발급하지 않는다.
                try:
                    receipt = read_generated_receipt(existing_receipt_path, animation_asset_identifier)
                except ValueError:
                    logging.getLogger(__name__).warning('회차 재사용 제외, 원본 보존 %s', existing_receipt_path)
                    continue
                if receipt['sourceKey'] != candidate_source_key:
                    continue
                if reusable_version is not None:
                    raise ValueError('같은 후보에 여러 회차가 발급되어 이력 확인이 필요합니다.')
                reusable_version = existing_receipt_path.stem
        if reusable_version is not None:
            if requested_version_label not in (AUTO_REVISION, reusable_version):
                raise ValueError('같은 후보에 다른 회차를 지정할 수 없습니다.')
            yield reusable_version
            return
        # 공용 영수증 도입 전에 생성된 실행 폴더도 다음 회차 계산에 포함한다.
        for review_output_root in {ANIMATION_REVIEW_ROOT, Path(output_history_root or ANIMATION_REVIEW_ROOT)}:
            animation_history_root = review_output_root / animation_asset_identifier
            if animation_history_root.is_symlink():
                raise ValueError('검수 이력 링크 경로 오류')
            for previous_output_path in animation_history_root.glob('*/*'):
                previous_revision_match = CANDIDATE_VERSION_PATTERN.fullmatch(previous_output_path.name)
                if not previous_revision_match and re.fullmatch(r'(?:(?:v1-)?r|r[0-9]{2}[.])[1-9][0-9]{9,}', previous_output_path.name):
                    raise ValueError('기존 테스트 회차 한도 초과')
                if previous_revision_match:
                    greatest_revision_number = max(greatest_revision_number, annual_revision_number(previous_revision_match, year))
        next_revision_label = f'r{year}.{greatest_revision_number + 1}'
        if not CANDIDATE_VERSION_PATTERN.fullmatch(next_revision_label):
            raise ValueError('테스트 회차 한도 초과')
        if requested_version_label not in (AUTO_REVISION, next_revision_label):
            raise ValueError('다음 테스트 회차는 ' + next_revision_label + '입니다.')
        # 생성 실패는 같은 번호로 다시 시도한다. 등록기는 작성 완료 후 별도 채택 영수증을 남긴다.
        generated_receipt_path = generated_history_root / (next_revision_label + '.json')
        if generated_candidate_request:
            write_record_atomically(generated_receipt_path, dict(animationId=animation_asset_identifier,
                version=next_revision_label, sourceKey=candidate_source_key))
        try:
            yield next_revision_label
        except BaseException:
            if generated_candidate_request:
                generated_receipt_path.unlink(missing_ok=True)
            raise
    finally:
        os.close(history_directory_descriptor)
