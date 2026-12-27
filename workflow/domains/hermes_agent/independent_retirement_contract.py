"""독립 서버 종료 요청과 후속 정리의 단계별 관측값."""

SERVER_QUERY_METHOD = 'GET'
SERVER_IDENTITY_PATH = '/api/host/identity'
READONLY_READY_PATH = '/api/slime/readonly-ready'
SERVER_RETIREMENT_PATH = '/api/health/retirement'
RETIREMENT_PREPARE_ACTION = 'prepare'
RETIREMENT_COMMIT_ACTION = 'commit'

RETIREMENT_STATE_WAITING = 'waiting'
RETIREMENT_STATE_STARTED = 'started'
RETIREMENT_STATE_COMMITTED = 'committed'
RETIREMENT_STATE_UNCONFIRMED = 'unconfirmed'
RETIREMENT_STOP_REQUESTED = 'stop_requested'

NAMESPACE_EXIT_PENDING = 'cleanup_unverified'
NAMESPACE_EXIT_RECORDED = 'recorded'

SOCKET_CLEANUP_IN_PROGRESS = 'cleaning'
SOCKET_CLEANUP_COMPLETE = 'cleaned'
SOCKET_CLEANUP_RECORDED = 'recorded'
