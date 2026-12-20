"""동작별 검수 이력에 한국 시간 실행 폴더와 새 회차를 배정한다."""
from contextlib import contextmanager
from datetime import datetime
from uuid import uuid4
import fcntl
import os
from pathlib import Path
import re
from zoneinfo import ZoneInfo

CANDIDATE_VERSION_PATTERN = re.compile(r'v1-r([1-9][0-9]*)')
ANIMATION_REVIEW_ROOT = Path(__file__).resolve().parents[2] / '.tmp/test'


@contextmanager
def reserve_candidate_directory(output_history_root, animation_asset_identifier):
    """이전 실행일시의 최대 회차를 이어가고 동시 실행의 중복 배정을 막는다."""
    animation_history_root = Path(output_history_root) / animation_asset_identifier
    animation_history_root.mkdir(parents=True, exist_ok=True)
    history_directory_descriptor = os.open(animation_history_root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(history_directory_descriptor, fcntl.LOCK_EX)
        next_revision_number = 1 + max(
            (int(candidate_version_match[1]) for previous_output_path in animation_history_root.glob('*/v1-r*')
             if (candidate_version_match := CANDIDATE_VERSION_PATTERN.fullmatch(previous_output_path.name))),
            default=0)
        current_execution_time = datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S')
        current_execution_root = animation_history_root / current_execution_time
        if current_execution_root.is_symlink():
            raise ValueError('검수 이력은 링크 디렉터리에 쓸 수 없습니다.')
        candidate_output_directory = current_execution_root / f'v1-r{next_revision_number}'
        candidate_output_directory.mkdir(parents=True)
        # 같은 동작의 다른 실행은 결과가 확정된 뒤 회차를 계산한다.
        try:
            yield candidate_output_directory
        except BaseException:
            candidate_output_directory.rename(current_execution_root / f'failed-{uuid4().hex}')
            raise
    finally:
        os.close(history_directory_descriptor)
