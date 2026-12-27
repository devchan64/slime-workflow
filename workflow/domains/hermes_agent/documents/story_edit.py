"""장면 본문에 한정한 치환을 기존 작가 검토 작업으로 저장한다."""

from .job_contract import (
    EDIT_MODE,
    FAILED_STAGE,
    PROPOSAL_FILENAME,
    REVIEW_STAGE,
    STORY_BODY_OPERATION,
    STORY_MEMBERSHIP_OPERATION,
)
from .agent import build_document_change
from .documents import (calculate_content_hash, lock_workspace_state, save_yaml_document,
                        scan_workspace_documents, snapshot_document_hashes)
from .story_consistency import validate_story_document_change
from .jobs import create_writer_job, resolve_job_directory, update_job_status
from .story_ontology import read_story_scene_evidence, STORY_HEADING_PATTERN


def propose_story_body_edit(workspace_config_values, scene_edit_request):
    required_edit_fields = {'scene_id', 'revision', 'source_hash', 'before', 'after'}
    if not isinstance(scene_edit_request, dict) or set(scene_edit_request) != required_edit_fields:
        raise ValueError('장면 본문 수정 요청 필드 오류')
    previous_body_fragment = scene_edit_request['before']
    revised_body_fragment = scene_edit_request['after']
    if (not isinstance(previous_body_fragment, str) or not previous_body_fragment.strip()
            or not isinstance(revised_body_fragment, str) or previous_body_fragment == revised_body_fragment):
        raise ValueError('수정 전후 본문 구절을 확인하세요.')
    with lock_workspace_state(workspace_config_values):
        scene_lookup_result = read_story_scene_evidence(
            workspace_config_values, {'scene_id': scene_edit_request['scene_id']})
        if any(scene_edit_request[key] != scene_lookup_result[key] for key in ('revision', 'source_hash')):
            raise ValueError('장면을 조회한 뒤 등록부 또는 원고가 변경되었습니다.')
        current_document_entries = scan_workspace_documents(workspace_config_values)
        manuscript_relative_path = scene_lookup_result['source']
        manuscript_document_entry = current_document_entries[manuscript_relative_path]
        if (manuscript_document_entry['hash'] != scene_lookup_result['source_hash']
                or current_document_entries[scene_lookup_result['register']]['hash'] != scene_lookup_result['revision']):
            raise ValueError('제안 생성 중 원문 변경')
        manuscript_original_text = manuscript_document_entry['text']
        original_scene_heading, heading_line_separator, original_scene_body = scene_lookup_result['text'].partition('\n')
        if original_scene_body.count(previous_body_fragment) != 1:
            raise ValueError('수정 구절은 지정한 장면 본문에 정확히 한 번 있어야 합니다.')
        revised_scene_body = original_scene_body.replace(previous_body_fragment, revised_body_fragment, 1)
        if STORY_HEADING_PATTERN.findall(original_scene_body) != STORY_HEADING_PATTERN.findall(revised_scene_body):
            raise ValueError('본문 수정으로 장면 구조를 변경할 수 없습니다.')
        next_section_start = scene_lookup_result['end']
        if next_section_start < len(manuscript_original_text) and not revised_scene_body.endswith('\n'):
            raise ValueError('다음 절의 시작 줄을 보존해야 합니다.')
        revised_manuscript_text = (manuscript_original_text[:scene_lookup_result['start']]
                                   + original_scene_heading + heading_line_separator + revised_scene_body
                                   + manuscript_original_text[next_section_start:])
        validate_story_document_change(manuscript_relative_path, manuscript_original_text, revised_manuscript_text)
        manuscript_change_record = build_document_change(manuscript_relative_path, manuscript_original_text, revised_manuscript_text)
        current_job_identifier = create_writer_job(workspace_config_values, {
            'mode': EDIT_MODE, 'prompt': f"{scene_lookup_result['scene_id']} 본문 수정", 'target_path': manuscript_relative_path})
        current_job_root = resolve_job_directory(workspace_config_values, current_job_identifier)
        try:
            current_proposal_record = {'kind': EDIT_MODE, 'operation': STORY_BODY_OPERATION, 'reason': '장면 본문 구절 치환', 'warnings': [],
                                       'evidence': [{'scene_id': scene_edit_request['scene_id'], 'revision': scene_edit_request['revision']}],
                                       'changes': [manuscript_change_record],
                                       'snapshot_hashes': snapshot_document_hashes(current_document_entries)}
            current_proposal_path = current_job_root / PROPOSAL_FILENAME
            save_yaml_document(current_proposal_path, current_proposal_record)
            current_proposal_hash = calculate_content_hash(current_proposal_path.read_bytes())
            update_job_status(current_job_root, REVIEW_STAGE, proposal_hash=current_proposal_hash, summary='장면 본문 변경 검토')
        except Exception as proposal_creation_error:
            update_job_status(current_job_root, FAILED_STAGE, error=str(proposal_creation_error))
            raise
        return {'id': current_job_identifier, 'proposal_hash': current_proposal_hash,
                'scene_id': scene_edit_request['scene_id'], 'diff': manuscript_change_record['diff']}


def propose_story_membership_edit(workspace_config_values, membership_edit_request):
    from .story_membership import plan_scene_membership_sources
    with lock_workspace_state(workspace_config_values):
        planned_source_changes = plan_scene_membership_sources(workspace_config_values, membership_edit_request)
        current_document_entries = scan_workspace_documents(workspace_config_values)
        proposal_change_entries = []
        for relative_document_path, (original_source_text, revised_source_text) in planned_source_changes.items():
            if current_document_entries[relative_document_path]['text'] != original_source_text:
                raise ValueError('제안 생성 중 원문 변경')
            proposal_change_entries.append(build_document_change(relative_document_path, original_source_text, revised_source_text))
        manuscript_relative_path = read_story_scene_evidence(workspace_config_values, {'scene_id': membership_edit_request['scene_id']})['source']
        current_job_identifier = create_writer_job(workspace_config_values, {
            'mode': EDIT_MODE, 'prompt': f"{membership_edit_request['scene_id']} 소속 변경", 'target_path': manuscript_relative_path})
        current_job_root = resolve_job_directory(workspace_config_values, current_job_identifier)
        try:
            current_proposal_path = current_job_root / PROPOSAL_FILENAME
            save_yaml_document(current_proposal_path, {
                'kind': EDIT_MODE, 'operation': STORY_MEMBERSHIP_OPERATION, 'reason': '장면 소속 사건 변경',
                'membership_request': membership_edit_request, 'changes': proposal_change_entries,
                'warnings': [], 'evidence': [membership_edit_request],
                'snapshot_hashes': snapshot_document_hashes(current_document_entries)})
            current_proposal_hash = calculate_content_hash(current_proposal_path.read_bytes())
            update_job_status(current_job_root, REVIEW_STAGE, proposal_hash=current_proposal_hash, summary='장면 소속 변경 검토')
        except Exception as proposal_creation_error:
            update_job_status(current_job_root, FAILED_STAGE, error=str(proposal_creation_error))
            raise
        return {'id': current_job_identifier, 'proposal_hash': current_proposal_hash, 'scene_id': membership_edit_request['scene_id'],
                'diff': ''.join(change['diff'] for change in proposal_change_entries)}
