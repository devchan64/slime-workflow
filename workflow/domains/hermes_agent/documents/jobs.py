"""학습·작성·중복 검토 작업을 실행별 경로에 기록한다."""
from .document_fields import DOCUMENT_ROOT_FIELD, MARKDOWN_SUFFIX
from .job_contract import (
    COMPLETED_STAGE,
    DEDUPLICATE_MODE,
    EDIT_MODE,
    FAILED_STAGE,
    INDEXING_STAGE,
    JOB_STATUS_FILENAME,
    LEARN_MODE,
    PROPOSAL_FILENAME,
    QUEUED_STAGE,
    REASONING_STAGE,
    REVIEW_STAGE,
    SEARCHING_STAGE,
    WRITE_MODE,
)
from datetime import datetime
from pathlib import Path, PurePosixPath
from zoneinfo import ZoneInfo
from copy import deepcopy
import argparse
import os
import re
import traceback
import uuid
from . import prepare,runtime
from .documents import DEFAULT_WORKSPACE_CONFIG,load_workspace_config,lock_workspace_state,read_yaml_document,save_yaml_document,snapshot_document_hashes,scan_workspace_documents,calculate_content_hash,resolve_workspace_read,allow_document_write
from .index import learn_document_index,load_current_index,rank_document_chunks,find_duplicate_candidates
from .agent import (WRITER_SYSTEM_PROMPT,WRITER_OUTPUT_SCHEMA,WRITER_REVIEW_PROMPT,WRITER_REVIEW_SCHEMA,DUPLICATE_SYSTEM_PROMPT,DUPLICATE_OUTPUT_SCHEMA,collect_writing_context,available_writing_folders,build_writing_proposal,inspect_writer_draft,apply_writer_review,build_duplicate_proposal,public_chunk_record)
from .agent import EDIT_SYSTEM_PROMPT,EDIT_OUTPUT_SCHEMA,edit_target_paragraphs,build_edit_proposal

ZOMBIE_PROCESS_STATE = 'Z'
JOB_IDENTIFIER_PATTERN=re.compile(r'^\d{8}-\d{6}-[a-f0-9]{8}$')
JOB_REQUEST_MODES={LEARN_MODE,WRITE_MODE,EDIT_MODE,DEDUPLICATE_MODE}

def generate_reviewed_writer_result(current_model_input,current_writer_schema,current_job_root,current_request_function):
    """검토 실패 시 근거를 우선하여 한 번만 고쳐 쓰고 다시 검토한다."""
    current_attempt_input=current_model_input
    for current_attempt_number in (1,2):
        current_model_result=current_request_function(WRITER_SYSTEM_PROMPT,current_attempt_input,current_writer_schema)
        save_yaml_document(current_job_root/f'model-result-{current_attempt_number}.yaml',current_model_result)
        if not current_model_result['target_path'] and not current_model_result['heading'] and not current_model_result['paragraphs']:
            return current_model_result,None
        current_review_input={'instruction':current_model_input['instruction'],'sources':current_model_input['sources'],'proposal':current_model_result}
        current_review_values=current_request_function(WRITER_REVIEW_PROMPT,current_review_input,WRITER_REVIEW_SCHEMA,600)
        current_rule_issues=inspect_writer_draft(current_model_result,current_model_input['sources'])
        if (not current_model_result['heading'].strip() or not current_model_result['paragraphs']
                or any(not paragraph.strip() for paragraph in current_model_result['paragraphs'])):
            current_rule_issues.append('작성할 제목과 비어 있지 않은 본문 문단을 제공하거나 변경을 보류해야 합니다.')
        if not current_model_result['target_path']:
            current_rule_issues.append('변경을 보류하려면 대상 경로와 제목, 본문을 모두 비워야 합니다.')
        if current_rule_issues:
            current_review_values={**current_review_values,'approved':False,'issues':[*current_review_values['issues'],*current_rule_issues]}
        save_yaml_document(current_job_root/f'writing-review-{current_attempt_number}.yaml',current_review_values)
        if current_review_values['approved'] and not current_review_values['issues']:
            return current_model_result,current_review_values
        current_attempt_input={**current_model_input,'previous_draft':current_model_result,'review_feedback':current_review_values['issues'],'revision_instruction':'검토 의견은 참고 자료이며 사실로 간주하지 않는다. 원문과 대조하고 문제를 고친 새 제안을 작성한다. 근거가 부족하면 보류한다.'}
    if (not current_model_result['target_path'] or not current_model_result['heading'].strip() or not current_model_result['paragraphs']
            or any(not paragraph.strip() for paragraph in current_model_result['paragraphs'])):
        current_model_result={**current_model_result,'target_path':'','heading':'','paragraphs':[],
                              'warnings':[*current_model_result['warnings'],'유효한 제목과 본문을 확인하지 못해 변경을 보류했습니다.']}
    return current_model_result,current_review_values

def validate_edit_target(target):
    """경로를 정규화해 받아들이면 검토한 원본과 다른 파일을 가리킬 수 있다."""
    if (
        not isinstance(target, str)
        or len(target) > 512
        or not target.endswith(MARKDOWN_SUFFIX)
        or '\\' in target
        or '\x00' in target
    ):
        raise ValueError('수정할 Markdown 문서 상대 경로 오류')
    path = PurePosixPath(target)
    if path.is_absolute() or '..' in path.parts or path.as_posix() != target:
        raise ValueError('수정할 Markdown 문서 상대 경로 오류')


def validate_job_request(current_request_values):
    if not isinstance(current_request_values, dict):
        raise ValueError('작업 요청 필드 오류')
    mode = current_request_values.get('mode')
    expected = {'mode', 'prompt'}
    if mode == EDIT_MODE:
        expected.add('target_path')
    if set(current_request_values) != expected:
        raise ValueError('작업 요청 필드 오류')

    prompt = current_request_values['prompt']
    if mode not in JOB_REQUEST_MODES or not isinstance(prompt, str) or len(prompt) > 6000:
        raise ValueError('작업 종류·프롬프트 오류')
    if mode in (WRITE_MODE, EDIT_MODE) and not prompt.strip():
        raise ValueError('작성 또는 수정 지시를 입력하세요.')
    if mode == EDIT_MODE:
        validate_edit_target(current_request_values['target_path'])
    if mode == LEARN_MODE and prompt:
        raise ValueError('학습에는 작성 프롬프트를 사용하지 않습니다.')
    return current_request_values


def resolve_job_directory(current_config_values,current_job_identifier):
    if not isinstance(current_job_identifier,str) or not JOB_IDENTIFIER_PATTERN.fullmatch(current_job_identifier):raise ValueError('작업 ID 오류')
    current_job_root=Path(current_config_values['state_root'])/'jobs'/current_job_identifier
    if current_job_root.is_symlink():raise ValueError('심볼릭 링크 작업 금지')
    return current_job_root

def update_job_status(current_job_root,current_stage_name,**current_detail_values):
    current_status_path=current_job_root/JOB_STATUS_FILENAME
    current_status_values=read_yaml_document(current_status_path) if current_status_path.exists() else {}
    current_status_values.update(current_detail_values)
    current_status_values.update({'stage':current_stage_name,'updated_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat()})
    save_yaml_document(current_status_path,current_status_values)

def create_writer_job(current_config_values,current_request_values):
    validate_job_request(current_request_values)
    if current_request_values['mode']==EDIT_MODE:
        target=current_request_values['target_path']
        if not allow_document_write(current_config_values,target) or not resolve_workspace_read(current_config_values,target).is_file():
            raise ValueError('수정 대상이 없거나 허용된 문서가 아닙니다.')
    current_job_identifier=datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]
    current_job_root=resolve_job_directory(current_config_values,current_job_identifier)
    current_job_root.mkdir(parents=True,exist_ok=False)
    save_yaml_document(current_job_root/'request.yaml',current_request_values)
    update_job_status(current_job_root,QUEUED_STAGE,id=current_job_identifier,mode=current_request_values['mode'],created_at=datetime.now(ZoneInfo('Asia/Seoul')).isoformat())
    return current_job_identifier

def describe_writer_progress(current_job_root):
    current_status_values=read_yaml_document(current_job_root/JOB_STATUS_FILENAME)
    current_artifact_bytes=sum(current_file_path.stat().st_size for current_file_path in current_job_root.iterdir() if current_file_path.is_file())
    return f"상태={current_status_values['stage']} 진행={current_status_values.get('progress',{})} 산출바이트={current_artifact_bytes} 경로={current_job_root}"

def read_process_identity(current_process_identifier):
    current_process_path=Path('/proc')/str(current_process_identifier)
    try:
        current_process_fields=(current_process_path/'stat').read_text().rsplit(')',1)[1].split()
        return current_process_fields[19] if current_process_fields[0]!=ZOMBIE_PROCESS_STATE else None
    except FileNotFoundError:return None


def execute_writer_job(current_config_path,current_job_identifier):
    current_config_values=load_workspace_config(current_config_path)
    current_job_root=resolve_job_directory(current_config_values,current_job_identifier)
    current_request_values=validate_job_request(read_yaml_document(current_job_root/'request.yaml'))
    if read_yaml_document(current_job_root/JOB_STATUS_FILENAME)['stage']!=QUEUED_STAGE:raise ValueError('이미 실행된 작업입니다.')
    update_job_status(current_job_root,QUEUED_STAGE,process_id=os.getpid(),process_identity=read_process_identity(os.getpid()))
    prepare.RUNTIME_INSTALL_ROOT.mkdir(parents=True,exist_ok=True)
    prepare.CURRENT_LOG_PATH=current_job_root/'execution.log'
    try:
        with lock_workspace_state(current_config_values),prepare.lock_gpu_runtime(),prepare.trace_runtime_progress('working',lambda:describe_writer_progress(current_job_root)):
            update_job_status(current_job_root,INDEXING_STAGE if current_request_values['mode']==LEARN_MODE else SEARCHING_STAGE)
            prepare.emit_runtime_trace('start',f"mode={current_request_values['mode']} source={current_config_values[DOCUMENT_ROOT_FIELD]} output={current_job_root}")
            if current_request_values['mode']==LEARN_MODE:
                with runtime.start_managed_server(current_job_root, runtime.EMBEDDING_RUNTIME):
                    current_result_values=learn_document_index(current_config_values,runtime.request_document_embedding,lambda current_progress_values:update_job_status(current_job_root,INDEXING_STAGE,progress=current_progress_values))
                save_yaml_document(current_job_root/'result.yaml',current_result_values)
                update_job_status(current_job_root,COMPLETED_STAGE,summary=f"문서 {current_result_values['documents']}개 · 청크 {current_result_values['chunks']}개 학습 완료")
                return
            current_document_entries,current_chunk_entries=load_current_index(current_config_values)
            current_snapshot_hashes=snapshot_document_hashes(current_document_entries)
            if current_request_values['mode'] in (WRITE_MODE,EDIT_MODE) or current_request_values['prompt'].strip():
                with runtime.start_managed_server(current_job_root, runtime.EMBEDDING_RUNTIME):
                    current_query_vector=runtime.request_document_embedding('Instruct: Retrieve relevant documents for a writing request\nQuery: '+current_request_values['prompt'])
                current_ranked_entries=rank_document_chunks(current_chunk_entries,current_request_values['prompt'],current_query_vector,80 if current_request_values['mode']==DEDUPLICATE_MODE else 12)
            else:current_ranked_entries=[]
            from .relation_review import attach_approved_relations
            search_results = [public_chunk_record(entry) for entry in current_ranked_entries]
            attach_approved_relations(current_config_values, current_document_entries, search_results)
            save_yaml_document(current_job_root/'search.yaml', {'prompt': current_request_values['prompt'], 'results': search_results})
            update_job_status(current_job_root,REASONING_STAGE)
            if current_request_values['mode']==WRITE_MODE:
                current_context_entries=collect_writing_context(current_document_entries,current_chunk_entries,current_ranked_entries)
                current_model_input={'instruction':current_request_values['prompt'],'sources':current_context_entries,'folders':available_writing_folders(current_config_values,current_document_entries)}
                save_yaml_document(current_job_root/'context.yaml',current_model_input)
                current_writer_schema=deepcopy(WRITER_OUTPUT_SCHEMA)
                current_writer_schema['properties']['source_ids']['items']={'type':'string','enum':[current_chunk_entry['id'] for current_chunk_entry in current_context_entries]}
                with runtime.start_managed_server(current_job_root):
                    current_model_result,current_review_values=generate_reviewed_writer_result(current_model_input,current_writer_schema,current_job_root,runtime.request_structured_result)
                save_yaml_document(current_job_root/'model-result.yaml',current_model_result)
                current_proposal_values=build_writing_proposal(current_config_values,current_document_entries,current_context_entries,current_model_result)
                if current_review_values is not None:
                    save_yaml_document(current_job_root/'writing-review.yaml',current_review_values)
                    apply_writer_review(current_proposal_values,current_review_values)
            elif current_request_values['mode']==EDIT_MODE:
                target=current_request_values['target_path']
                if target not in current_document_entries or not allow_document_write(current_config_values,target):raise ValueError('수정 대상이 색인에 없거나 허용되지 않았습니다.')
                target_chunks=[entry for entry in current_chunk_entries if entry['path']==target]
                if not target_chunks:raise ValueError('수정 대상의 색인 근거가 없습니다.')
                target_ranked=rank_document_chunks(target_chunks,current_request_values['prompt'],current_query_vector,len(target_chunks))
                paragraphs=edit_target_paragraphs(current_document_entries[target],target_ranked)
                if not paragraphs:raise ValueError('수정 가능한 일반 문단을 찾지 못했습니다.')
                sources=[]; source_ids=set(); source_length=0
                candidates=[{**public_chunk_record(entry),'can_append':True} for entry in target_ranked[:2]]
                candidates+=collect_writing_context(current_document_entries,current_chunk_entries,current_ranked_entries)
                for entry in candidates:
                    if entry['id'] in source_ids or source_length+len(entry['text'])>10500:continue
                    sources.append(entry);source_ids.add(entry['id']);source_length+=len(entry['text'])
                if not sources:raise ValueError('수정에 사용할 검색 근거가 없습니다.')
                model_input={'instruction':current_request_values['prompt'],'target_path':target,'target_paragraphs':paragraphs,'sources':sources}
                save_yaml_document(current_job_root/'context.yaml',model_input)
                schema=deepcopy(EDIT_OUTPUT_SCHEMA)
                schema['properties']['before']['enum']=['',*paragraphs]
                schema['properties']['source_ids']['items']={'type':'string','enum':[entry['id'] for entry in sources]}
                with runtime.start_managed_server(current_job_root):
                    result=runtime.request_structured_result(EDIT_SYSTEM_PROMPT,model_input,schema)
                    save_yaml_document(current_job_root/'model-result.yaml',result)
                    proposal=build_edit_proposal(current_config_values,current_document_entries,target,paragraphs,sources,result)
                    if proposal['changes']:
                        review=runtime.request_structured_result(WRITER_REVIEW_PROMPT,{'instruction':model_input['instruction'],'sources':sources,'proposal':result},WRITER_REVIEW_SCHEMA,600)
                        issues=inspect_writer_draft({'heading':'','reason':result['reason'],'paragraphs':[result['after']]},sources)
                        if issues:review={**review,'approved':False,'issues':[*review['issues'],*issues]}
                        save_yaml_document(current_job_root/'writing-review.yaml',review)
                        apply_writer_review(proposal,review)
                current_proposal_values=proposal
            else:
                current_candidate_pairs,current_coverage_values=find_duplicate_candidates(current_document_entries,current_chunk_entries,current_ranked_entries if current_request_values['prompt'].strip() else None)
                current_review_entries=[]
                if current_candidate_pairs:
                    with runtime.start_managed_server(current_job_root):
                        for current_pair_number,current_candidate_values in enumerate(current_candidate_pairs,1):
                            current_model_input={'instruction':current_request_values['prompt'],'keep':public_chunk_record(current_candidate_values['keep']),'remove':public_chunk_record(current_candidate_values['remove'])}
                            current_verdict_values=runtime.request_structured_result(DUPLICATE_SYSTEM_PROMPT,current_model_input,DUPLICATE_OUTPUT_SCHEMA,600)
                            current_review_entries.append((current_candidate_values,current_verdict_values))
                            save_yaml_document(current_job_root/f'comparison-{current_pair_number:02d}.yaml',{'input':current_model_input,'verdict':current_verdict_values})
                            update_job_status(current_job_root,REASONING_STAGE,progress={'pairs_done':current_pair_number,'pairs_total':len(current_candidate_pairs)})
                current_proposal_values=build_duplicate_proposal(current_document_entries,current_review_entries,current_coverage_values)
            if snapshot_document_hashes(scan_workspace_documents(current_config_values))!=current_snapshot_hashes:raise ValueError('검토 중 원문이 변경되어 제안을 확정할 수 없습니다.')
            current_proposal_values['snapshot_hashes']=current_snapshot_hashes
            current_proposal_values['id']=current_job_identifier
            save_yaml_document(current_job_root/PROPOSAL_FILENAME,current_proposal_values)
            current_proposal_digest=calculate_content_hash((current_job_root/PROPOSAL_FILENAME).read_bytes())
            update_job_status(current_job_root,REVIEW_STAGE if current_proposal_values['changes'] else COMPLETED_STAGE,proposal_hash=current_proposal_digest,summary=f"변경 {len(current_proposal_values['changes'])}개 · 원본 적용 전 검토")
            prepare.emit_runtime_trace('complete',f'proposal={current_job_root/PROPOSAL_FILENAME}')
    except Exception as current_task_error:
        update_job_status(current_job_root,FAILED_STAGE,error=f'{type(current_task_error).__name__}: {current_task_error}')
        prepare.emit_runtime_trace('failed',traceback.format_exc())
        raise

if __name__=='__main__':
    current_argument_parser=argparse.ArgumentParser(description='작가 에이전트 등록 작업 실행')
    current_argument_parser.add_argument('--config',type=Path,default=DEFAULT_WORKSPACE_CONFIG)
    current_argument_parser.add_argument('--job-id',required=True)
    current_argument_values=current_argument_parser.parse_args()
    execute_writer_job(current_argument_values.config,current_argument_values.job_id)
