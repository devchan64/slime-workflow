// 관리 화면의 읽기·검토 요청 경로다. 게이트웨이 명령명은 managementIds에서 관리한다.
export const managementRequestPaths = Object.freeze({
  operationsDiff: "/management/assistant/operations-diff",
  operationsGpu: "/management/assistant/operations-gpu",
  operationsJobs: "/management/assistant/operations-jobs",
  operationsPriorityReview: "/management/assistant/operations-priority-review",
  operationsRecoveryReview: "/management/assistant/operations-recovery-review",
});
