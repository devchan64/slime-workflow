#!/usr/bin/env bash
# 검수 전용 빌드의 로그와 진행 상태를 기록한다.
set -Eeuo pipefail
review_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$PWD/scripts/script_logging.sh"
cd "$SCRIPT_LOG_ROOT"
mkdir -p .tmp
# 빌드 동안만 프론트의 설치 패키지와 게임 어댑터를 연결한다.
stage_review_inputs() (
  local stage
  stage="$(mktemp -d .tmp/game-review.XXXXXXXX)"
  trap 'rm -rf -- "$stage"' EXIT
  cp -R "$review_root/review" "$review_root/scripts" "$stage/"
  ln -s "$PWD/src" "$PWD/packages" "$stage/"
  ln -s "$PWD/scripts/asset-list-module.mjs" "$PWD/scripts/battlefield-preview-data.mjs" "$stage/scripts/"
  if [[ "${1:-}" == --test ]]; then
    cp -R "$review_root/tests" "$stage/"
    (cd "$stage" && node --test tests/*.test.mjs)
  else
    node "$stage/scripts/build-ui-review.mjs"
  fi
)
if [[ "${1:-}" == --test ]]; then
  stage_review_inputs --test
  exit
fi
# 검수 번들 선택과 정리가 겹치지 않도록 같은 잠금을 사용한다.
exec 8>>.tmp/ui-review-build.lock
flock -x 8
npm run prepare:map-assets -- --check
npm run prepare:sprite-assets -- --check
export UI_REVIEW_SOURCE_COMMIT="$(git rev-parse HEAD)"
if [[ -n "$(git status --porcelain)" ]]; then
  export UI_REVIEW_SOURCE_DIRTY=true
else
  export UI_REVIEW_SOURCE_DIRTY=false
fi
stage_review_inputs
