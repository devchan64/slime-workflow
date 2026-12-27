"""워크플로 공용 계약과 활성 페이지를 기존 회귀 실행기로 검사한다."""
from pathlib import Path
import argparse
import sys

WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKFLOW_ROOT_DIRECTORY))
from workflow.tests.run_music_regression import execute_music_regression

# Hermes가 요청할 수 있는 검증 모듈은 자동 수집 범위와 별도로 관리한다.
HERMES_VERIFICATION_MODULES = tuple('workflow.tests.' + current_module_name for current_module_name in (
    'test_active_generator_contracts',
    'test_generator_separated_navigation_ui', 'test_generator_history_ui_contract', 'test_history_input_media_ui', 'test_minimax_video_history_navigation_ui', 'test_media_retry_route', 'test_minimax_building_candidate',
    'test_audio_navigation_ui', 'test_minimax_h3_ui_contract', 'test_minimax_image_input_restore', 'test_minimax_ref2va_contract',
    'test_hermes_workflow_chain', 'test_hermes_workflow_skills', 'test_hermes_gpu_handoff_store', 'test_hermes_gpu_handoff_controller', 'test_hermes_gpu_handoff_kimodo', 'test_hermes_gpu_handoff_video', 'test_hermes_gpu_handoff_writer', 'test_hermes_resident_worker', 'test_hermes_resident_preload', 'test_hermes_resident_chat_executor',
    'test_dwpose_generation', 'test_video_job_recovery', 'test_kimodo_generation', 'test_kimodo_dwpose', 'test_kimodo_migraphx_build', 'test_kimodo_readiness', 'test_hymotion_retirement',
    'test_content_launch_config', 'test_gateway_existing_process', 'test_gateway_trace', 'test_gateway_watch',
    'test_review_startup', 'test_review_startup_menu', 'test_review_watch', 'test_management_menu_offline',
    'test_regression_runner', 'test_docker_audit', 'test_management_browser_scripts', 'test_landmarks_retirement', 'test_host_memory_guard',
    'test_generation_status_display', 'test_media_result_contract', 'test_generation_estimates',
    'test_generation_cleanup', 'test_queue_generation_telemetry', 'test_generation_history', 'test_gpu_queue_priority',
    'test_gpu_job_queue', 'test_gpu_queue_source_identity', 'test_kimodo_cache_queue_integration', 'test_gpu_memory_history', 'test_gpu_status', 'test_anny_retirement',
    'test_history_summaries', 'test_anchor_history', 'test_anchor_asset_update', 'test_history_preservation', 'test_management_single_port', 'test_management_heartbeat_bridge', 'test_review_server_takeover',
    'test_generation_records_observe', 'test_management_gateway', 'test_management_runtime', 'test_management_launcher', 'test_model_management', 'test_hermes_model_download', 'test_hermes_workspace_snapshot', 'test_hermes_service', 'test_hermes_gateway_restart', 'test_hermes_delegation', 'test_hermes_capture_delegation', 'test_hermes_capture_worker', 'test_hermes_capture_queue', 'test_hermes_capture_status', 'test_hermes_capture_command', 'test_hermes_billboard_operations', 'test_hermes_building_operations', 'test_hermes_keyframe_observer', 'test_hermes_anchor_history_observer', 'test_hermes_effect_observer', 'test_hermes_sprite_observer', 'test_hermes_sprite_operations', 'test_hermes_effect_operations', 'test_hermes_video_operations', 'test_hermes_audio_operations', 'test_hermes_failure_observer', 'test_hermes_writer_operations', 'test_writer_cancel_queue_integration', 'test_hermes_translation_operations', 'test_hermes_city_map_operations', 'test_hermes_field_map_operations', 'test_hermes_model_preparation_store', 'test_hermes_process_cleanup', 'test_hermes_mcp', 'test_hermes_mcp_transport_registry', 'test_hermes_worker', 'test_image_generation', 'test_prompt_translation',
    'test_hermes_source_history_frontend', 'test_hermes_embedded_session_links',
    'test_hermes_map_source_observer', 'test_content_ledger_publication', 'test_content_ledger_sync', 'test_asset_ledger_roundtrip', 'test_pose_transfer_retirement',
    'test_mannequin_generator', 'test_generator_changelog', 'test_three_reference_generation', 'test_mock_validation_retirement', 'test_sprite_sheet_editor', 'test_management_separation',
    'test_effect_editor', 'test_asset_service_http', 'test_building_editor', 'test_building_lifecycle', 'test_database_asset_editor', 'test_database_seed_command', 'test_map_asset_resize', 'test_map_asset_editor', 'test_map_asset_anchors', 'test_city_layout_editor', 'test_map_layout_editor', 'test_map_asset_sources', 'test_map_wall_materials', 'test_map_source_alignment_review', 'test_map_review_lifecycle', 'test_map_review_capture', 'test_review_asset_publication',
    'test_dasheng_audio_sfx', 'test_music_generation', 'test_music_management_audit', 'test_rocm_audio_guards', 'test_demucs_separation', )) + ('generators.writer_agent.tests.test_writer_agent', 'generators.writer_agent.tests.test_writer_api')

# Deployment uses the Codex CLI in CI. Mesh checks use the experiment interpreter.
# Run both simulations from slime-server as documented in references/field-simulation.md.
SEPARATE_MODULES = {
    'skills.shared.slime-game-login-review.scripts.test_field_simulation': 'slime-server',
    'skills.shared.slime-game-login-review.scripts.test_story_simulation': 'slime-server',
    'workflow.tests.test_mcp_deployment': 'codex-ci',
    'workflow.domains.trellis_experiment.test_clean_mesh': 'trellis',
    'workflow.domains.trellis_experiment.test_inspect_repair_mesh': 'trellis',
}


def discover_test_modules():
    roots = ('workflow/tests', 'generators/*/tests', 'tools/*', 'workflow/domains/*')
    return sorted({'.'.join(path.relative_to(WORKFLOW_ROOT_DIRECTORY).with_suffix('').parts)
                   for root in roots for path in WORKFLOW_ROOT_DIRECTORY.glob(root + '/test_*.py')
                   if path.is_file() and not path.is_symlink()})


MANAGEMENT_AUDIT_MODULES = tuple(dict.fromkeys((*HERMES_VERIFICATION_MODULES,
    *(module for module in discover_test_modules() if module not in SEPARATE_MODULES))))

MANAGEMENT_AUDIT_GROUPS = {
    'live-gateway': ('workflow.tests.live_hermes_gateway.LiveGatewayTests',),
    'codex-ci': ('workflow.tests.test_mcp_deployment',),
    'hermes': tuple(current_module_name for current_module_name in MANAGEMENT_AUDIT_MODULES if '.test_hermes_' in current_module_name),
    'gpu': tuple(current_module_name for current_module_name in MANAGEMENT_AUDIT_MODULES if current_module_name.rsplit('.', 1)[-1] in ('test_gpu_job_queue', 'test_gpu_memory_history', 'test_gpu_status', 'test_gpu_queue_priority')),
    'management': tuple(current_module_name for current_module_name in MANAGEMENT_AUDIT_MODULES if current_module_name.rsplit('.', 1)[-1] in ('test_management_gateway', 'test_management_runtime', 'test_management_launcher', 'test_management_single_port', 'test_content_launch_config', 'test_gateway_existing_process', 'test_gateway_trace', 'test_gateway_watch', 'test_review_startup', 'test_review_watch', 'test_management_menu_offline', 'test_regression_runner')),
}


def run_management_audit_cli(audit_argument_values=None):
    current_argument_parser = argparse.ArgumentParser(prog='workflow test', description=__doc__, epilog='예: ./scripts/workflow.sh test --list-group management | ./scripts/workflow.sh test --group management\n전체 검사는 ./scripts/workflow.sh test --all로 Docker 작업을 접수하고, ./scripts/workflow.sh test result RUN_ID로 결과를 조회합니다.', formatter_class=argparse.RawDescriptionHelpFormatter)
    current_scope_group = current_argument_parser.add_mutually_exclusive_group(required=True)
    current_scope_group.add_argument('--module', action='append', metavar='MODULE', help='등록된 테스트 모듈. 여러 모듈은 반복 지정하며 --list-all로 확인합니다.')
    current_scope_group.add_argument('--group', choices=tuple(MANAGEMENT_AUDIT_GROUPS), help='등록된 영역 검사')
    current_scope_group.add_argument('--list-group', choices=tuple(MANAGEMENT_AUDIT_GROUPS), help='실행 없이 영역에 포함된 모듈 표시')
    current_scope_group.add_argument('--list-all', action='store_true', help='실행 없이 등록된 전체 관리 회귀 모듈 표시')
    current_scope_group.add_argument('--all', action='store_true', help='등록된 전체 관리 회귀 모듈 실행 (저장소의 모든 테스트 파일은 아님)')
    current_argument_values = current_argument_parser.parse_args(audit_argument_values)
    if current_argument_values.module:
        for current_module_name in current_argument_values.module:
            if current_module_name not in MANAGEMENT_AUDIT_MODULES:
                current_argument_parser.error(f'등록되지 않은 모듈: {current_module_name}. --list-all로 확인하세요.')
    if current_argument_values.list_all:
        print('\n'.join(MANAGEMENT_AUDIT_MODULES))
        return 0
    if current_argument_values.list_group:
        print('\n'.join(MANAGEMENT_AUDIT_GROUPS[current_argument_values.list_group]))
        return 0
    if current_argument_values.all:
        from workflow.tests.docker_audit import submit
        return submit()
    current_selected_modules = (MANAGEMENT_AUDIT_GROUPS[current_argument_values.group] if current_argument_values.group else tuple(dict.fromkeys(current_argument_values.module)))
    return execute_music_regression(current_selected_modules, 'management-audit')


if __name__ == '__main__':
    raise SystemExit(run_management_audit_cli())
