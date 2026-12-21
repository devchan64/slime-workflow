"""동작별 검수 이력에 한국 시간 실행 폴더와 새 회차를 배정한다."""
from contextlib import contextmanager
from datetime import datetime
from uuid import uuid4
from pathlib import Path
from zoneinfo import ZoneInfo

from workflow.common.animation_revisions import (
    ANIMATION_REVIEW_ROOT, CANDIDATE_VERSION_PATTERN, allocate_animation_revision,
)


@contextmanager
def reserve_candidate_directory(output_history_root, animation_asset_identifier, *, imported_coordinate_path=None):
    """이전 실행일시의 최대 회차를 이어가고 동시 실행의 중복 배정을 막는다."""
    with allocate_animation_revision(animation_asset_identifier, output_history_root=output_history_root,
                                     imported_coordinate_path=imported_coordinate_path) as candidate_version_label:
        animation_history_root = Path(output_history_root) / animation_asset_identifier
        current_execution_time = datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S')
        current_execution_root = animation_history_root / current_execution_time
        if current_execution_root.is_symlink():
            raise ValueError('검수 이력은 링크 디렉터리에 쓸 수 없습니다.')
        candidate_output_directory = current_execution_root / candidate_version_label
        candidate_output_directory.mkdir(parents=True)
        # 같은 동작의 다른 실행은 결과가 확정된 뒤 회차를 계산한다.
        try:
            yield candidate_output_directory
        except BaseException:
            candidate_output_directory.rename(current_execution_root / f'failed-{uuid4().hex}')
            raise
