"""모델 백업과 복구의 비교 기준. 스냅샷 검증 기록은 공급자가 발급한 해시와 구분한다."""

SHA256_DIGEST = 'sha256'
GIT_BLOB_SHA1 = 'git-sha1'
SNAPSHOT_RESTORE_VERIFICATION = 'snapshot_manifest_sha256'
SIZE_AND_MTIME = 'size_and_mtime'
