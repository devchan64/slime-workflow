"""Hermes 실행기와 작업자가 공유하는 작업 기록의 파일명과 상태값."""

HERMES_SERVICE_NAME = 'hermes-agent'
WORKER_COMMAND_FILENAME = 'gpu-command.json'
WORKER_STATUS_FILENAME = 'status.json'
WORKER_QUEUED_STATE = 'queued'
WORKER_RUNNING_STATE = 'running'
WORKER_CANCELLED_STATE = 'cancelled'
WORKER_COMPLETED_STATE = 'completed'
WORKER_FAILED_STATE = 'failed'
