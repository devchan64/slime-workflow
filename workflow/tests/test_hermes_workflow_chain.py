"""격리된 서비스 응답으로 재시작과 생성 결과 전달을 검증한다."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent.workflow_catalog import create_workflow_step_draft
from workflow.domains.hermes_agent.workflow_dispatch import advance_workflow_run
from workflow.domains.hermes_agent.workflow_run_store import WorkflowRunStore


class HermesWorkflowChainTests(unittest.TestCase):

    def test_cancel_delivery_is_claimed_once_even_after_restart(self):
        for reply, expected_delivery in (
            (OSError(), "unconfirmed"),
            ({"cancel_requested": True, "job_id": "other"}, "unconfirmed"),
            ({"cancel_requested": True, "job_id": "job"}, "acknowledged"),
        ):
            with self.subTest(reply=reply), tempfile.TemporaryDirectory() as directory:
                database = Path(directory) / "workflow.sqlite3"
                store = WorkflowRunStore(database)
                step = create_workflow_step_draft("motion", "kimodo", {"prompt": "Walk forward."})
                store.register_workflow_run("original", "session", [step])
                request = store.claim_ready_step("original", "motion")
                store.request_workflow_cancellation("original", "session")
                cancel_requests = []

                def simulated_gateway_command(command, payload):
                    if command == "hermes-delegation-job-status":
                        return {
                            "receipt": {
                                "state": "accepted", "service": "kimodo",
                                "request_id": request["request_id"], "job_id": "job",
                            },
                            "job": {"id": "job", "status": "running"},
                        }
                    self.assertEqual(command, "hermes-delegation-cancel")
                    cancel_requests.append(payload)
                    if isinstance(reply, OSError):
                        raise reply
                    return reply

                advance_workflow_run(store, "original", simulated_gateway_command)
                reopened = WorkflowRunStore(database)
                reopened.request_workflow_cancellation("original", "session")
                advance_workflow_run(reopened, "original", simulated_gateway_command)
                self.assertEqual(cancel_requests, [{"request_id": request["request_id"], "job_id": "job"}])
                observed = reopened.find_session_workflow_steps("session", "motion", "running")
                self.assertEqual(len(observed["steps"]), 1)
                record = reopened.list_run_step_records("original")[0]
                self.assertEqual(record["cancel_delivery"], expected_delivery)
                self.assertEqual(record["state"], "submitting")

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
