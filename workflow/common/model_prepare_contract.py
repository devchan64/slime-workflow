"""분리 실행하는 모델 준비 프로세스와 작업자의 파일 및 실행 인자."""

PROFILE_OPTION = '--profile'
STATUS_PATH_OPTION = '--status-path'
LOCK_FD_OPTION = '--lock-fd'
LICENSES_ONLY_OPTION = '--licenses-only'
PREPARATION_LOCK = 'worker.lock'
PREPARATION_LOG = 'worker.log'
PREPARATION_STATUS_FILE = 'status.json'
MODEL_USAGE_LOCK = 'model-use.lock'
PREPARATION_DIRECTORY = '.local/model-preparation'
PREPARATION_WORKER_MODULE = 'workflow.common.model_prepare_worker'
