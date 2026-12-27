"""대화 세션별 워크플로우의 관리 게이트웨이 명령."""
import base64
import re

from . import command_ids
from .form_library import FORM_LIST_OPERATION, FORM_READ_OPERATION, FORM_SAVE_OPERATION, execute_form_library
from .workflow_catalog import read_workflow_generator_catalog
from .workflow_run_store import WorkflowRunStore


WORKFLOW_STORAGE_PATH = ".local/hermes-workflows"
WORKFLOW_DATABASE_FILENAME = "runs.sqlite3"
FORM_COMMAND_OPERATIONS = {
    command_ids.FORM_LIST_COMMAND: FORM_LIST_OPERATION,
    command_ids.FORM_READ_COMMAND: FORM_READ_OPERATION,
    command_ids.FORM_SAVE_COMMAND: FORM_SAVE_OPERATION,
}


def _validate_form_fields(operation: str, payload: dict) -> None:
    fields = {"session_id"}
    if operation != FORM_LIST_OPERATION:
        fields.update(("form_id", "form_version"))
    if operation == FORM_SAVE_OPERATION:
        fields.update(("form_name", "definition_text"))
        if "copied_from" in payload:
            fields.add("copied_from")
    if fields != payload.keys():
        raise ValueError("폼 목록 명령 필드를 확인하세요.")


def _validate_workflow_fields(current_command_name: str, current_payload_record: dict) -> None:
    """실행 저장소를 열기 전에 명령별 필드와 세션·실행 ID를 검사한다."""
    required_field_names = {"session_id", "run_id"}
    if current_command_name == command_ids.WORKFLOW_LIST_COMMAND:
        required_field_names = {"session_id", "category", "state"}
        if "search_filters" in current_payload_record:
            required_field_names.add("search_filters")
            if not isinstance(current_payload_record["search_filters"], dict):
                raise ValueError("검색 조건은 객체여야 합니다.")
    elif current_command_name == command_ids.WORKFLOW_DRAFT_READ_COMMAND:
        required_field_names = {"session_id"}
    elif current_command_name == command_ids.WORKFLOW_DRAFT_SAVE_COMMAND:
        required_field_names = {"session_id", "revision", "definition_text"}
    elif current_command_name == command_ids.WORKFLOW_RETRY_COMMAND:
        required_field_names.update({"step_id", "source_request"})
    elif current_command_name in (command_ids.WORKFLOW_IMAGE_PREVIEW_COMMAND, command_ids.WORKFLOW_AUDIO_PREVIEW_COMMAND):
        required_field_names.add("step_id")
    elif current_command_name == command_ids.WORKFLOW_SELECT_COMMAND:
        required_field_names.update({"step_id", "input_field", "source_request", "digest"})
    elif current_command_name == command_ids.WORKFLOW_REGISTER_COMMAND:
        required_field_names.add("steps")
    elif current_command_name not in (command_ids.WORKFLOW_VIEW_COMMAND, command_ids.WORKFLOW_CANCEL_COMMAND):
        raise ValueError("지원하지 않는 워크플로우 명령입니다.")
    if current_payload_record.keys() != required_field_names:
        raise ValueError("워크플로우 명령 필드를 확인하세요.")
    for current_field_name in required_field_names.intersection({"session_id", "run_id"}):
        current_identifier_value = current_payload_record[current_field_name]
        if not isinstance(current_identifier_value, str) or not re.fullmatch("[a-f0-9]{32}", current_identifier_value):
            raise ValueError("세션과 실행 ID는 32자리 소문자 16진수입니다.")


def execute_workflow_command(workflow_root_directory, current_command_name, current_payload_record):
    if current_command_name == command_ids.WORKFLOW_REVIEW_COMMAND:
        from .workflow_review import review_conversation_workflow_definition
        if set(current_payload_record) != {"session_id", "definition_text"} or not all(
                isinstance(value, str) for value in current_payload_record.values()):
            raise ValueError("세션 ID와 워크플로우 정의를 문자열로 입력하세요.")
        return review_conversation_workflow_definition(current_payload_record["session_id"],
                                                      current_payload_record["definition_text"])
    if current_command_name in FORM_COMMAND_OPERATIONS:
        operation = FORM_COMMAND_OPERATIONS[current_command_name]
        _validate_form_fields(operation, current_payload_record)
        return execute_form_library(workflow_root_directory / WORKFLOW_STORAGE_PATH, operation, current_payload_record)
    if current_command_name == command_ids.WORKFLOW_CATALOG_COMMAND:
        if current_payload_record:
            raise ValueError("카탈로그 조회에는 입력이 필요하지 않습니다.")
        return {"generators": read_workflow_generator_catalog()}
    _validate_workflow_fields(current_command_name, current_payload_record)
    workflow_storage_directory = workflow_root_directory / WORKFLOW_STORAGE_PATH
    workflow_storage_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    workflow_run_store = WorkflowRunStore(workflow_storage_directory / WORKFLOW_DATABASE_FILENAME)
    if current_command_name == command_ids.WORKFLOW_LIST_COMMAND:
        return workflow_run_store.find_session_workflow_steps(current_payload_record["session_id"],
            current_payload_record["category"], current_payload_record["state"], current_payload_record.get("search_filters"))
    if current_command_name == command_ids.WORKFLOW_DRAFT_READ_COMMAND:
        return workflow_run_store.read_session_draft(current_payload_record["session_id"])
    if current_command_name == command_ids.WORKFLOW_DRAFT_SAVE_COMMAND:
        return workflow_run_store.save_session_draft(current_payload_record["session_id"], current_payload_record["revision"],
                                                    current_payload_record["definition_text"])
    workflow_run_identifier = current_payload_record["run_id"]
    conversation_session_identifier = current_payload_record["session_id"]
    if current_command_name == command_ids.WORKFLOW_REGISTER_COMMAND:
        workflow_run_store.register_workflow_run(workflow_run_identifier, conversation_session_identifier,
                                                 current_payload_record["steps"])
    if current_command_name == command_ids.WORKFLOW_AUDIO_PREVIEW_COMMAND:
        audio_content_bytes = workflow_run_store.read_pinned_effect_audio(
            workflow_run_identifier, conversation_session_identifier, current_payload_record["step_id"])
        return {"wav": base64.b64encode(audio_content_bytes).decode("ascii")}
    if current_command_name == command_ids.WORKFLOW_IMAGE_PREVIEW_COMMAND:
        return workflow_run_store.read_pinned_image_preview(workflow_run_identifier, conversation_session_identifier, current_payload_record["step_id"])
    if current_command_name == command_ids.WORKFLOW_SELECT_COMMAND:
        workflow_run_store.select_workflow_output(workflow_run_identifier, conversation_session_identifier,
            current_payload_record["step_id"], current_payload_record["input_field"],
            current_payload_record["source_request"], current_payload_record["digest"])
    if current_command_name == command_ids.WORKFLOW_RETRY_COMMAND:
        workflow_run_identifier = workflow_run_store.retry_failed_step(workflow_run_identifier, conversation_session_identifier,
            current_payload_record["step_id"], current_payload_record["source_request"])
    if current_command_name == command_ids.WORKFLOW_CANCEL_COMMAND:
        workflow_run_store.request_workflow_cancellation(workflow_run_identifier, conversation_session_identifier)
    return workflow_run_store.read_session_run_view(workflow_run_identifier, conversation_session_identifier)
