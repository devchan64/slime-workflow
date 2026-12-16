"""격리된 서비스 응답으로 재시작과 생성 결과 전달을 검증한다."""
import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from workflow.domains.hermes_agent.workflow_catalog import create_workflow_step_draft
from workflow.domains.hermes_agent.workflow_dispatch import advance_workflow_run
from workflow.domains.hermes_agent.workflow_run_store import WorkflowRunStore


class HermesWorkflowChainTests(unittest.TestCase):

    def test_kimodo_retry_preserves_expanded_generator_request(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "workflow.sqlite3"
            store = WorkflowRunStore(database)
            step = create_workflow_step_draft("motion", "kimodo", {"prompt": "Walk forward."})
            store.register_workflow_run("original", "session", [step])
            original = store.claim_ready_step("original", "motion")
            store.close_unsuccessful_step("original", store.list_run_step_records("original")[0], "failed")
            retry = store.retry_failed_step("original", "session", "motion", original["request_id"])
            reopened = WorkflowRunStore(database)
            self.assertEqual(reopened.retry_failed_step("original", "session", "motion", original["request_id"]), retry)
            with patch("workflow.domains.hermes_agent.delegation_proposal.validate_kimodo_proposal_inputs",
                       side_effect=AssertionError("retry must reuse saved settings")):
                retried = reopened.claim_ready_step(retry, "motion")
            self.assertEqual(retried["request"], original["request"])
            self.assertNotEqual(retried["request_id"], original["request_id"])
