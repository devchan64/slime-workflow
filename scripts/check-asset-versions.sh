#!/usr/bin/env bash
# 기본 검사는 원장과 소비자 잠금, 배포본을 변경하지 않는다.
set -euo pipefail
cd "$(dirname "$0")/.."
if (( $# > 1 )) || [[ $# == 1 && $1 != --sync-renderers && $1 != --workflow-only ]]; then
  echo "사용법 $0 [--workflow-only | --sync-renderers]" >&2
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
  local start_line
  report_audit_step "$audit_stage_name $*"
  start_line=$(wc -l < "$audit_log_path")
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
  local summary
  summary=$(tail -n "+$((start_line + 1))" "$audit_log_path" | grep -E '^Ran |^OK|^FAILED|^# (pass|fail|skipped|todo) |[0-9]+ (passed|skipped)' || true)
  local expected_result=''
  case "$audit_stage_name" in
    정책|번역|회귀) expected_result='^Ran [1-9][0-9]* tests? ' ;;
    생성화면|앵커편집기) expected_result='^# pass [1-9]' ;;
    문서회귀) expected_result='[1-9][0-9]* passed' ;;
  esac
  if [[ -n $expected_result ]] && ! grep -Eq "$expected_result" <<<"$summary"; then
    report_audit_step "$audit_stage_name 검사 결과 누락"
    if (( audit_exit_status == 0 )); then audit_exit_status=1; fi
  fi
  if grep -Eq 'skipped=[1-9]|[1-9][0-9]* skipped|^# (skipped|todo) [1-9]|^Ran 0 tests|^# pass 0$' <<<"$summary"; then
    report_audit_step "$audit_stage_name 필수 검사 미실행"
    if (( audit_exit_status == 0 )); then audit_exit_status=1; fi
  fi
  report_audit_step "$audit_stage_name 종료($audit_exit_status) ${summary//$'\n'/ }"
  if (( audit_exit_status )); then
    report_audit_step "실패($audit_exit_status) $*"
    tail -20 "$audit_log_path"
    audit_failure_count=$((audit_failure_count + 1))
  fi
}
audit_failure_count=0
next_report_time=$((SECONDS + 4))
report_audit_step "시작 $audit_log_path"
run_audit_stage 정책 .venv/bin/python -m unittest -v \
  workflow.tests.test_asset_version_audit workflow.tests.test_animation_revisions workflow.tests.test_sync_renderers workflow.tests.test_renderer_versions \
  workflow.tests.test_minimax_h3_image workflow.tests.test_minimax_image_input_restore workflow.tests.test_minimax_image_resume \
  workflow.tests.test_generation_storage workflow.tests.test_common_prompt_versions \
  workflow.tests.test_hermes_official_skills.OfficialSkillsTests.test_writer_document_version_rules
run_audit_stage 생성화면 node --test workflow/tests/{translation_glossary,minimax_image_preview}.test.mjs
if [[ ${1:-} == --workflow-only ]]; then
  report_audit_step "단독 검사 완료 실패 단계 $audit_failure_count / $audit_log_path (설계·원장·소비자·배포본 제외)"
  exit "$audit_failure_count"
fi
check_game_release() (
  local server_root=../slime-server
  local server_python=.venv/bin/python
  local release_module=app.content_release
  cd "$server_root" || exit 1
  if [[ ! -x $server_python ]]; then
    echo "slime-server에서 .venv를 만들고 requirements.txt를 설치하세요." >&2
    exit 1
  fi
  "$server_python" -m "$release_module"
)
run_audit_stage 게임발행 check_game_release
for repo in slime-lore slime-system-docs; do
  if [[ -d ../$repo ]]; then
    run_audit_stage "$repo" .venv/bin/python "../$repo/scripts/check_design_docs.py"
  else
    report_audit_step "$repo 없음 · 문서 검사는 별도 검사 대상"
  fi
done
run_audit_stage 번역 .venv/bin/python -m unittest -v \
  workflow.tests.test_prompt_translation.TranslationServiceTests.test_approved_terms_report_mismatch_without_changing_result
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
run_audit_stage 회귀 .venv/bin/python -m unittest -v workflow.tests.test_database_images \
  generators.animation.tests.test_walk_packing workflow.tests.test_sheet_versions \
  workflow.tests.test_anchor_history workflow.tests.test_anchor_asset_update workflow.tests.test_registration_delivery \
  workflow.tests.test_battle_renderer_bundle
report_audit_step "완료 실패 단계 $audit_failure_count / $audit_log_path"
exit "$audit_failure_count"
