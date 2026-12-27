"""접수 응답과 실제 작업 진행 상태를 구분하는 운영 이력 검증."""

from unittest import TestCase
from unittest.mock import Mock

from workflow.common.operations_history import (
    read_operations_capture_status,
    read_operations_priority_request,
)


class OperationsHistoryTests(TestCase):
    def test_unknown_priority_receipt_stops_after_lookup(self):
        request_id = 'priority_' + 'a' * 64
        command = Mock(return_value={'request_id': request_id, 'state': 'unknown'})

        notice = read_operations_priority_request(request_id, command)

        self.assertIn('자동 재요청하지 말고', notice)
        command.assert_called_once_with('hermes-agent', 'hermes-priority-receipt', {'request_id': request_id})

    def test_capture_completion_belongs_to_job_only(self):
        row = ['1', 'review-capture', 'job', 'review-capture', '맵 · request_01']
        receipt = {'state': 'accepted', 'request_id': 'request_01', 'service': 'map-review', 'job_id': 'job'}
        command = Mock(return_value={
            'receipt': receipt,
            'job': {'status': 'completed', 'result_available': True},
        })

        self.assertIn('맵 캡처 · 완료 · 결과 확인 가능', read_operations_capture_status(row, command))
        receipt['state'] = 'completed'
        self.assertIn('일치하지 않습니다', read_operations_capture_status(row, command))
