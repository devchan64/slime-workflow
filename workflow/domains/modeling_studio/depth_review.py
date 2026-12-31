"""원화 AI 상대 깊이와 단일 메시의 투영 깊이를 같은 좌표에서 검수한다."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.stats import spearmanr

from . import appearance, features, geometry, modeling
from .reference_depth import (
    DEPTH_ARCHIVE_NAME,
    DEPTH_MANIFEST_NAME,
    HEAD_PIXEL_REGION,
    MODEL_FILE_NAME,
    REFERENCE_FILE_NAME,
)

SCULPT_OPERATION_NAME = modeling.MODEL_EDIT_OPERATIONS["sculpt"]
EDIT_OPTION_NAME = "--edits"
HEAD_VIEW_SLICES = (slice(None), *HEAD_PIXEL_REGION)
JAW_VIEW_INDICES = (0, 1, 2, 6, 7)
JAW_PIXEL_REGION = (slice(104, 124), slice(32, 129))
DEPTH_PREVIEW_NAME = "head-depth.png"
FULL_PREVIEW_NAME = "body-depth.png"


def normalize_depth_preview(depth_pixel_values, foreground_pixel_mask):
    valid_pixel_mask = foreground_pixel_mask & np.isfinite(depth_pixel_values)
    if not valid_pixel_mask.any():
        raise ValueError("깊이 맵에 전경이 없습니다.")
    lower_depth_limit, upper_depth_limit = np.percentile(depth_pixel_values[valid_pixel_mask], [1, 99])
    if upper_depth_limit <= lower_depth_limit:
        raise ValueError("전경의 깊이 범위가 비었습니다.")
    preview_pixel_values = np.zeros_like(depth_pixel_values, dtype=np.uint8)
    relative_depth_values = (depth_pixel_values[valid_pixel_mask] - lower_depth_limit) / (
        upper_depth_limit - lower_depth_limit
    )
    preview_pixel_values[valid_pixel_mask] = 20 + np.rint(235 * np.clip(relative_depth_values, 0, 1)).astype(
        np.uint8
    )
    return cv2.cvtColor(preview_pixel_values, cv2.COLOR_GRAY2RGB)


def render_depth_previews(archive_directory_path):
    with np.load(archive_directory_path / DEPTH_ARCHIVE_NAME) as depth_archive_data:
        reference_color_views = depth_archive_data["reference"]
        reference_mask_views = depth_archive_data["mask"]
        body_depth_views = depth_archive_data["full"]
        head_depth_views = depth_archive_data["head"]
        mesh_depth_views = depth_archive_data["mesh"]

    def render_depth_strip(depth_view_values, foreground_view_masks):
        return np.hstack(
            [
                normalize_depth_preview(depth_pixel_values, foreground_pixel_mask)
                for depth_pixel_values, foreground_pixel_mask in zip(
                    depth_view_values, foreground_view_masks, strict=True
                )
            ]
        )

    head_mask_views = reference_mask_views[HEAD_VIEW_SLICES]
    head_comparison_sheet = np.vstack(
        [
            np.hstack(reference_color_views[HEAD_VIEW_SLICES]),
            render_depth_strip(body_depth_views[HEAD_VIEW_SLICES], head_mask_views),
            render_depth_strip(head_depth_views, head_mask_views),
            render_depth_strip(
                mesh_depth_views[HEAD_VIEW_SLICES],
                np.isfinite(mesh_depth_views[HEAD_VIEW_SLICES]),
            ),
        ]
    )
    Image.fromarray(head_comparison_sheet).save(archive_directory_path / DEPTH_PREVIEW_NAME)
    body_depth_strip = render_depth_strip(body_depth_views, reference_mask_views)
    Image.fromarray(np.vstack(np.hsplit(body_depth_strip, 2))).save(
        archive_directory_path / FULL_PREVIEW_NAME
    )


def compare_depth_ranks(reference_depth_map, mesh_depth_map, shared_pixel_mask):
    # 1픽셀 경계의 배경 혼입은 별도 실루엣 지표에서 다룬다.
    interior_pixel_mask = cv2.erode(shared_pixel_mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(
        bool
    )
    if interior_pixel_mask.sum() < 32:
        return None
    reference_depth_values = reference_depth_map[interior_pixel_mask]
    mesh_depth_values = mesh_depth_map[interior_pixel_mask]
    if not np.isfinite(reference_depth_values).all() or not np.isfinite(mesh_depth_values).all():
        raise ValueError("비교 영역에 비유한 깊이 값이 있습니다.")
    if not np.ptp(reference_depth_values) or not np.ptp(mesh_depth_values):
        return None
    return float(spearmanr(reference_depth_values, mesh_depth_values).statistic)


def evaluate_depth_candidate(studio_binary_model, reference_input_bytes, reference_depth_data):
    mesh_depth_views = []
    silhouette_score_data, comparison_view_list, _ = appearance.collect_comparison_views(
        studio_binary_model, reference_input_bytes, depth_view_list=mesh_depth_views
    )
    if not np.array_equal(
        reference_depth_data["reference"],
        [view_record[0] for view_record in comparison_view_list],
    ):
        raise ValueError("원화 정렬이 달라졌습니다. 기준 정렬을 확인하세요.")
    feature_score_data, _ = features.compare_feature_views(comparison_view_list)
    appearance_score_data = appearance.summarize_appearance_scores(
        silhouette_score_data, comparison_view_list
    )
    jaw_error_counts = []
    head_rank_scores = []
    full_rank_scores = []
    for view_table_index in JAW_VIEW_INDICES:
        _, _, reference_pixel_mask, model_pixel_mask, _ = comparison_view_list[view_table_index]
        mesh_depth_map = mesh_depth_views[view_table_index][HEAD_PIXEL_REGION]
        shared_pixel_mask = reference_pixel_mask[HEAD_PIXEL_REGION] & np.isfinite(mesh_depth_map)
        jaw_error_counts.append(
            int((reference_pixel_mask ^ model_pixel_mask)[HEAD_PIXEL_REGION][JAW_PIXEL_REGION].sum())
        )
        for depth_pixel_values, rank_score_list in (
            (
                reference_depth_data["full"][view_table_index][HEAD_PIXEL_REGION],
                full_rank_scores,
            ),
            (reference_depth_data["head"][view_table_index], head_rank_scores),
        ):
            rank_score_list.append(
                compare_depth_ranks(
                    depth_pixel_values[JAW_PIXEL_REGION],
                    mesh_depth_map[JAW_PIXEL_REGION],
                    shared_pixel_mask[JAW_PIXEL_REGION],
                )
            )
    return {
        "components": appearance_score_data["components"],
        "total": appearance_score_data["total"],
        "chin": feature_score_data["face"]["chin"]["offset"],
        "jaw": jaw_error_counts,
        "full": full_rank_scores,
        "head": head_rank_scores,
    }


def review_depth_revisions(archive_directory_path, revision_directory_list, sculpt_edit_list=()):
    """각 후보는 같은 원본에서 시작한다. 프로젝트 쓰기는 MCP의 리비전 검사에 맡긴다."""
    depth_run_record = json.loads((archive_directory_path / DEPTH_MANIFEST_NAME).read_text())
    with np.load(archive_directory_path / DEPTH_ARCHIVE_NAME) as depth_archive_data:
        reference_depth_data = dict(depth_archive_data)
    for revision_directory_path in revision_directory_list:
        reference_input_bytes = (revision_directory_path / REFERENCE_FILE_NAME).read_bytes()
        if hashlib.sha256(reference_input_bytes).hexdigest() != depth_run_record["reference"]:
            raise ValueError("원화 해시가 다릅니다.")
        model_input_bytes = (revision_directory_path / MODEL_FILE_NAME).read_bytes()
        for candidate_table_index, sculpt_edit_record in enumerate([None, *sculpt_edit_list]):
            studio_binary_model = geometry.parse_binary_model(model_input_bytes)
            if candidate_table_index:
                if (
                    not isinstance(sculpt_edit_record, dict)
                    or sculpt_edit_record.get("operation") != SCULPT_OPERATION_NAME
                ):
                    raise ValueError("조형 후보만 비교할 수 있습니다.")
                modeling.edit_studio_model(studio_binary_model, sculpt_edit_record)
            review_score_record = evaluate_depth_candidate(
                studio_binary_model, reference_input_bytes, reference_depth_data
            )
            print(
                json.dumps(
                    dict(
                        revision=revision_directory_path.name,
                        candidate=candidate_table_index,
                        edit=sculpt_edit_record,
                        **review_score_record,
                    ),
                    allow_nan=False,
                ),
                flush=True,
            )


if __name__ == "__main__":
    review_argument_parser = argparse.ArgumentParser(description=__doc__)
    review_argument_parser.add_argument("archive", type=Path)
    review_argument_parser.add_argument("revisions", type=Path, nargs="*")
    review_argument_parser.add_argument(EDIT_OPTION_NAME, type=Path)
    review_command_arguments = review_argument_parser.parse_args()
    sculpt_edit_list = []
    if review_command_arguments.edits:
        sculpt_edit_list = json.loads(review_command_arguments.edits.read_text())
        if not isinstance(sculpt_edit_list, list) or not review_command_arguments.revisions:
            review_argument_parser.error("비교할 기준 리비전과 조형 후보 배열을 지정하세요.")
    render_depth_previews(review_command_arguments.archive)
    review_depth_revisions(
        review_command_arguments.archive,
        review_command_arguments.revisions,
        sculpt_edit_list,
    )
