"""검증된 접수 기록을 사용하는 공용 GPU 양도 어댑터."""
from workflow.domains.hermes_agent.delegation_states import (
    DELEGATION_RECEIPT_ACCEPTED,
    DELEGATION_RECEIPT_NOT_FOUND,
    DELEGATION_RECEIPT_REJECTED,
    DELEGATION_RECEIPT_UNKNOWN,
)
from workflow.domains.hermes_agent.gpu_handoff_contract import (
    HANDOFF_TARGET_REQUEST,
)
import hashlib
import json
import re

from workflow.domains.hermes_agent.delegation_store import check_delegation_record_exists, read_bounded_delegation_record, validate_service_job_identifier
from workflow.domains.hermes_agent.gpu_handoff_kimodo import KimodoHandoffAdapter, _derived_id
from workflow.common.generation_records import write_record_atomically


class ReceiptHandoffAdapter(KimodoHandoffAdapter):
    def target_request_id(self, record):
        # Proposal IDs are shared with direct submission; older handoffs retain
        # their original derived ID so existing receipts stay readable.
        identifier = record['id']
        return identifier if re.fullmatch(r'flux_[a-f0-9]{64}', identifier) else _derived_id('handoff_', identifier)

    def generation_input(self, record):
        return record[HANDOFF_TARGET_REQUEST]

    def lookup_target(self, record):
        service = record['service']
        self.validate_service(service)
        request_id = self.target_request_id(record)
        data = json.dumps({'service':service, 'request':self.generation_input(record)}, ensure_ascii=False,
                          sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        digest = hashlib.sha256(data).hexdigest()
        with self.store.hold_delegation_storage_lock():
            path = self.store.resolve_delegation_record_path(request_id)
            if not check_delegation_record_exists(path):
                return {'state':DELEGATION_RECEIPT_NOT_FOUND}
            receipt = read_bounded_delegation_record(path)
            if (isinstance(receipt, dict) and receipt.get('version') == 2 and receipt.get('id') == request_id
                    and receipt.get('service') == service and receipt.get('request_sha256') == digest
                    and receipt.get('state') == DELEGATION_RECEIPT_REJECTED):
                return {'state':DELEGATION_RECEIPT_REJECTED, 'service':service, 'input_digest':record['input_digest']}
            if (not isinstance(receipt, dict) or receipt.get('version') != 2 or receipt.get('id') != request_id
                    or receipt.get('service') != service or receipt.get('request_sha256') != digest
                    or receipt.get('state') != DELEGATION_RECEIPT_ACCEPTED or not validate_service_job_identifier(service, receipt.get('job_id'))):
                return {'state':DELEGATION_RECEIPT_UNKNOWN}
            return {'state':DELEGATION_RECEIPT_ACCEPTED,'service':service,'input_digest':record['input_digest'],'job_id':receipt['job_id']}

    def seal_unsubmitted_target(self, record):
        service = record['service']
        self.validate_service(service)
        request_id = self.target_request_id(record)
        data = json.dumps({'service':service, 'request':self.generation_input(record)}, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        digest = hashlib.sha256(data).hexdigest()
        with self.store.hold_delegation_storage_lock():
            path = self.store.resolve_delegation_record_path(request_id)
            if check_delegation_record_exists(path):
                return False
            write_record_atomically(path, {'version':2, 'id':request_id, 'service':service, 'request_sha256':digest, 'state':DELEGATION_RECEIPT_REJECTED})
            return True
