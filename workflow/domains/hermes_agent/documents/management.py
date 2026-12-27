"""로컬 관리도구의 작가 에이전트 요청·작업·변경 미리보기 API."""
from .document_fields import DOCUMENT_ROOT_FIELD
from .job_contract import (
    APPLICATION_APPLIED_STATUS,
    APPLICATION_APPLYING_STATUS,
    APPLICATION_FILENAME,
    APPLICATION_ROLLBACK_CONFLICT_STATUS,
    APPLIED_STAGE,
    COMPLETED_STAGE,
    DEDUPLICATE_MODE,
    EDIT_MODE,
    FAILED_STAGE,
    INDEXING_STAGE,
    INTERRUPTED_STAGE,
    JOB_STATUS_FILENAME,
    LEARN_MODE,
    LEGACY_CANCELLED_STATUS,
    PREPARE_MODE,
    PREPARING_STAGE,
    PROPOSAL_FILENAME,
    QUEUED_STAGE,
    QUEUE_PROCESS_FILENAME,
    REASONING_STAGE,
    REVIEW_STAGE,
    SEARCHING_STAGE,
    STORY_BODY_OPERATION,
    STORY_MEMBERSHIP_OPERATION,
    UNKNOWN_STAGE,
    WRITER_PREPARATION_PATH,
    WRITE_MODE,
)
from workflow.common.gpu_job_contract import (
    WORKER_CANCELLED_STATE,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_STATUS_FILENAME,
)
from workflow.common.management_commands import MODEL_PREPARATION_RUNNING
from pathlib import Path
from contextlib import closing, contextmanager
from urllib.parse import urlsplit,parse_qs
import json
import fcntl
import os
import sqlite3
import subprocess
import sys
import threading
import uuid
import weakref
from .. import command_ids
from .documents import (DEFAULT_WORKSPACE_CONFIG,WORKFLOW_REPOSITORY_ROOT,load_workspace_config,read_yaml_document,save_yaml_document,parse_unique_json,calculate_content_hash,lock_workspace_state)
from .jobs import JOB_IDENTIFIER_PATTERN,create_writer_job,resolve_job_directory,update_job_status,read_process_identity
from .agent import apply_reviewed_proposal
from . import prepare
from workflow.common.model_prepare_process import inspect_detached_preparation
from workflow.common.gpu_job_queue import launch_gpu_process, cancel_gpu_generation
from workflow.common.generation_records import write_record_atomically, hold_history_observation_guard

WRITER_ROUTE_PREFIX='/writer-agent'
MAXIMUM_REQUEST_BYTES=32000
MAXIMUM_LOG_BYTES=48000
# 이전 GPU 큐에는 메모리 보호 오류를 구분하는 별도 코드가 없다.
MEMORY_GUARD_ERROR_PREFIXES = ('시스템 RAM 보호:', '시스템 RAM 감시 실패:')
ACTIVE_JOB_STAGES = {QUEUED_STAGE, INDEXING_STAGE, SEARCHING_STAGE, REASONING_STAGE, PREPARING_STAGE}
FINISHED_JOB_STAGES = (REVIEW_STAGE, COMPLETED_STAGE, APPLIED_STAGE, FAILED_STAGE, INTERRUPTED_STAGE)
RECORDED_JOB_STAGES = (*ACTIVE_JOB_STAGES, *FINISHED_JOB_STAGES)
FINISHED_QUEUE_STATES = (
    WORKER_COMPLETED_STATE, WORKER_FAILED_STATE, WORKER_CANCELLED_STATE, LEGACY_CANCELLED_STATUS,
)

WRITER_MATERIAL_LOCK_REGISTRY = weakref.WeakValueDictionary()
WRITER_MATERIAL_REGISTRY_GUARD = threading.Lock()
WRITER_MATERIAL_READ_CAPACITY = threading.BoundedSemaphore(2)

@contextmanager
def hold_writer_material_guard(current_material_path):
    current_material_key=str(Path(current_material_path).absolute())
    with WRITER_MATERIAL_REGISTRY_GUARD:
        current_material_lock=WRITER_MATERIAL_LOCK_REGISTRY.setdefault(current_material_key,threading.Lock())
    if not current_material_lock.acquire(blocking=False):
        raise ValueError('이 작가 자료의 조회가 이미 진행 중입니다.')
    current_capacity_acquired=WRITER_MATERIAL_READ_CAPACITY.acquire(blocking=False)
    if not current_capacity_acquired:
        current_material_lock.release()
        raise ValueError('동시 작가 자료 조회 한도에 도달했습니다. 잠시 후 다시 조회하세요.')
    try:
        yield
    finally:
        WRITER_MATERIAL_READ_CAPACITY.release()
        current_material_lock.release()

HERMES_DOCUMENT_COMMANDS = tuple(command_ids.DOCUMENT_ROUTES.values())
RELATION_LIST_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.RELATION_LIST_COMMAND]
RELATION_APPROVE_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.RELATION_APPROVE_COMMAND]
RELATION_REJECT_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.RELATION_REJECT_COMMAND]
RELATION_RETRY_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.RELATION_RETRY_COMMAND]
STORY_MEMBERSHIP_PROPOSAL_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.STORY_MEMBERSHIP_PROPOSAL_COMMAND]
STORY_BODY_PROPOSAL_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.STORY_BODY_PROPOSAL_COMMAND]
DESIGN_REFERENCES_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.DESIGN_REFERENCES_COMMAND]
STORY_SCENE_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.STORY_SCENE_COMMAND]
STORY_APPLY_ROUTE = command_ids.DOCUMENT_ROUTES[command_ids.STORY_APPLY_COMMAND]
RELATION_UPDATE_ROUTES = (RELATION_APPROVE_ROUTE, RELATION_REJECT_ROUTE, RELATION_RETRY_ROUTE)


class HermesDocumentManager:
    def __init__(self,current_config_path=DEFAULT_WORKSPACE_CONFIG):
        self.workspace_config_path=Path(current_config_path)
        self.request_lock_handle=threading.Lock()
        self.worker_process_handle=None
        self.worker_job_identifier=None
        self.worker_prepare_flag=False
        self.csrf_token_value=uuid.uuid4().hex

    def read_workspace_state(self):
        try:
            current_manifest_record=json.loads((prepare.RUNTIME_INSTALL_ROOT / prepare.PREPARED_MANIFEST_FILENAME).read_text())
            current_ready_flag = (
                prepare.matches_model_manifest(current_manifest_record)
                and prepare.RUNTIME_SERVER_PATH.is_file()
            )
        except (OSError, ValueError, AttributeError):
            current_ready_flag=False
        current_state_values={'configured':self.workspace_config_path.is_file(),'ready':current_ready_flag,'csrf_token':self.csrf_token_value,'config_path':str(self.workspace_config_path),'active_job':self.worker_job_identifier if self.worker_process_handle and self.worker_process_handle.poll() is None else None,'jobs':[]}
        if not current_state_values['configured']:return current_state_values
        current_config_values=load_workspace_config(self.workspace_config_path)
        current_index_path=Path(current_config_values['state_root'])/'rag.sqlite3'
        current_index_ready=False
        if current_index_path.is_file():
            try:
                from .index import INDEX_SCHEMA_VERSION
                with closing(sqlite3.connect(f'file:{current_index_path}?mode=ro', uri=True)) as current_index_connection:
                    current_index_ready=current_index_connection.execute("SELECT value FROM metadata WHERE key='version'").fetchone() == (INDEX_SCHEMA_VERSION,)
            except sqlite3.Error:
                pass
        current_state_values.update({DOCUMENT_ROOT_FIELD:current_config_values[DOCUMENT_ROOT_FIELD],'state_root':current_config_values['state_root'],'index_path':str(current_index_path),'trained':current_index_ready})
        for current_job_root in sorted((Path(current_config_values['state_root'])/'jobs').glob('*'),reverse=True):
            if len(current_state_values['jobs'])>=40 and current_state_values['active_job']:break
            if not current_job_root.is_dir() or current_job_root.is_symlink() or not (current_job_root/JOB_STATUS_FILENAME).is_file():continue
            current_status_values=read_yaml_document(current_job_root/JOB_STATUS_FILENAME)
            current_status_values=self.resolve_observed_status(current_status_values,current_job_root)
            if current_status_values['stage'] in ACTIVE_JOB_STAGES and not current_state_values['active_job']:
                current_state_values['active_job']=current_job_root.name
            if len(current_state_values['jobs'])<40:
                current_state_values['jobs'].append(current_status_values)
        return current_state_values

    def resolve_observed_status(self, current_status_values, current_job_root=None):
        """저장된 단계는 유지하고 큐와 실행 프로세스의 생존 여부를 조회 결과에만 반영한다."""
        stage = current_status_values['stage']
        if current_job_root is not None and (stage in ACTIVE_JOB_STAGES or stage == FAILED_STAGE):
            try:
                queue = json.loads((current_job_root / WORKER_STATUS_FILENAME).read_text())
                error = queue.get('error')
                queue_status = queue.get('status')
                if stage in ACTIVE_JOB_STAGES and queue_status in (WORKER_FAILED_STATE, WORKER_CANCELLED_STATE):
                    return {
                        **current_status_values,
                        'stage': FAILED_STAGE if queue_status == WORKER_FAILED_STATE else INTERRUPTED_STAGE,
                        'error': error or 'GPU 대기 작업이 중지되었습니다.',
                    }
                if stage == FAILED_STAGE:
                    if (
                        queue_status == WORKER_FAILED_STATE
                        and isinstance(error, str)
                        and error.startswith(MEMORY_GUARD_ERROR_PREFIXES)
                    ):
                        return {**current_status_values, 'error': error}
                    return current_status_values

                supervisor = json.loads((current_job_root / QUEUE_PROCESS_FILENAME).read_text())
                identity = read_process_identity(supervisor['pid'])
                if identity == supervisor['identity'] and identity is not None:
                    if stage == QUEUED_STAGE:
                        return {
                            **current_status_values,
                            'queue_position': queue.get('queue_position'),
                            'summary': queue.get('message', 'GPU 실행 대기'),
                        }
                    return current_status_values
            except (OSError, ValueError, TypeError, KeyError):
                # 큐 기록이 없거나 불완전해도 작업 프로세스가 살아 있을 수 있다.
                pass

        if stage not in ACTIVE_JOB_STAGES:
            return current_status_values
        if (
            current_status_values['id'] == self.worker_job_identifier
            and self.worker_process_handle
            and self.worker_process_handle.poll() is None
        ):
            return current_status_values
        pid = current_status_values.get('process_id')
        identity = current_status_values.get('process_identity')
        if type(pid) is int and identity and read_process_identity(pid) == identity:
            return current_status_values
        return {
            **current_status_values,
            'stage': INTERRUPTED_STAGE,
            'error': '실행 프로세스가 종료된 작업입니다. 로그를 확인하고 새 작업으로 실행하세요.',
        }

    def launch_writer_process(self,current_request_values,*,expected_workspace_fingerprint=None):
        current_config_values=load_workspace_config(self.workspace_config_path)
        with self.request_lock_handle, (Path(current_config_values['state_root'])/'submission.lock').open('a') as current_submission_lock:
            fcntl.flock(current_submission_lock,fcntl.LOCK_EX)
            if expected_workspace_fingerprint is not None:
                import re
                from workflow.domains.hermes_agent.gpu_handoff_writer import load_writer_workspace_for_binding
                from .jobs import validate_job_request
                validate_job_request(current_request_values)
                if not isinstance(expected_workspace_fingerprint,str) or not re.fullmatch(r'[a-f0-9]{64}',expected_workspace_fingerprint):
                    raise ValueError('작가 작업공간 확인값 오류')
                bound_config,bound_fingerprint=load_writer_workspace_for_binding(self.workspace_config_path)
                if bound_fingerprint!=expected_workspace_fingerprint or bound_config!=current_config_values:
                    raise ValueError('작가 작업공간이 변경됐습니다. 다시 검토하세요.')
            if self.read_workspace_state()['active_job']:raise ValueError('이미 작가 에이전트 작업이 실행 중이거나 대기 중입니다.')
            if expected_workspace_fingerprint is not None and load_writer_workspace_for_binding(self.workspace_config_path)[1]!=expected_workspace_fingerprint:
                raise ValueError('작가 작업공간이 변경됐습니다. 다시 검토하세요.')
            current_prepare_flag=current_request_values=={'mode':PREPARE_MODE,'prompt':''}
            current_prepare_root = WORKFLOW_REPOSITORY_ROOT/'.local/model-preparation/writer-agent'
            if inspect_detached_preparation(current_prepare_root) == MODEL_PREPARATION_RUNNING:
                raise ValueError('이미 작가 에이전트 모델 준비가 실행 중입니다.')
            if inspect_detached_preparation(WORKFLOW_REPOSITORY_ROOT/WRITER_PREPARATION_PATH) == MODEL_PREPARATION_RUNNING:
                raise ValueError('작가 AI 모델 다운로드가 실행 중입니다.')
            if not current_prepare_flag and not prepare.RUNTIME_PYTHON_PATH.is_file():raise ValueError('먼저 환경 준비를 실행하세요.')
            current_job_identifier=create_writer_job(current_config_values,{'mode':LEARN_MODE,'prompt':''} if current_prepare_flag else current_request_values)
            current_job_root=resolve_job_directory(current_config_values,current_job_identifier)
            if current_prepare_flag:
                save_yaml_document(current_job_root/'request.yaml',current_request_values)
                update_job_status(current_job_root,QUEUED_STAGE,mode=PREPARE_MODE)
                current_command_values=[sys.executable,'-m','generators.writer_agent.prepare','--run-dir',str(current_job_root)]
            try:
                if not current_prepare_flag:
                    config_path=self.workspace_config_path
                    if expected_workspace_fingerprint is not None:
                        config_path=current_job_root/'workspace-bound.yaml'
                        save_yaml_document(config_path,bound_config)
                    current_command_values=[str(prepare.RUNTIME_PYTHON_PATH),'-m','generators.writer_agent.jobs','--config',str(config_path),'--job-id',current_job_identifier]
                with (current_job_root/'worker.log').open('w') as current_worker_log:
                    self.worker_process_handle=launch_gpu_process(current_command_values,current_job_root,'writer-agent',cwd=WORKFLOW_REPOSITORY_ROOT,stdout=current_worker_log,stderr=subprocess.STDOUT,start_new_session=True)
                write_record_atomically(current_job_root/QUEUE_PROCESS_FILENAME,{'pid':self.worker_process_handle.pid,'identity':read_process_identity(self.worker_process_handle.pid)})
            except (OSError, ValueError) as current_launch_error:
                update_job_status(current_job_root,FAILED_STAGE,error=str(current_launch_error))
                raise
            self.worker_prepare_flag=current_prepare_flag
            self.worker_job_identifier=current_job_identifier
            current_worker_process=self.worker_process_handle
            def monitor_writer_process():
                current_exit_code=current_worker_process.wait()
                with self.request_lock_handle:
                    if not (current_job_root/JOB_STATUS_FILENAME).exists():return
                    current_stage_name=read_yaml_document(current_job_root/JOB_STATUS_FILENAME)['stage']
                    if current_stage_name in ACTIVE_JOB_STAGES:
                        try:current_queue_status=json.loads((current_job_root/WORKER_STATUS_FILENAME).read_text()).get('status')
                        except (OSError,ValueError,TypeError):current_queue_status=None
                        if current_queue_status==WORKER_CANCELLED_STATE:
                            update_job_status(current_job_root,INTERRUPTED_STAGE,summary='사용자가 중지를 요청했습니다.',error='작업이 중지되었습니다.')
                        else:
                            update_job_status(current_job_root,COMPLETED_STAGE if current_prepare_flag and current_exit_code==0 else FAILED_STAGE,summary='환경 준비 완료' if current_prepare_flag and current_exit_code==0 else '',error='' if current_exit_code==0 else f'실행 종료 코드 {current_exit_code}. 로그에서 원인을 확인하세요.')
            threading.Thread(target=monitor_writer_process,daemon=True).start()
            return {'id':current_job_identifier,'job_path':str(current_job_root)}

    def request_writer_cancellation(self,current_job_identifier):
        current_config_values=load_workspace_config(self.workspace_config_path)
        current_job_root=resolve_job_directory(current_config_values,current_job_identifier)
        with self.request_lock_handle:
            current_status_values=read_yaml_document(current_job_root/JOB_STATUS_FILENAME)
            if current_status_values.get('id')!=current_job_identifier or current_status_values.get('stage') not in ACTIVE_JOB_STAGES:
                raise ValueError('대기 또는 실행 중인 작가 작업만 중지할 수 있습니다.')
            try:
                current_supervisor_record=json.loads((current_job_root/QUEUE_PROCESS_FILENAME).read_text())
                current_supervisor_pid=current_supervisor_record['pid']
                current_supervisor_identity=current_supervisor_record['identity']
                if type(current_supervisor_pid) is not int or not isinstance(current_supervisor_identity,str) or read_process_identity(current_supervisor_pid)!=current_supervisor_identity:
                    raise ValueError('작가 작업 실행기를 확인할 수 없습니다. 상태를 다시 조회하세요.')
            except (OSError,KeyError,TypeError) as current_supervisor_error:
                raise ValueError('작가 작업 실행기를 확인할 수 없습니다. 상태를 다시 조회하세요.') from current_supervisor_error
            current_cancel_value=cancel_gpu_generation(current_job_root)
            return {'id':current_job_identifier,'status':current_cancel_value['status'],'cancel_requested':True}

    def close_writer_worker(self):
        """공용 대기열 작업은 게이트웨이 종료 후에도 계속 실행한다."""
        return

    def read_writer_detail(self,current_job_identifier,current_config_values=None):
        if current_config_values is None:current_config_values=load_workspace_config(self.workspace_config_path)
        current_job_root=resolve_job_directory(current_config_values,current_job_identifier)
        if not current_job_root.is_dir():raise ValueError('작업이 없습니다.')
        current_result_values={'id':current_job_identifier,'job_path':str(current_job_root),'status':self.resolve_observed_status(read_yaml_document(current_job_root/JOB_STATUS_FILENAME),current_job_root),'request':read_yaml_document(current_job_root/'request.yaml')}
        for current_record_name in ('proposal','result','search','application'):
            current_record_path=current_job_root/(current_record_name+'.yaml')
            if current_record_path.exists():
                current_record_values=read_yaml_document(current_record_path)
                if isinstance(current_record_values,dict):current_record_values.pop('snapshot_hashes',None)
                current_result_values[current_record_name]=current_record_values
        current_log_path=current_job_root/'execution.log'
        if current_log_path.exists():
            with current_log_path.open('rb') as current_log_stream:
                current_log_stream.seek(max(0,current_log_path.stat().st_size-MAXIMUM_LOG_BYTES))
                current_result_values['log']=current_log_stream.read().decode(errors='replace')
        else:current_result_values['log']=''
        return current_result_values

    def read_writer_material_page(self,current_request_record):
        """선택한 작업 자료 한 종류만 읽어 페이지를 만든다."""
        from .material_pages import validate_writer_material_request, build_writer_material_page
        current_job_identifier,current_section_name,_,_,_=validate_writer_material_request(current_request_record)
        current_config_values=load_workspace_config(self.workspace_config_path)
        current_job_root=resolve_job_directory(current_config_values,current_job_identifier)
        if not current_job_root.is_dir():raise ValueError('작업이 없습니다.')
        current_material_path=current_job_root/(current_section_name+'.yaml')
        with hold_writer_material_guard(current_material_path):
            current_status_value=self.resolve_observed_status(read_yaml_document(current_job_root/JOB_STATUS_FILENAME),current_job_root)
            if current_status_value.get('stage') not in FINISHED_JOB_STAGES:
                raise ValueError('작가 작업이 진행 중이거나 상태를 확인할 수 없습니다.')
            if not current_material_path.is_file() or current_material_path.is_symlink():raise ValueError('해당 작가 자료가 없습니다.')
            current_material_value=read_yaml_document(current_material_path)
            return build_writer_material_page(current_request_record,current_material_value)

    def read_writer_search_paths(self,current_job_identifier):
        """설정된 문서 루트 안의 검색 근거 경로만 반환한다."""
        from .documents import is_path_within, is_story_archive, resolve_workspace_read
        current_initial_config=load_workspace_config(self.workspace_config_path)
        current_detail_record=self.read_writer_detail(current_job_identifier,current_initial_config)
        if not isinstance(current_detail_record.get('status'),dict) or current_detail_record['status'].get('stage') not in FINISHED_JOB_STAGES:
            raise ValueError('종료되거나 검토 중인 작가 검색 기록만 조회할 수 있습니다.')
        current_search_record=current_detail_record.get('search')
        if not isinstance(current_search_record,dict) or not isinstance(current_search_record.get('results'),list):
            raise ValueError('작가 검색 결과를 확인할 수 없습니다.')
        current_workspace_config=load_workspace_config(self.workspace_config_path)
        if current_workspace_config!=current_initial_config:raise ValueError('조회 중 작가 작업 공간 설정이 변경되었습니다.')
        current_state_root=Path(current_workspace_config['state_root']).resolve()
        current_evidence_records=current_search_record['results']
        current_truncated_flag=len(current_evidence_records)>20
        current_path_values=[]
        for current_evidence_record in current_evidence_records[:20]:
            if not isinstance(current_evidence_record,dict):
                current_truncated_flag=True
                continue
            current_chunk_records=[current_evidence_record]
            for current_chunk_record in current_chunk_records:
                current_path_text=current_chunk_record.get('path') if isinstance(current_chunk_record,dict) else None
                if not isinstance(current_path_text,str) or not current_path_text or len(current_path_text)>512 or any(ord(current_character)<32 for current_character in current_path_text) or ':' in current_path_text or Path(current_path_text).as_posix()!=current_path_text:
                    current_truncated_flag=True
                    continue
                try:
                    if is_story_archive(current_path_text):
                        current_truncated_flag=True
                        continue
                    current_document_path=resolve_workspace_read(current_workspace_config,current_path_text)
                    if current_document_path.suffix not in ('.md','.yaml','.yml') or current_document_path.resolve().is_relative_to(current_state_root) or is_path_within(current_path_text,current_workspace_config['excluded_roots']) or not current_document_path.is_file():raise ValueError('검색 대상 문서가 아닙니다.')
                except (ValueError,OSError):
                    current_truncated_flag=True
                    continue
                if current_path_text not in current_path_values:current_path_values.append(current_path_text)
        if load_workspace_config(self.workspace_config_path)!=current_initial_config:raise ValueError('조회 중 작가 작업 공간 설정이 변경되었습니다.')
        return {'paths':current_path_values,'truncated':current_truncated_flag}

    def search_writer_history(self,current_query_text):
        if not isinstance(current_query_text,str) or len(current_query_text)>200:raise ValueError('검색어는 200자 이하의 문자열이어야 합니다.')
        current_config_values=load_workspace_config(self.workspace_config_path)
        current_query_terms=current_query_text.casefold().split()
        current_history_records=[]
        for current_job_root in sorted((Path(current_config_values['state_root'])/'jobs').glob('*'),reverse=True):
            if not JOB_IDENTIFIER_PATTERN.fullmatch(current_job_root.name) or current_job_root.is_symlink() or not current_job_root.is_dir() or not (current_job_root/JOB_STATUS_FILENAME).is_file():continue
            current_status_values=self.resolve_observed_status(read_yaml_document(current_job_root/JOB_STATUS_FILENAME),current_job_root)
            if current_status_values.get('id')!=current_job_root.name:raise ValueError('작업 이력의 ID가 경로와 일치하지 않습니다.')
            current_request_values=read_yaml_document(current_job_root/'request.yaml')
            current_mode_labels={LEARN_MODE:'문서 학습',WRITE_MODE:'작성 제안',EDIT_MODE:'지정 문서 수정',DEDUPLICATE_MODE:'중복 검토',PREPARE_MODE:'환경 준비'}
            current_stage_labels={QUEUED_STAGE:'대기',INDEXING_STAGE:'학습',SEARCHING_STAGE:'탐색',REASONING_STAGE:'작성 판단',REVIEW_STAGE:'변경 검토 대기',COMPLETED_STAGE:'완료',APPLIED_STAGE:'적용 완료',FAILED_STAGE:'실패',INTERRUPTED_STAGE:'중단',PREPARING_STAGE:'환경 준비'}
            current_search_text=' '.join(str(current_value) for current_value in (current_status_values.get('id',''),current_status_values.get('mode',''),current_mode_labels.get(current_status_values.get('mode'),''),current_status_values.get('stage',''),current_stage_labels.get(current_status_values.get('stage'),''),current_status_values.get('summary',''),current_status_values.get('error',''),current_request_values.get('prompt',''))).casefold()
            if all(current_term in current_search_text for current_term in current_query_terms):current_history_records.append(current_status_values)
        return {'jobs':current_history_records,'query':current_query_text,'count':len(current_history_records)}

    def observe_writer_history(self,current_page_request):
        """기존 작업 ID와 기록 단계만 읽는다. 문서·요청·복구 상태는 조회하지 않는다."""
        import hashlib
        import re
        import yaml
        if not isinstance(current_page_request,dict) or set(current_page_request)-{'offset','limit','snapshot','query'}:
            raise ValueError('작가 이력 관측 필드 오류')
        current_offset_value=current_page_request.get('offset',0)
        current_limit_value=current_page_request.get('limit',10)
        current_snapshot_value=current_page_request.get('snapshot')
        current_query_text=current_page_request.get('query','')
        if not isinstance(current_query_text,str) or len(current_query_text)>80 or (current_query_text and not re.fullmatch(r'[A-Za-z0-9_-]+',current_query_text)):
            raise ValueError('작가 이력 ID 검색 오류')
        current_query_text=current_query_text.casefold()
        if type(current_offset_value) is not int or current_offset_value<0 or type(current_limit_value) is not int or not 1<=current_limit_value<=30:
            raise ValueError('작가 이력 페이지 오류')
        if current_snapshot_value is not None and (not isinstance(current_snapshot_value,str) or not re.fullmatch(r'[a-f0-9]{64}',current_snapshot_value)):
            raise ValueError('작가 이력 스냅샷 오류')
        if current_offset_value and current_snapshot_value is None:
            raise ValueError('후속 페이지에는 스냅샷이 필요합니다.')
        current_config_values=load_workspace_config(self.workspace_config_path)
        current_job_root=Path(current_config_values['state_root'])/'jobs'
        with hold_history_observation_guard(current_job_root):
            current_job_paths=sorted((current_path_value for current_path_value in current_job_root.glob('*') if JOB_IDENTIFIER_PATTERN.fullmatch(current_path_value.name) and not current_path_value.is_symlink() and current_path_value.is_dir()),reverse=True)
            if current_query_text:current_job_paths=[current_path_value for current_path_value in current_job_paths if current_query_text in current_path_value.name.casefold()]
            current_job_identifiers=[current_path_value.name for current_path_value in current_job_paths]
            current_snapshot_payload={'ids':current_job_identifiers,'query':current_query_text} if current_query_text else current_job_identifiers
            current_snapshot_hash=hashlib.sha256(json.dumps(current_snapshot_payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            if current_snapshot_value is not None and current_snapshot_value!=current_snapshot_hash:
                raise ValueError('작가 이력이 변경되었습니다. 첫 페이지부터 다시 조회하세요.')
            current_output_records=[]
            for current_job_path in current_job_paths[current_offset_value:current_offset_value+current_limit_value]:
                current_stage_value=UNKNOWN_STAGE
                try:
                    current_status_path=current_job_path/JOB_STATUS_FILENAME
                    if current_status_path.is_symlink():raise ValueError('상태 경로 오류')
                    current_status_value=read_yaml_document(current_status_path)
                    if not isinstance(current_status_value,dict) or current_status_value.get('id')!=current_job_path.name:
                        raise ValueError('상태 ID 오류')
                    if current_status_value.get('stage') in RECORDED_JOB_STAGES:
                        current_stage_value=current_status_value['stage']
                except (OSError,ValueError,TypeError,KeyError,yaml.YAMLError):
                    pass
                current_output_records.append({'id':current_job_path.name,'recorded_status':current_stage_value,'status_source':'job' if current_stage_value!=UNKNOWN_STAGE else 'unavailable'})
            current_next_offset=current_offset_value+len(current_output_records)
            return {'records':current_output_records,'total':len(current_job_identifiers),'offset':current_offset_value,'next_offset':current_next_offset if current_next_offset<len(current_job_identifiers) else None,'snapshot':current_snapshot_hash,'unavailable_count':0,'note':'기록 단계이며 실제 작업 생존·원본 적용 여부는 별도 확인해야 합니다.'}

    def delete_writer_history(self,current_job_identifier):
        current_config_values=load_workspace_config(self.workspace_config_path)
        current_job_root=resolve_job_directory(current_config_values,current_job_identifier)
        with self.request_lock_handle, (Path(current_config_values['state_root'])/'submission.lock').open('a') as current_submission_lock, lock_workspace_state(current_config_values):
            fcntl.flock(current_submission_lock,fcntl.LOCK_EX)
            if not current_job_root.is_dir():raise ValueError('작업이 없습니다.')
            current_recorded_status=read_yaml_document(current_job_root/JOB_STATUS_FILENAME)
            if not isinstance(current_recorded_status,dict) or current_recorded_status.get('id')!=current_job_identifier or current_recorded_status.get('stage') not in RECORDED_JOB_STAGES:
                raise ValueError('작가 작업 상태를 확인할 수 없어 삭제할 수 없습니다.')
            current_status_values=self.resolve_observed_status(current_recorded_status,current_job_root)
            if current_status_values['stage'] in ACTIVE_JOB_STAGES:raise ValueError('대기 또는 실행 중인 작업은 삭제할 수 없습니다.')
            current_queue_path=current_job_root/WORKER_STATUS_FILENAME
            if current_queue_path.is_symlink():raise ValueError('작가 대기열 상태를 확인할 수 없어 삭제할 수 없습니다.')
            if current_queue_path.exists():
                try:
                    current_queue_record=json.loads(current_queue_path.read_text())
                    current_queue_status=current_queue_record['status']
                    if current_queue_status not in FINISHED_QUEUE_STATES:
                        raise ValueError('작가 대기열 작업 종료를 확인할 수 없어 삭제할 수 없습니다.')
                except (OSError,TypeError,KeyError,json.JSONDecodeError) as current_queue_error:
                    raise ValueError('작가 대기열 상태를 확인할 수 없어 삭제할 수 없습니다.') from current_queue_error
            current_application_path=current_job_root/APPLICATION_FILENAME
            if current_application_path.exists() and read_yaml_document(current_application_path).get('status') in (APPLICATION_APPLYING_STATUS,APPLICATION_ROLLBACK_CONFLICT_STATUS):
                raise ValueError('원본 적용 복구가 필요한 기록은 삭제할 수 없습니다.')
            current_execution_path=current_job_root/'execution.lock'
            if current_execution_path.is_symlink():raise ValueError('작업 실행 잠금이 올바르지 않습니다.')
            with current_execution_path.open('a') as current_execution_lock:
                try:fcntl.flock(current_execution_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError as current_lock_error:raise ValueError('작업 종료 기록 저장 중입니다. 잠시 후 다시 시도하세요.') from current_lock_error
                current_trash_root=Path(current_config_values['state_root'])/'.history-trash'
                current_trash_root.mkdir(mode=0o700,exist_ok=True)
                if current_trash_root.is_symlink():raise ValueError('휴지통 경로가 올바르지 않습니다.')
                current_destination_path=current_trash_root/current_job_identifier
                if current_destination_path.exists():raise ValueError('동일한 휴지통 기록이 있습니다.')
                current_job_root.rename(current_destination_path)
        return {'id':current_job_identifier,'status':'deleted','recoverable':True}

    def execute_document_command(self, document_command_name, document_request_values):
        from .design_references import read_design_references
        from .story_edit import propose_story_body_edit, propose_story_membership_edit
        from .story_ontology import read_story_scene_evidence
        if document_command_name == STORY_APPLY_ROUTE:
            return self.apply_document_proposal(document_request_values, True)
        workspace_config_values = load_workspace_config(self.workspace_config_path)
        if document_command_name == STORY_BODY_PROPOSAL_ROUTE:
            return propose_story_body_edit(workspace_config_values, document_request_values)
        if document_command_name == STORY_MEMBERSHIP_PROPOSAL_ROUTE:
            return propose_story_membership_edit(workspace_config_values, document_request_values)
        with lock_workspace_state(workspace_config_values):
            from .relation_review import (
                RELATION_APPROVED_STATUS, RELATION_REJECTED_STATUS,
                list_reviews, decide_relation, retry_relation,
            )
            if document_command_name == RELATION_LIST_ROUTE and not (set(document_request_values) - {'offset'}):
                return list_reviews(workspace_config_values, document_request_values.get('offset', 0))
            if document_command_name in RELATION_UPDATE_ROUTES and set(document_request_values) == {'id'}:
                identifier = document_request_values['id']
                if document_command_name == RELATION_RETRY_ROUTE:
                    return retry_relation(workspace_config_values, identifier)
                decision = (
                    RELATION_APPROVED_STATUS if document_command_name == RELATION_APPROVE_ROUTE
                    else RELATION_REJECTED_STATUS
                )
                return decide_relation(workspace_config_values, identifier, decision)
            if document_command_name == DESIGN_REFERENCES_ROUTE:
                return read_design_references(workspace_config_values, document_request_values)
            if document_command_name == STORY_SCENE_ROUTE:
                return read_story_scene_evidence(workspace_config_values, document_request_values)
        raise ValueError('지원하지 않는 헤르메스 문서 명령')

    def apply_document_proposal(self, current_request_values, scene_proposal_only):
        if not isinstance(current_request_values,dict) or set(current_request_values)!={'id','proposal_hash'}:raise ValueError('변경 적용 요청 필드 오류')
        current_config_values=load_workspace_config(self.workspace_config_path)
        current_job_root=resolve_job_directory(current_config_values,current_request_values['id'])
        with self.request_lock_handle,lock_workspace_state(current_config_values):
            current_status_values=read_yaml_document(current_job_root/JOB_STATUS_FILENAME)
            current_proposal_hash=calculate_content_hash((current_job_root/PROPOSAL_FILENAME).read_bytes())
            if current_request_values['proposal_hash'] != current_proposal_hash or current_status_values.get('proposal_hash') != current_proposal_hash:
                raise ValueError('조회한 제안과 현재 제안이 다릅니다.')
            current_proposal_values = read_yaml_document(current_job_root/PROPOSAL_FILENAME)
            if scene_proposal_only:
                if current_proposal_values.get('operation') not in (STORY_BODY_OPERATION, STORY_MEMBERSHIP_OPERATION):
                    raise ValueError('장면 편집 제안만 적용할 수 있습니다.')
            current_receipt_path = current_job_root/APPLICATION_FILENAME
            receipt = read_yaml_document(current_receipt_path) if current_receipt_path.is_file() else {}
            if current_status_values['stage'] == APPLIED_STAGE and receipt.get('status') == APPLICATION_APPLIED_STATUS:
                return receipt
            if current_status_values['stage'] != REVIEW_STAGE:
                raise ValueError('적용할 수 없는 상태입니다.')
            current_application_values = (receipt if receipt.get('status') == APPLICATION_APPLIED_STATUS else
                                          apply_reviewed_proposal(current_config_values,current_job_root,current_proposal_values))
            from .relation_review import register_revision, schedule_relations
            passages = current_application_values.get('relation_passages', [])
            identifiers = register_revision(current_config_values, current_proposal_values['changes'], passages)
            schedule_relations(current_config_values, identifiers)
            update_job_status(current_job_root,APPLIED_STAGE,summary='변경 적용 완료 · 다음 작업 전 학습 갱신 필요')
            return current_application_values

    def handle_writer_request(self,current_http_handler):
        current_url_parts=urlsplit(current_http_handler.path)
        if current_url_parts.path!=WRITER_ROUTE_PREFIX and not current_url_parts.path.startswith(WRITER_ROUTE_PREFIX+'/'):return False
        def send_writer_response(current_status_code,current_response_values,current_content_type='application/json; charset=utf-8'):
            current_response_bytes=current_response_values if isinstance(current_response_values,bytes) else json.dumps(current_response_values,ensure_ascii=False).encode()
            current_http_handler.send_response(current_status_code)
            current_http_handler.send_header('Content-Type',current_content_type)
            current_http_handler.send_header('Content-Length',str(len(current_response_bytes)))
            current_http_handler.send_header('Cache-Control','no-store')
            current_http_handler.send_header('X-Content-Type-Options','nosniff')
            current_http_handler.end_headers()
            current_http_handler.wfile.write(current_response_bytes)
        try:
            current_origin_text=f'http://127.0.0.1:{current_http_handler.server.server_port}'
            if current_http_handler.headers.get('Host')!=current_origin_text.removeprefix('http://'):raise ValueError('허용하지 않는 Host')
            current_route_path=current_url_parts.path
            if current_http_handler.command=='GET':
                if current_route_path in {WRITER_ROUTE_PREFIX,WRITER_ROUTE_PREFIX+'/',WRITER_ROUTE_PREFIX+'/embedded/'}:send_writer_response(200,Path(__file__).with_name('manager.html').read_bytes(),'text/html; charset=utf-8')
                elif current_route_path==WRITER_ROUTE_PREFIX+'/manager.js':send_writer_response(200,Path(__file__).with_name('manager.js').read_bytes(),'text/javascript; charset=utf-8')
                elif current_route_path==WRITER_ROUTE_PREFIX+'/api/state':send_writer_response(200,self.read_workspace_state())
                elif current_route_path==WRITER_ROUTE_PREFIX+'/api/token':send_writer_response(200,{'csrf_token':self.csrf_token_value})
                elif current_route_path==WRITER_ROUTE_PREFIX+'/api/job':
                    current_query_values=parse_qs(current_url_parts.query,strict_parsing=True)
                    if set(current_query_values)!={'id'} or len(current_query_values['id'])!=1:raise ValueError('작업 조회 인자 오류')
                    send_writer_response(200,self.read_writer_detail(current_query_values['id'][0]))
                else:send_writer_response(404,{'error':'지원하지 않는 경로'})
                return True
            if current_http_handler.command!='POST' or current_http_handler.headers.get('Origin')!=current_origin_text or current_http_handler.headers.get('X-Writer-Token')!=self.csrf_token_value:raise ValueError('동일 출처·작가 세션 확인 실패')
            if current_http_handler.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('JSON 요청이 필요합니다.')
            current_body_length=int(current_http_handler.headers.get('Content-Length','0'))
            if not 1<=current_body_length<=MAXIMUM_REQUEST_BYTES:raise ValueError('요청 크기 오류')
            current_request_values=parse_unique_json(current_http_handler.rfile.read(current_body_length).decode())
            if current_route_path==WRITER_ROUTE_PREFIX+'/api/index-status':
                if current_request_values!={}:raise ValueError('색인 상태 조회에는 입력을 전달할 수 없습니다.')
                from .index import load_current_index
                try:
                    load_current_index(load_workspace_config(self.workspace_config_path))
                    current_index_status='fresh'
                except ValueError as current_index_error:
                    current_index_status='stale' if '색인이 오래되었습니다' in str(current_index_error) else 'unavailable'
                except (OSError,sqlite3.Error,TypeError,KeyError):
                    current_index_status='unavailable'
                send_writer_response(200,{'status':current_index_status})
            elif current_route_path.removeprefix(WRITER_ROUTE_PREFIX+'/api/') in HERMES_DOCUMENT_COMMANDS:
                send_writer_response(200,self.execute_document_command(current_route_path.split('/')[-1],current_request_values))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/material-page':
                send_writer_response(200,self.read_writer_material_page(current_request_values))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/search-paths':
                if not isinstance(current_request_values,dict) or set(current_request_values)!={'id'}:raise ValueError('작업 조회 필드 오류')
                send_writer_response(200,self.read_writer_search_paths(current_request_values['id']))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/detail':
                if not isinstance(current_request_values,dict) or set(current_request_values)!={'id'}:raise ValueError('작업 조회 필드 오류')
                send_writer_response(200,self.read_writer_detail(current_request_values['id']))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/cancel':
                if not isinstance(current_request_values,dict) or set(current_request_values)!={'id'}:raise ValueError('작업 중지 필드 오류')
                send_writer_response(200,self.request_writer_cancellation(current_request_values['id']))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/history/observe':
                send_writer_response(200,self.observe_writer_history(current_request_values))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/history':
                if not isinstance(current_request_values,dict) or set(current_request_values)!={'query'}:raise ValueError('이력 검색 필드 오류')
                send_writer_response(200,self.search_writer_history(current_request_values['query']))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/history/delete':
                if not isinstance(current_request_values,dict) or set(current_request_values)!={'id'}:raise ValueError('이력 삭제 필드 오류')
                send_writer_response(200,self.delete_writer_history(current_request_values['id']))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/jobs':send_writer_response(202,self.launch_writer_process(current_request_values))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/jobs-bound':
                if not isinstance(current_request_values,dict) or set(current_request_values)!={'request','workspace_fingerprint'}:raise ValueError('작업공간 확인 접수 필드 오류')
                send_writer_response(202,self.launch_writer_process(current_request_values['request'],expected_workspace_fingerprint=current_request_values['workspace_fingerprint']))
            elif current_route_path==WRITER_ROUTE_PREFIX+'/api/apply':
                send_writer_response(200,self.apply_document_proposal(current_request_values, False))
            else:send_writer_response(404,{'error':'지원하지 않는 작업 경로'})
        except (ValueError,KeyError,TypeError,OSError,RuntimeError) as current_request_error:
            send_writer_response(400,{'error':str(current_request_error)})
        return True


WriterAgentManager = HermesDocumentManager  # 기존 import 호환
