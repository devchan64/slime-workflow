"""세션에 저장된 직접 접수의 기록 상태를 워크플로우 목록에 보탠다."""
from datetime import datetime, timedelta, timezone
from collections import Counter
import hashlib
import json
import re

from workflow.common.gpu_job_contract import (
    MINIMAX_IMAGE_SERVICE, WRITER_AGENT_SERVICE, WORKER_CANCELLED_STATE, WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE, WORKER_QUEUED_STATE, WORKER_RUNNING_STATE,
)
from .delegation_states import (
    DELEGATION_RECEIPT_ACCEPTED, DELEGATION_RECEIPT_NOT_FOUND,
    DELEGATION_RECEIPT_REJECTED, DELEGATION_RECEIPT_UNKNOWN,
)
from .gpu_handoff_contract import (
    HANDOFF_STATE_APPROVED, HANDOFF_STATE_WAITING_RELEASE, HANDOFF_STATE_SUBMITTING,
    HANDOFF_STATE_CANCEL_WAITING_RELEASE, HANDOFF_STATE_CANCEL_RELOAD_QUEUED,
    HANDOFF_STATE_CANCEL_RELOADING, HANDOFF_STATE_CANCELLED, HANDOFF_STATE_WITHDRAWN,
    HANDOFF_STATE_REJECTED_RELOAD_QUEUED, HANDOFF_STATE_REJECTED_RELOADING,
    HANDOFF_STATE_REJECTED, HANDOFF_STATE_RUNNING,
)
from .writer_stages import writer_stage_job_status
from .delegation_store import HermesDelegationStore
from .session_store import HermesSessionStore


UNKNOWN_PROPOSAL_STATUS = 'unknown'
UNKNOWN_HANDOFF_STATUS = 'unknown'
LEGACY_CANCELLED_STATUS = 'canceled'
IMAGE_HANDOFF_STATUS = {
    HANDOFF_STATE_APPROVED: WORKER_QUEUED_STATE,
    HANDOFF_STATE_WAITING_RELEASE: WORKER_QUEUED_STATE,
    HANDOFF_STATE_SUBMITTING: WORKER_QUEUED_STATE,
    HANDOFF_STATE_CANCEL_WAITING_RELEASE: WORKER_RUNNING_STATE,
    HANDOFF_STATE_CANCEL_RELOAD_QUEUED: WORKER_RUNNING_STATE,
    HANDOFF_STATE_CANCEL_RELOADING: WORKER_RUNNING_STATE,
    HANDOFF_STATE_CANCELLED: WORKER_CANCELLED_STATE,
    HANDOFF_STATE_WITHDRAWN: WORKER_CANCELLED_STATE,
    HANDOFF_STATE_REJECTED_RELOAD_QUEUED: WORKER_RUNNING_STATE,
    HANDOFF_STATE_REJECTED_RELOADING: WORKER_RUNNING_STATE,
    HANDOFF_STATE_REJECTED: WORKER_FAILED_STATE,
}
# 이미지 실행 여부는 원 작업에서 확인한다. 작가는 양도 기록만으로도 실행 중으로 표시한다.
WRITER_HANDOFF_STATUS = {**IMAGE_HANDOFF_STATUS, HANDOFF_STATE_RUNNING: WORKER_RUNNING_STATE}


def proposal_queue_status(handoff_status_table, current_handoff_state, current_receipt_state):
    """작업 조회 전에는 양도 상태를 우선하고 접수 거절만 실패로 확정한다."""
    fallback_queue_status = (
        WORKER_FAILED_STATE if current_receipt_state == DELEGATION_RECEIPT_REJECTED else UNKNOWN_PROPOSAL_STATUS
    )
    return handoff_status_table.get(current_handoff_state, fallback_queue_status)


def _matches_created_dates(created, filters):
    if not filters.get('created_from') and not filters.get('created_through'):
        return True
    try:
        timestamp = datetime.fromisoformat(created)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        day = timestamp.astimezone(timezone(timedelta(hours=9))).date().isoformat()
    except (TypeError, ValueError):
        return False
    return (not filters.get('created_from') or day >= filters['created_from']) and (not filters.get('created_through') or day <= filters['created_through'])




def append_session_image_proposals(result, payload, job_reader, session_root=None):
    """세션 메시지에 속한 MiniMax 이미지 제안의 접수만 현재 원본과 함께 표시한다."""
    from .delegation_proposal import parse_hermes_image_proposal
    from .image_source_operations import read_hermes_image_source_job
    from .gpu_handoff_store import GpuHandoffStore
    session_id = payload['session_id']
    store = HermesSessionStore(session_root) if session_root is not None else HermesSessionStore()
    messages = store.read_session_record(session_id)['messages']
    snapshot = hashlib.sha256(json.dumps(messages, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    if result.get('session_message_snapshot', snapshot) != snapshot:
        raise ValueError('세션 이력이 조회 중 변경되었습니다. 다시 조회하세요.')
    receipts = HermesDelegationStore()
    filters = payload.get('search_filters', {})
    rows = list(result.get('direct_jobs', []))
    known = {(row.get('generator'), row.get('source_job_id')) for row in [*result['steps'], *rows] if row.get('source_job_id')}
    candidates = [(index, item) for index, item in enumerate(messages) if isinstance(item.get('job_id'), str)]
    job_counts = Counter(item['job_id'] for _, item in candidates)
    seen = set()
    unreadable = 0
    for index, message in reversed(candidates[-100:]):
        proposal_job = message['job_id']
        if proposal_job in seen:
            continue
        seen.add(proposal_job)
        if job_counts[proposal_job] != 1:
            unreadable += 1
            continue
        try:
            record = job_reader(proposal_job)
            if not isinstance(record, dict) or not isinstance(record.get('status'), dict):
                raise ValueError('작업 기록 형식 오류')
        except (OSError, ValueError, KeyError, TypeError):
            unreadable += 1
            continue
        job_state = record['status'].get('status')
        if job_state not in (WORKER_COMPLETED_STATE, WORKER_QUEUED_STATE, WORKER_RUNNING_STATE, WORKER_FAILED_STATE, WORKER_CANCELLED_STATE, LEGACY_CANCELLED_STATUS):
            unreadable += 1
            continue
        if job_state != WORKER_COMPLETED_STATE:
            continue
        answer = record.get('final_response')
        if record.get('final_response_truncated') or not isinstance(answer, str):
            unreadable += 1
            continue
        if not 'HERMES_IMAGE_PROPOSAL' in answer:
            continue
        try:
            from .image_selection import select_image_proposal
            proposal = select_image_proposal(parse_hermes_image_proposal(answer), record.get('request') or {})
            service = proposal.get('service')
            if service != MINIMAX_IMAGE_SERVICE:
                continue
            from .proposal_receipt import proposal_request_id
            request_id = proposal_request_id(session_id, proposal_job, service)
        except (OSError, ValueError, KeyError, TypeError):
            unreadable += 1
            continue
        try:
            receipt = receipts.read_service_delegation(request_id, service)
        except (OSError, ValueError, KeyError, TypeError):
            receipt = {'state': DELEGATION_RECEIPT_UNKNOWN}
        handoff_state = None
        observed_at = None
        if receipt.get('state') in (DELEGATION_RECEIPT_NOT_FOUND, DELEGATION_RECEIPT_REJECTED):
            try:
                handoff = GpuHandoffStore().read(request_id)
                if handoff is None:
                    if receipt.get('state') == DELEGATION_RECEIPT_NOT_FOUND:
                        continue
                    handoff_state = HANDOFF_STATE_REJECTED
                    observed_at = datetime.now(timezone.utc).isoformat()
                else:
                    if handoff['session_id'] != session_id or handoff['service'] != service:
                        raise ValueError('GPU 양도 요청이 제안과 일치하지 않습니다.')
                    handoff_state = handoff['state']
                    observed_at = datetime.now(timezone.utc).isoformat()
            except (OSError, ValueError, KeyError, TypeError):
                handoff_state = UNKNOWN_HANDOFF_STATUS
        job_id = receipt.get('job_id') if receipt.get('state') == DELEGATION_RECEIPT_ACCEPTED else None
        if job_id and (service, job_id) in known:
            continue
        state = proposal_queue_status(IMAGE_HANDOFF_STATUS, handoff_state, receipt.get('state'))
        if job_id:
            try:
                state = read_hermes_image_source_job(service, job_id)['status']
                observed_at = datetime.now(timezone.utc).isoformat()
            except (OSError, ValueError, KeyError, TypeError):
                pass
        if state == LEGACY_CANCELLED_STATUS: state = WORKER_CANCELLED_STATE
        if payload['category'] not in ('', 'image') or payload['state'] not in ('', state):
            continue
        if (filters.get('generator') and filters['generator'].lower() not in service.lower()) or filters.get('run_id'):
            continue
        if filters.get('job_id') and not any(filters['job_id'].lower() in (value or '').lower() for value in (job_id, request_id, proposal_job)):
            continue
        created = message.get('created_at') or ''
        if not _matches_created_dates(created, filters): continue
        rows.append({'source_kind':'image_proposal','generator':service,'category':'image','state':state,
                     'source_job_id':job_id,'request_id':request_id,'proposal_job_id':proposal_job,
                     'handoff_state':handoff_state,'receipt_state':receipt.get('state'),
                     'created_at':created,'observed_at':observed_at,
                     'message_offset':len(messages)-index-1,'message_snapshot':snapshot})
        if job_id: known.add((service, job_id))
    final_messages = store.read_session_record(session_id)['messages']
    final_snapshot = hashlib.sha256(json.dumps(final_messages, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    if final_snapshot != snapshot:
        raise ValueError('세션 이력이 조회 중 변경되었습니다. 다시 조회하세요.')
    return {**result, 'session_message_snapshot':snapshot, 'queried_at':datetime.now(timezone.utc).isoformat(),
            'direct_jobs':rows, 'direct_truncated':result.get('direct_truncated', False) or len(candidates)>100,
            'image_proposal_unreadable_count':unreadable}


def append_session_writer_proposals(result,payload,job_reader,session_root=None):
    """작가 제안의 공유 접수 기록을 세션 작업 목록에 연결한다."""
    from .delegation_proposal import parse_hermes_writer_proposal
    from .gpu_handoff_kimodo import _derived_id
    from .gpu_handoff_store import GpuHandoffStore
    from .writer_operations import read_writer_job_review
    session_id=payload['session_id'];store=HermesSessionStore(session_root) if session_root is not None else HermesSessionStore()
    messages=store.read_session_record(session_id)['messages']
    snapshot=hashlib.sha256(json.dumps(messages,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if result.get('session_message_snapshot',snapshot)!=snapshot:raise ValueError('세션 이력이 조회 중 변경되었습니다. 다시 조회하세요.')
    rows=list(result.get('direct_jobs',[]));filters=payload.get('search_filters',{});receipts=HermesDelegationStore()
    candidates=[(index,item) for index,item in enumerate(messages) if isinstance(item.get('job_id'),str)]
    counts=Counter(item['job_id'] for _,item in candidates);unreadable=0
    for index,message in reversed(candidates[-100:]):
        job=message['job_id']
        if counts[job]!=1:continue
        from .writer_direct_bridge import writer_direct_request_id
        direct_id = writer_direct_request_id(job)
        try:
            direct = receipts.read_service_delegation(direct_id, WRITER_AGENT_SERVICE)
        except (OSError, ValueError, KeyError, TypeError):
            unreadable += 1
            continue
        if direct['state'] != DELEGATION_RECEIPT_NOT_FOUND:
            writer_job = direct.get('job_id') if direct['state'] == DELEGATION_RECEIPT_ACCEPTED else None
            state = UNKNOWN_PROPOSAL_STATUS
            if writer_job:
                try:
                    stage = read_writer_job_review(writer_job, current_include_diagnostics=False)['stage']
                    state = writer_stage_job_status(stage)
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            if payload['category'] or payload['state'] not in ('', state) or filters.get('run_id'):continue
            if filters.get('generator') and filters['generator'].lower() not in WRITER_AGENT_SERVICE:continue
            if filters.get('job_id') and not any(filters['job_id'].lower() in (value or '').lower() for value in (writer_job, direct_id, job)):continue
            created = message.get('created_at') or ''
            if not _matches_created_dates(created, filters):continue
            rows.append({'source_kind':'writer_proposal','generator':WRITER_AGENT_SERVICE,'category':'writer','state':state,'source_job_id':writer_job,
                         'request_id':direct_id,'proposal_job_id':job,'handoff_state':None,'receipt_state':direct['state'],
                         'created_at':created,'observed_at':datetime.now(timezone.utc).isoformat(),
                         'message_offset':len(messages)-index-1,'message_snapshot':snapshot})
            continue
        try:
            record=job_reader(job)
            if record['status'].get('status')!=WORKER_COMPLETED_STATE or record.get('final_response_truncated'):continue
            answer=record.get('final_response')
            if not isinstance(answer,str) or 'HERMES_WRITER_PROPOSAL' not in answer:continue
            parse_hermes_writer_proposal(answer)
            request_id='writer_'+hashlib.sha256(json.dumps([session_id,job],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            receipt=receipts.read_service_delegation(_derived_id('handoff_',request_id),WRITER_AGENT_SERVICE)
            handoff_store=GpuHandoffStore();handoff=handoff_store.read(request_id)
            if handoff is None:
                withdrawal=handoff_store.read_withdrawal(request_id,session_id)
                if withdrawal is not None:handoff={'session_id':session_id,'service':WRITER_AGENT_SERVICE,'state':HANDOFF_STATE_WITHDRAWN}
            if handoff and (handoff['session_id']!=session_id or handoff['service']!=WRITER_AGENT_SERVICE):raise ValueError('작가 양도 기록 불일치')
        except (OSError,ValueError,KeyError,TypeError):unreadable+=1;continue
        if receipt['state']==DELEGATION_RECEIPT_NOT_FOUND and handoff is None:continue
        handoff_state=handoff['state'] if handoff else None
        job_id=receipt.get('job_id') if receipt['state']==DELEGATION_RECEIPT_ACCEPTED else None
        state = proposal_queue_status(WRITER_HANDOFF_STATUS, handoff_state, receipt['state'])
        if job_id:
            try:
                stage=read_writer_job_review(job_id,current_include_diagnostics=False)['stage']
                state = writer_stage_job_status(stage)
            except (OSError,ValueError,KeyError,TypeError):pass
        if payload['category'] or payload['state'] not in ('',state) or filters.get('run_id'):continue
        if filters.get('generator') and filters['generator'].lower() not in WRITER_AGENT_SERVICE:continue
        if filters.get('job_id') and not any(filters['job_id'].lower() in (value or '').lower() for value in (job_id,request_id,job)):continue
        created=message.get('created_at') or ''
        if not _matches_created_dates(created,filters):continue
        rows.append({'source_kind':'writer_proposal','generator':WRITER_AGENT_SERVICE,'category':'writer','state':state,'source_job_id':job_id,
                     'request_id':request_id,'proposal_job_id':job,'handoff_state':handoff_state,'receipt_state':receipt['state'],
                     'created_at':created,'observed_at':datetime.now(timezone.utc).isoformat(),
                     'message_offset':len(messages)-index-1,'message_snapshot':snapshot})
    final=store.read_session_record(session_id)['messages']
    if hashlib.sha256(json.dumps(final,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()!=snapshot:raise ValueError('세션 이력이 조회 중 변경되었습니다. 다시 조회하세요.')
    return {**result,'direct_jobs':rows,'direct_truncated':result.get('direct_truncated',False) or len(candidates)>100,'writer_proposal_unreadable_count':unreadable}
