"""Prepare forms for newly completed conversation proposals, including after restart."""
from workflow.common.gpu_job_contract import (
    MINIMAX_IMAGE_SERVICE,
    MINIMAX_VIDEO_SERVICE,
    WORKER_CANCELLED_STATE,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_QUEUED_STATE,
    WORKER_RUNNING_STATE,
)
from workflow.domains.hermes_agent.command_ids import HERMES_DETAIL_COMMAND, MINIMAX_FORM_PREPARE_COMMAND
import json
import logging
from pathlib import Path
import re

from workflow.domains.hermes_agent.delegation_proposal import parse_hermes_image_proposal, parse_hermes_video_proposal
from workflow.domains.hermes_agent.image_selection import select_image_proposal
from workflow.domains.hermes_agent.video_selection import select_video_proposal


def advance_form_marker(path, dispatch):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024:
        raise ValueError('폼 준비 기록 오류')
    marker = json.loads(path.read_text(encoding='utf-8'))
    session, job = marker.get('session_id'), marker.get('job_id')
    if (
        set(marker) != {'session_id', 'job_id'}
        or not isinstance(session, str)
        or not re.fullmatch('[a-f0-9]{32}', session)
        or not isinstance(job, str)
        or not re.fullmatch('\\d{4}-\\d{2}-\\d{2}_\\d{2}-\\d{2}-\\d{2}-[a-f0-9]{8}', job)
        or path.parent.name != job
    ):
        raise ValueError('폼 준비 원본 오류')
    detail = dispatch(HERMES_DETAIL_COMMAND, {'id':job})
    state = detail.get('status', {}).get('status')
    if state in (WORKER_QUEUED_STATE, WORKER_RUNNING_STATE, 'unknown'):
        return 'waiting'
    if state != WORKER_COMPLETED_STATE:
        if state not in (WORKER_FAILED_STATE, WORKER_CANCELLED_STATE, 'canceled'):
            return 'waiting'
        path.unlink()
        return 'skipped'
    answer, request = detail.get('final_response'), detail.get('request')
    if detail.get('final_response_truncated') or not isinstance(answer, str) or not isinstance(request, dict):
        return 'waiting'
    # Other tools and incomplete/ambiguous proposals do not create instances.
    service = None
    try:
        if 'HERMES_IMAGE_PROPOSAL' in answer:
            value = select_image_proposal(parse_hermes_image_proposal(answer), request)
            if value.get('service') == MINIMAX_IMAGE_SERVICE: service = value['service']
        elif 'HERMES_VIDEO_PROPOSAL' in answer:
            value = select_video_proposal(parse_hermes_video_proposal(answer), request)
            if value.get('service') == MINIMAX_VIDEO_SERVICE: service = value['service']
    except ValueError:
        path.unlink()
        return 'skipped'
    if not service:
        path.unlink()
        return 'skipped'
    # The gateway validates the completed job and session again.  An interrupted
    # prepare is idempotent and the marker remains until it succeeds.
    dispatch(MINIMAX_FORM_PREPARE_COMMAND, {'session_id':session, 'proposal_job_id':job, 'service':service})
    path.unlink()
    return 'prepared'


def watch_form_markers(root, stop, dispatch, interval=5):
    root = Path(root) / '.tmp/test/hermes-agent/jobs'
    logger = logging.getLogger(__name__)
    while not stop.is_set():
        if root.is_dir() and not root.is_symlink():
            for marker in root.glob('*/minimax-form-pending.json'):
                if stop.is_set(): return
                if marker.parent.is_symlink(): continue
                try:
                    advance_form_marker(marker, dispatch)
                except (OSError, RuntimeError, ValueError, TypeError, KeyError):
                    logger.warning('MiniMax 폼 준비를 확인할 수 없습니다 (%s)', marker.parent.name)
        stop.wait(interval)
