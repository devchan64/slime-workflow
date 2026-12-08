"""기존 접수 영수증과 호환되는 제안 식별자."""
import hashlib
import json


def proposal_request_id(session_id, job_id, service):
    encoded = json.dumps([session_id, job_id, service], separators=(",", ":")).encode()
    return "flux_" + hashlib.sha256(encoded).hexdigest()
