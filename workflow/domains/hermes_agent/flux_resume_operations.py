"""FLUX 원 서비스의 재개 예비 검토를 Hermes에서 확인한다."""
import re
from pathlib import Path
from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier


def preview_hermes_flux_resume(current_service_name,current_job_identifier):
    from workflow.domains.image.flux_profiles import FLUX_IMAGE_PROFILE_RECORDS
    if current_service_name in FLUX_IMAGE_PROFILE_RECORDS or current_service_name == 'flux-expression':
        raise ValueError('FLUX 생성기는 폐기되어 재개할 수 없습니다.')
    raise ValueError('FLUX 재개 검토 대상 오류')


FLUX_RESUME_RECEIPT_ROOT=Path(__file__).resolve().parents[3]/'.local/hermes-agent/flux-resume-receipts'


def validate_flux_resume_target(current_service_name,current_job_identifier,current_fingerprint_value=None):
    from workflow.domains.image.flux_profiles import FLUX_IMAGE_PROFILE_RECORDS
    if not isinstance(current_service_name,str) or current_service_name not in FLUX_IMAGE_PROFILE_RECORDS or not validate_service_job_identifier(current_service_name,current_job_identifier):
        raise ValueError('FLUX 재개 대상 오류')
    if current_fingerprint_value is not None and (not isinstance(current_fingerprint_value,str) or not re.fullmatch(r'[a-f0-9]{64}',current_fingerprint_value)):
        raise ValueError('FLUX 재개 확인값 오류')


def read_hermes_flux_resume_receipt(current_request_identifier):
    from workflow.domains.hermes_agent.resume_receipt_store import read_resume_receipt_record
    return read_resume_receipt_record(FLUX_RESUME_RECEIPT_ROOT,current_request_identifier,validate_flux_resume_target)


def submit_hermes_flux_resume_once(current_request_identifier,current_service_name,current_job_identifier,current_fingerprint_value):
    from workflow.domains.hermes_agent.resume_receipt_store import submit_resume_receipt_once
    return submit_resume_receipt_once(FLUX_RESUME_RECEIPT_ROOT, current_request_identifier, current_service_name,
                                      current_job_identifier, current_fingerprint_value, validate_flux_resume_target, None)
