"""MiniMax 영상 작업자와 GPU 대기열의 재시도 및 오류 기록 규격."""

BF16_PRECISION = 'bf16'
FP32_PRECISION = 'fp32'
LAYER_REPORT = 'numeric-layer.json'
NUMERIC_MODE = 'numeric-mode.json'
NUMERIC_DIAGNOSTICS = 'numeric-diagnostics.json'
REPEATED_FAILURE_RECORD = 'repeated-failure.json'
REPEATED_FAILURE_SIGNAL = 'minimax-i2v-repeated-failure'
ROLE_ENV = 'H3_PROCESS_ROLE'
RETRY_PLAN_ENV = 'H3_RETRY_PLAN'
INITIAL_ROLE = 'initial'
RETRY_ROLE = 'retry'
AUDIO_FALLBACK = 'fallback'

RETRY_EXIT_CODE = 75
REPEATED_FAILURE_EVENT = 'MiniMax I2V 동일 오류 2회 연속 발생'
LEGACY_PAUSE_TEXT = '같은 오류가 2회'
ATTEMPT_LOG_BOUNDARY = '임시 작업 경로:'
