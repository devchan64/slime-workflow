"""Hermes 실행기와 서비스가 공유하는 이벤트와 작업 진행 기록."""

CODING_CONTEXT_MODE = 'coding'
TOOL_USE_EVENT_TYPE = 'tool_use'
TOOL_RESULT_EVENT_TYPE = 'tool_result'
WORKER_RESULT_EVENT = 'result'
CONTEXT_EXCHANGE_DIRECTORY = 'context-exchange'
TERMINAL_TOOL_NAME = 'terminal'
TOOL_RESULT_SUCCESS = 'success'
TOOL_RESULT_ERROR = 'error'
TOOL_RESULT_RECORDED = 'recorded'
CONTEXT_PROGRESS_FILENAME = 'progress.json'
WORKER_PROGRESS_FILENAME = 'worker-progress.json'
WORKER_INFERENCE_STAGE = 'inference'
