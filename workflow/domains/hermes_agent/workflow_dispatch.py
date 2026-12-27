"""준비된 단계를 기존 생성기 접수 명령으로 보내고 번역 완료를 관측한다."""
from generators.music.service_constants import SOUND_EFFECT_SERVICE
from workflow.common.gpu_job_contract import (
    HERMES_SERVICE_NAME,
    KIMODO_GENERATOR_SERVICE,
    PROMPT_TRANSLATION_SERVICE,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
)
from workflow.domains.hermes_agent.delegation_states import DELEGATION_RECEIPT_ACCEPTED
from .workflow_step_contract import (
    CANCELLABLE_SOURCE_STATES, CANCEL_DELIVERY_PENDING, OBSERVED_SOURCE_STATES,
    SOURCE_JOB_UNKNOWN, STEP_CANCELLED_STATE, STEP_FAILED_STATE, STEP_SUBMITTING_STATE,
    UNSUCCESSFUL_SOURCE_STATES,
)
import os
from .workflow_catalog import WORKFLOW_GENERATOR_COMMANDS
from workflow.common.management_environment import DEFAULT_GATEWAY_ADDRESS, validate_gateway_address
from workflow.common.management_gateway import execute_management_command


MANAGEMENT_GATEWAY_ENVIRONMENT_KEY = "SLIME_MANAGEMENT_GATEWAY_URL"


def _deliver_pending_cancel(run_store, step_record, job_identifier, generator_commands, service_fields, send_command):
    """전송 전에 취소 요청을 선점한다. 응답 유실이나 작업 ID 불일치 시 미확인 상태로 남겨 재전송을 막는다."""
    request_identifier = step_record["request_id"]
    if step_record["cancel_delivery"] != CANCEL_DELIVERY_PENDING:
        return
    if not run_store.claim_pending_cancellation(request_identifier):
        return
    payload = {**service_fields, "request_id": request_identifier, "job_id": job_identifier}
    try:
        response = send_command(generator_commands["cancel"], payload)
    except (ValueError, OSError, RuntimeError):
        return
    if (isinstance(response, dict) and response.get("cancel_requested") is True
            and response.get("job_id") == job_identifier):
        run_store.acknowledge_cancel_delivery(request_identifier)


def call_workflow_management_command(current_command_name, current_payload_record):
    management_gateway_address = validate_gateway_address(os.environ.get(
        MANAGEMENT_GATEWAY_ENVIRONMENT_KEY, DEFAULT_GATEWAY_ADDRESS))
    return execute_management_command(HERMES_SERVICE_NAME, current_command_name, current_payload_record,
                                      management_gateway_address)


def advance_workflow_run(workflow_run_store, workflow_run_identifier, gateway_command_handler=call_workflow_management_command):
    for current_step_record in workflow_run_store.list_run_step_records(workflow_run_identifier):
        current_step_identifier = current_step_record["step_id"]
        current_generator_commands = WORKFLOW_GENERATOR_COMMANDS.get(current_step_record["generator"])
        audio_step_selected = current_step_record["generator"] == SOUND_EFFECT_SERVICE
        service_request_fields = {"service": current_step_record["generator"]} if audio_step_selected else {}
        if current_step_record["state"] == STEP_SUBMITTING_STATE:
            expected_service_name = current_step_record["generator"]
            if current_generator_commands is None:
                workflow_run_store.record_source_observation(current_step_record["request_id"], SOURCE_JOB_UNKNOWN)
                continue
            translation_step_selected = expected_service_name == PROMPT_TRANSLATION_SERVICE
            status_command_name = current_generator_commands["status"]
            try:
                current_status_record = gateway_command_handler(status_command_name, {
                    **service_request_fields, "request_id": current_step_record["request_id"]})
            except (ValueError, OSError, RuntimeError):
                workflow_run_store.record_source_observation(current_step_record["request_id"], SOURCE_JOB_UNKNOWN)
                continue
            current_receipt_record = current_status_record.get("receipt") if isinstance(current_status_record, dict) else None
            if (not isinstance(current_receipt_record, dict) or current_receipt_record.get("state") != DELEGATION_RECEIPT_ACCEPTED
                    or current_receipt_record.get("service") != expected_service_name
                    or current_receipt_record.get("request_id") != current_step_record["request_id"]
                    or not isinstance(current_receipt_record.get("job_id"), str) or not current_receipt_record["job_id"]
                    or current_step_record.get("source_job_id") not in (None, current_receipt_record["job_id"])):
                workflow_run_store.record_source_observation(current_step_record["request_id"], SOURCE_JOB_UNKNOWN)
                continue
            observed_job_record = current_status_record.get("job")
            if (not isinstance(observed_job_record, dict) or
                    ("id" in observed_job_record and observed_job_record["id"] != current_receipt_record["job_id"])):
                workflow_run_store.record_source_observation(current_step_record["request_id"], SOURCE_JOB_UNKNOWN)
                continue
            observed_job_state = observed_job_record.get("status")
            if observed_job_state not in OBSERVED_SOURCE_STATES:
                observed_job_state = SOURCE_JOB_UNKNOWN
            workflow_run_store.record_source_observation(current_step_record["request_id"], observed_job_state,
                                                        current_receipt_record["job_id"])
            if observed_job_state in CANCELLABLE_SOURCE_STATES:
                _deliver_pending_cancel(
                    workflow_run_store, current_step_record, current_receipt_record["job_id"],
                    current_generator_commands, service_request_fields, gateway_command_handler,
                )
                continue
            if observed_job_state in UNSUCCESSFUL_SOURCE_STATES:
                terminal_state_name = STEP_FAILED_STATE if observed_job_state == WORKER_FAILED_STATE else STEP_CANCELLED_STATE
                workflow_run_store.close_unsuccessful_step(workflow_run_identifier, current_step_record, terminal_state_name)
            elif observed_job_state == WORKER_COMPLETED_STATE:
                try:
                    if translation_step_selected:
                        workflow_run_store.record_translation_completion(workflow_run_identifier, current_step_identifier,
                            current_receipt_record["job_id"], current_status_record)
                    elif expected_service_name == KIMODO_GENERATOR_SERVICE:
                        workflow_run_store.record_kimodo_completion(workflow_run_identifier, current_step_identifier, current_status_record)
                    elif audio_step_selected:
                        workflow_run_store.record_effect_audio_completion(workflow_run_identifier, current_step_identifier, current_status_record)
                    else:
                        raise ValueError('지원하지 않는 워크플로우 생성기입니다.')
                except (ValueError, FileNotFoundError):
                    workflow_run_store.block_unusable_result(workflow_run_identifier, current_step_record,
                        "완료 결과가 없거나 형식 검증에 실패했습니다. 원 서비스의 결과를 확인하세요.")
                except OSError:
                    workflow_run_store.record_source_observation(current_step_record["request_id"], SOURCE_JOB_UNKNOWN)
            continue
        claimed_step_record = workflow_run_store.claim_ready_step(workflow_run_identifier, current_step_identifier)
        if claimed_step_record is not None:
            if current_generator_commands is None:
                workflow_run_store.block_unusable_result(workflow_run_identifier, current_step_record,
                    "등록된 생성기의 실행 어댑터가 없습니다.")
                continue
            try:
                gateway_command_handler(current_generator_commands["submit"], claimed_step_record | service_request_fields)
            except (ValueError, OSError, RuntimeError):
                workflow_run_store.record_source_observation(claimed_step_record["request_id"], SOURCE_JOB_UNKNOWN)
