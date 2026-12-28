"""수동 큐 확인 없이 관리 HTTP 조회만으로 검수 상태를 확인하는 계약."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import Mock, patch

import check_responses as check


class CheckResponsesTests(unittest.TestCase):
    def setUp(self):
        self.report = dict(report_id="sample", title="검수", items=[
            dict(id=status, status=status, claim_id="비공개", question="변경?", memo="검토")
            for status in ("approved", "processing", "pending", "done", "rejected")
        ])

    def test_only_read_commands_and_no_claim_id(self):
        request = Mock(side_effect=[self.report, dict(report_id="sample", notifications=[])])
        result = check.inspect_report("sample", request)
        self.assertEqual([call.args[1] for call in request.call_args_list],
                         ["hermes-report-get", "hermes-report-delivery"])
        self.assertEqual(set(result["counts"]), set(check.STATUS_LABELS))
        self.assertNotIn("비공개", str(result))
        self.assertEqual(result["items"][-1]["memo"], "검토")

    def test_delivery_failure_keeps_responses(self):
        result = check.inspect_report("sample", Mock(side_effect=[self.report, ValueError("통신")]))
        self.assertTrue(result["errors"])
        self.assertEqual(result["counts"]["approved"], 1)

    def test_legacy_and_new_notifications(self):
        result = check.delivery_summary(dict(notify_thread_id="a", author_thread_id="b",
                                             coordinator_thread_id="a", notifications=[
            dict(id=1, status="queued", approved_count=1),
            dict(id=3, role="author", thread_id="b", status="waiting", approved_count=1),
            dict(id=2, role="author", thread_id="b", status="unknown", approved_count=1),
        ]))
        self.assertEqual(result["targets"], {"author": "b", "coordinator": "a"})
        self.assertEqual(result["counts"]["unknown"], 1)
        self.assertEqual([row["id"] for row in result["latest"]], [1, 3])

    def test_batch_includes_failures_and_deduplicates(self):
        records = [dict(report_id="missing", errors=["통신"]), dict(report_id="sample", errors=[])]
        with patch.object(check, "inspect_report", side_effect=records) as inspect, redirect_stdout(StringIO()) as stream:
            self.assertEqual(check.main(["missing", "missing", "sample", "--json"]), 1)
        self.assertEqual(json.loads(stream.getvalue()), records)
        self.assertEqual(inspect.call_count, 2)
