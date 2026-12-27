"""맵 관리 명령과 콘텐츠 API 경로. 폐기된 복구 요청도 명시적으로 거절할 수 있도록 식별한다."""

CONTENT_DATABASE_SEED_COMMAND = 'database-seed'
CONTENT_DATABASE_STATUS_COMMAND = 'database-status'
CONTENT_DATABASE_SYNC_COMMAND = 'database-sync'
CONTENT_DATABASE_SNAPSHOT_COMMAND = 'database-snapshot'
RETIRED_DATABASE_RESTORE = 'database-restore'
CONTENT_STATUS_PATH = '/internal/v1/content/status'
CONTENT_SEED_PATH = '/internal/v1/content/seed/bundle'

DATABASE_COMMANDS = (
    CONTENT_DATABASE_SEED_COMMAND, CONTENT_DATABASE_STATUS_COMMAND,
    CONTENT_DATABASE_SYNC_COMMAND, CONTENT_DATABASE_SNAPSHOT_COMMAND, RETIRED_DATABASE_RESTORE,
)
DATABASE_ROUTES = {f'/map-assets/{command}': command for command in DATABASE_COMMANDS}
