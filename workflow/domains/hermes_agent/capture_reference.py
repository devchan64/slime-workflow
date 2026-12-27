"""Resolve a completed map capture to verified reference bytes, never an arbitrary path."""
from workflow.common.gpu_job_contract import WORKER_COMPLETED_STATE
from workflow.domains.hermes_agent.capture_contract import (
    CAPTURE_PNG_FORMAT,
    CAPTURE_RGBA_MODE,
    MAP_REVIEW_SERVICE,
)
from workflow.domains.hermes_agent.delegation_states import DELEGATION_RECEIPT_ACCEPTED
import hashlib
import json
import os
import stat
from pathlib import Path

from workflow.domains.hermes_agent.capture_status import (
    read_bounded_capture_record, read_capture_delegation_status,
    verify_capture_result_files,
)
from workflow.domains.hermes_agent.delegation_store import HERMES_DELEGATION_ID_PATTERN


def read_map_capture_reference(store, request_id, workflow_root):
    """Return immutable bytes and provenance only for an authenticated completed receipt."""
    if not isinstance(request_id, str) or not HERMES_DELEGATION_ID_PATTERN.fullmatch(request_id):
        raise ValueError('캡처 접수 ID 형식 오류')
    root = Path(workflow_root)
    status = read_capture_delegation_status(store, request_id, MAP_REVIEW_SERVICE, root)
    receipt, job = status.get('receipt') or {}, status.get('job') or {}
    if (
        receipt.get('state') != DELEGATION_RECEIPT_ACCEPTED
        or job.get('status') != WORKER_COMPLETED_STATE
        or job.get('result_available') is not True
    ):
        raise ValueError('완료된 맵 캡처를 확인할 수 없습니다.')
    job_id = receipt['job_id']
    job_dir = root / '.tmp' / 'test' / 'review-capture' / job_id
    request = json.loads(read_bounded_capture_record(job_dir / 'request.json'))
    result = json.loads(read_bounded_capture_record(job_dir / 'capture-result.json'))
    if (
        request.get('request_id') != request_id
        or request.get('service') != MAP_REVIEW_SERVICE
        or not verify_capture_result_files(result, MAP_REVIEW_SERVICE, root, request.get('settings'))
    ):
        raise ValueError('맵 캡처 결과가 변경되었거나 유효하지 않습니다.')
    image = Path(result['images']['map'])
    fd = os.open(image, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('맵 캡처 파일 형식 오류')
        data = stream.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise ValueError('맵 캡처 이미지 크기 초과')
    from PIL import Image
    import io
    with Image.open(io.BytesIO(data), formats=[CAPTURE_PNG_FORMAT]) as decoded:
        if decoded.mode != CAPTURE_RGBA_MODE or max(decoded.size) > 4096:
            raise ValueError('맵 캡처 이미지 형식 오류')
        decoded.load()
        if decoded.getchannel('A').getbbox() is None:
            raise ValueError('맵 캡처 이미지가 비어 있습니다.')
    return {'bytes': data, 'sha256': hashlib.sha256(data).hexdigest(),
            'request_id': request_id, 'job_id': job_id, 'settings': request['settings']}
