"""원화 검수용 제한 탐색. 채택한 편집만 다음 단계의 입력으로 넘긴다."""

from . import appearance
from .geometry import parse_binary_model
from .silhouette import optimize_single_silhouette

MAXIMUM_IMPROVEMENT_ROUNDS = 3
MESH_EDIT_STAGE = "mesh"
COLOR_EDIT_STAGE = "material"


def score_candidate_model(candidate_model_bytes, reference_image_bytes):
    candidate_binary_model = parse_binary_model(candidate_model_bytes)
    silhouette_score_data, comparison_view_list, source_mesh_parts = appearance.collect_comparison_views(
        candidate_binary_model, reference_image_bytes
    )
    return (
        candidate_binary_model,
        appearance.summarize_appearance_scores(silhouette_score_data, comparison_view_list),
        comparison_view_list,
        source_mesh_parts,
    )


def accept_improvement_step(previous_score_record, candidate_score_record):
    return (
        candidate_score_record["total"] > previous_score_record["total"]
        and candidate_score_record["components"]["silhouette"]
        >= previous_score_record["components"]["silhouette"]
    )


def improve_appearance_rounds(
    original_model_bytes, reference_image_bytes, selected_part_index, round_count_value
):
    if type(round_count_value) is not int or not 1 <= round_count_value <= MAXIMUM_IMPROVEMENT_ROUNDS:
        raise ValueError("자동 개선은 1~3회로 지정하세요.")
    best_model_bytes = original_model_bytes
    current_binary_model, current_score_data, comparison_view_list, source_mesh_parts = score_candidate_model(
        best_model_bytes, reference_image_bytes
    )
    if type(selected_part_index) is not int or not 0 <= selected_part_index < len(source_mesh_parts):
        raise ValueError("재질을 개선할 부위를 확인하세요.")
    initial_score_data = current_score_data
    improvement_step_list = []
    for iteration_table_index in range(round_count_value):
        previous_round_score = current_score_data["total"]
        for edit_stage_name in (MESH_EDIT_STAGE, COLOR_EDIT_STAGE):
            edit_step_record = dict(
                stage=edit_stage_name,
                round=iteration_table_index + 1,
                accepted=False,
                before=current_score_data["total"],
            )
            improvement_step_list.append(edit_step_record)
            # 변경 중 실패해도 앞서 통과한 후보와 정점 참조를 오염시키지 않는다.
            trial_binary_model = parse_binary_model(best_model_bytes)
            try:
                if edit_stage_name == MESH_EDIT_STAGE:
                    optimize_single_silhouette(trial_binary_model, reference_image_bytes)
                else:
                    trial_mesh_parts = appearance.projection.collect_world_geometry(trial_binary_model)[2]
                    edit_step_record.update(
                        edit=appearance.refine_surface_color(
                            trial_binary_model, trial_mesh_parts, comparison_view_list, selected_part_index
                        )
                    )
            except ValueError as unavailable_edit_error:
                edit_step_record.update(reason=str(unavailable_edit_error))
                continue
            trial_model_bytes = trial_binary_model.serialize_binary_model()
            _, trial_score_data, trial_view_list, _ = score_candidate_model(
                trial_model_bytes, reference_image_bytes
            )
            edit_step_record.update(
                after=trial_score_data["total"], silhouette=trial_score_data["components"]["silhouette"]
            )
            if accept_improvement_step(current_score_data, trial_score_data):
                best_model_bytes, current_score_data, comparison_view_list = (
                    trial_model_bytes,
                    trial_score_data,
                    trial_view_list,
                )
                edit_step_record.update(accepted=True)
        if previous_round_score == current_score_data["total"]:
            break
    if best_model_bytes == original_model_bytes:
        raise ValueError("윤곽을 유지하며 종합 점수가 오르는 후보가 없어 기존 리비전을 유지했습니다.")
    return best_model_bytes, initial_score_data, improvement_step_list
