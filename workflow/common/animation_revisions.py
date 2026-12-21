"""생성기와 등록기의 동작별 검수 회차를 하나의 잠금 아래 배정한다."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re

from workflow.common.generation_records import write_record_atomically

ANIMATION_REVIEW_ROOT = Path(__file__).resolve().parents[2] / '.tmp/test'
DEFAULT_ASSET_REPOSITORY = Path(__file__).resolve().parents[3] / 'slime-assets'
CANDIDATE_VERSION_PATTERN = re.compile(r'v1-r([1-9][0-9]{0,8})')


def validate_animation_identifier(animation_asset_identifier):
    if not isinstance(animation_asset_identifier, str) or not re.fullmatch(
            r'[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*', animation_asset_identifier):
        raise ValueError('애니메이션 ID 형식 오류')


def checked_history_directory(history_directory_path):
    if history_directory_path.resolve() != history_directory_path.absolute():
        raise ValueError('검수 이력 링크 경로 오류')
    history_directory_path.mkdir(parents=True, exist_ok=True)
    return history_directory_path


@contextmanager
def allocate_animation_revision(animation_asset_identifier, requested_version_label='test', *,
                                asset_repository_root=None, output_history_root=None, candidate_source_key=None,
                                imported_coordinate_path=None):
    """등록 영수증과 생성 기록을 구분해 생성 기록만으로 등록을 승인하지 않는다."""
    validate_animation_identifier(animation_asset_identifier)
    asset_repository_root = Path(asset_repository_root or os.environ.get('SLIME_ASSETS_ROOT', DEFAULT_ASSET_REPOSITORY)).resolve()
    generated_candidate_request = output_history_root is not None or candidate_source_key is not None
    revision_history_root = checked_history_directory(
        asset_repository_root / '.local/sprite-revisions' / animation_asset_identifier)
    history_directory_descriptor = os.open(revision_history_root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(history_directory_descriptor, fcntl.LOCK_EX)
        generated_history_root = checked_history_directory(revision_history_root / 'generated')
        greatest_revision_number = 0
        # 다른 출력 루트에서 가져온 좌표도 원본 검증에 성공한 경우에만 회차에 반영된다.
        if imported_coordinate_path:
            imported_coordinate_data = json.loads(Path(imported_coordinate_path).read_bytes())
            imported_source_record = imported_coordinate_data.get('source', {}) if isinstance(imported_coordinate_data, dict) else {}
            if isinstance(imported_source_record, dict) and imported_source_record.get('animationId') == animation_asset_identifier:
                imported_version_match = CANDIDATE_VERSION_PATTERN.fullmatch(str(imported_source_record.get('animationVersion')))
                if imported_version_match:
                    greatest_revision_number = int(imported_version_match[1])
        for receipt_directory_path in (revision_history_root, generated_history_root):
            for existing_receipt_path in receipt_directory_path.glob('v1-r*.json'):
                existing_revision_match = CANDIDATE_VERSION_PATTERN.fullmatch(existing_receipt_path.stem)
                if not existing_revision_match:
                    continue
                if existing_receipt_path.is_symlink() or not existing_receipt_path.is_file():
                    raise ValueError('테스트 회차 링크 또는 파일 오류')
                greatest_revision_number = max(greatest_revision_number, int(existing_revision_match[1]))
                if (candidate_source_key and receipt_directory_path == generated_history_root
                        and json.loads(existing_receipt_path.read_bytes()).get('sourceKey') == candidate_source_key):
                    if requested_version_label not in ('test', existing_receipt_path.stem):
                        raise ValueError('같은 후보에 다른 회차를 지정할 수 없습니다.')
                    yield existing_receipt_path.stem
                    return
        # 공용 영수증 도입 전에 생성된 실행 폴더도 다음 회차 계산에 포함한다.
        for review_output_root in {ANIMATION_REVIEW_ROOT, Path(output_history_root or ANIMATION_REVIEW_ROOT)}:
            animation_history_root = review_output_root / animation_asset_identifier
            if animation_history_root.is_symlink():
                raise ValueError('검수 이력 링크 경로 오류')
            for previous_output_path in animation_history_root.glob('*/v1-r*'):
                previous_revision_match = CANDIDATE_VERSION_PATTERN.fullmatch(previous_output_path.name)
                if not previous_revision_match and re.fullmatch(r'v1-r[1-9][0-9]{9,}', previous_output_path.name):
                    raise ValueError('기존 테스트 회차 한도 초과')
                if previous_revision_match:
                    greatest_revision_number = max(greatest_revision_number, int(previous_revision_match[1]))
        next_revision_label = f'v1-r{greatest_revision_number + 1}'
        if not CANDIDATE_VERSION_PATTERN.fullmatch(next_revision_label):
            raise ValueError('테스트 회차 한도 초과')
        if requested_version_label not in ('test', next_revision_label):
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
