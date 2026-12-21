#!/usr/bin/env bash
# 전체 작업공간에서만 실행한다. 소비자 파일을 다시 생성하지 않는다.
set -euo pipefail
cd "$(dirname "$0")/.."
if (( $# > 1 )) || [[ $# == 1 && $1 != --sync-renderers ]]; then
  echo "사용법 $0 [--sync-renderers]" >&2
  exit 2
fi
mkdir -p .tmp/test/version-audit
audit_log_path=$(mktemp .tmp/test/version-audit/XXXXXXXX.log)
report_audit_step() {
  printf '%s/asset-version/%s\n' "$(date -Is)" "$*" | tee -a "$audit_log_path"
}
run_audit_stage() {
  local audit_stage_name=$1 audit_stage_pid audit_exit_status=0
  shift
  report_audit_step "$audit_stage_name $*"
  "$@" >>"$audit_log_path" 2>&1 &
  audit_stage_pid=$!
  while kill -0 "$audit_stage_pid" 2>/dev/null; do
    sleep 1
    if (( SECONDS >= next_report_time )); then
      report_audit_step "$audit_stage_name 진행 중 $(wc -l <"$audit_log_path")줄 $(grep -v '/asset-version/' "$audit_log_path" | tail -1 | cut -c1-120 || true)"
      next_report_time=$((SECONDS + 4))
    fi
  done
  wait "$audit_stage_pid" || audit_exit_status=$?
  if [[ $audit_stage_name == 회귀 ]]; then
    grep -E '^Ran |^OK|^FAILED' "$audit_log_path" || true
    if grep -q '^OK (skipped=' "$audit_log_path"; then audit_exit_status=1; fi
  fi
  if (( audit_exit_status )); then
    report_audit_step "실패($audit_exit_status) $*"
    tail -20 "$audit_log_path"
    audit_failure_count=$((audit_failure_count + 1))
  fi
}
audit_failure_count=0
next_report_time=$((SECONDS + 4))
report_audit_step "시작 $audit_log_path"
run_audit_stage 원장 .venv/bin/python -u -m workflow.common.asset_version_audit
run_audit_stage 캐릭터 node ../slime-frontend/scripts/prepare-map-assets.mjs --sprites --check
run_audit_stage 지도 node ../slime-frontend/scripts/prepare-map-assets.mjs --check
run_audit_stage UI node ../slime-frontend/scripts/prepare-map-assets.mjs --ui --check
if [[ ${1:-} == --sync-renderers && $audit_failure_count == 0 ]]; then
  run_audit_stage 렌더러 .venv/bin/python -u -m workflow.maintenance.sync_renderers --apply
else
  run_audit_stage 렌더러 .venv/bin/python -u -m workflow.maintenance.sync_renderers
fi
run_audit_stage 앵커편집기 node --test workflow/tests/animation_action_review.test.mjs workflow/tests/sprite_anchor*.test.mjs
run_audit_stage 회귀 .venv/bin/python -m unittest -v workflow.tests.test_asset_version_audit workflow.tests.test_database_images \
  generators.animation.tests.test_walk_packing workflow.tests.test_animation_revisions workflow.tests.test_sheet_versions \
  workflow.tests.test_anchor_history workflow.tests.test_anchor_asset_update workflow.tests.test_registration_delivery \
  workflow.tests.test_battle_renderer_bundle workflow.tests.test_sync_renderers
report_audit_step "완료 실패 단계 $audit_failure_count / $audit_log_path"
exit "$audit_failure_count"
