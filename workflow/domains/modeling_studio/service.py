"""프로젝트 명령. 성공한 rN 폴더만 노출하며 입력과 원본 이력은 덮어쓰지 않는다."""

import base64
import fcntl
import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import numpy as np

from workflow.domains.animationgpt import contract as motion_contract
from workflow.domains.animationgpt.service import execute as execute_animation_command
from . import contract as studio_contract
from . import display_glb, work_review
from . import appearance, camera_fit, face_contour, features, improvement, pose_fit, production
from .animation import bake_studio_animation
from .geometry import parse_binary_model, StudioBinaryModel
from .modeling import create_humanoid_model, edit_studio_model, inspect_model_structure
from .silhouette import evaluate_model_silhouette, optimize_single_silhouette

PROJECT_NAME_PATTERN = re.compile(r"[a-zA-Z0-9가-힣][a-zA-Z0-9가-힣_-]{0,63}")
PROJECT_REVISION_PATTERN = re.compile(r"r([1-9][0-9]*)")
STUDIO_FILE_NAMES = studio_contract.STUDIO_FILE_NAMES
STUDIO_METADATA_FILE = studio_contract.STUDIO_METADATA_FILE
PROJECT_LOCK_FILE = ".write.lock"
MAXIMUM_INPUT_BYTES = 32 * 1024 * 1024
MAXIMUM_TRACK_WINDOW = 360
PROJECT_WARNING_STATUS = "WARN"
PROJECT_REVIEW_STATUS = "REVIEW"
STUDIO_INPUT_FIELDS = {
    studio_contract.APPLY_GEOMETRY: {"sourceHash", "candidateHash", "edits", "requestId"},
    studio_contract.IMPROVE_STUDIO_APPEARANCE: {"part", "rounds"},
    studio_contract.EVALUATE_STUDIO_APPEARANCE: {camera_fit.FIT_CAMERA_FIELD, pose_fit.FIT_POSE_FIELD},
    studio_contract.REFINE_STUDIO_APPEARANCE: {"part"},
    studio_contract.OPTIMIZE_STUDIO_SILHOUETTE: set(),
    studio_contract.CREATE_STUDIO_PROJECT: {"model", "primitive"},
    studio_contract.EDIT_STUDIO_MODEL: {"edit"},
    studio_contract.LINK_STUDIO_MOTION: {"job", "mapping", "fit"},
    studio_contract.EDIT_WEAPON_TRAJECTORY: {"curve", "fit", "clear", "contacts"},
    studio_contract.CHECK_STUDIO_SILHOUETTE: {"reference"},
    studio_contract.RESTORE_STUDIO_REVISION: {"target"},
}


def decode_studio_upload(encoded_file_content):
    decoded_file_content = base64.b64decode(encoded_file_content, validate=True)
    if not 0 < len(decoded_file_content) <= MAXIMUM_INPUT_BYTES:
        raise ValueError("0~32MiB 범위의 비어 있지 않은 파일을 사용하세요.")
    return decoded_file_content


def serialize_studio_json(studio_record_data):
    return json.dumps(studio_record_data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def list_project_revisions(project_root_directory):
    if not project_root_directory.is_dir():
        return []
    return sorted(
        int(storage_entry_path.name[1:])
        for storage_entry_path in project_root_directory.iterdir()
        if PROJECT_REVISION_PATTERN.fullmatch(storage_entry_path.name)
        and storage_entry_path.is_dir()
        and not storage_entry_path.is_symlink()
    )


def require_project_revision(project_root_directory, selected_revision_number):
    if type(selected_revision_number) is not int or selected_revision_number not in list_project_revisions(
        project_root_directory
    ):
        raise ValueError("프로젝트 리비전을 찾을 수 없습니다.")
    return project_root_directory / f"r{selected_revision_number}"


def read_project_manifest(project_revision_directory):
    metadata_file_path = project_revision_directory / STUDIO_METADATA_FILE
    if metadata_file_path.is_symlink():
        raise ValueError("연결된 프로젝트 기록은 읽을 수 없습니다.")
    return json.loads(metadata_file_path.read_bytes())


def read_recorded_file(project_revision_directory, project_manifest_data, file_kind_name):
    if file_kind_name not in project_manifest_data["files"] or file_kind_name not in STUDIO_FILE_NAMES:
        raise ValueError("해당 리비전에 요청한 파일이 없습니다.")
    input_file_path = project_revision_directory / STUDIO_FILE_NAMES[file_kind_name]
    if input_file_path.is_symlink():
        raise ValueError("링크된 파일은 읽을 수 없습니다.")
    input_file_bytes = input_file_path.read_bytes()
    if hashlib.sha256(input_file_bytes).hexdigest() != project_manifest_data["files"][file_kind_name]:
        raise ValueError("저장한 파일의 해시와 일치하지 않습니다.")
    return input_file_bytes


def read_baseline_model(root, revision):
    directory = require_project_revision(root, revision)
    return read_recorded_file(directory, read_project_manifest(directory), studio_contract.MODEL_KIND)


def read_fitted_revision(root, revision):
    directory = require_project_revision(root, revision)
    manifest = read_project_manifest(directory)
    views = manifest.get(camera_fit.CAMERA_REPORT_FIELD, {}).get("views")
    if not views:
        raise ValueError("카메라 정합 결과가 있는 기준 리비전을 지정하세요.")
    return (
        read_recorded_file(directory, manifest, studio_contract.MODEL_KIND),
        read_recorded_file(directory, manifest, production.REFERENCE_KIND),
        views,
    )


def inspect_project_revision(project_root_directory, request_command_name, request_payload_data):
    available_revision_numbers = list_project_revisions(project_root_directory)
    if not available_revision_numbers:
        raise ValueError("프로젝트를 찾을 수 없습니다.")
    revision_directory_path = require_project_revision(
        project_root_directory, request_payload_data.get("revision", available_revision_numbers[-1])
    )
    project_manifest_data = read_project_manifest(revision_directory_path)
    if request_command_name == studio_contract.INSPECT_MOTION:
        from . import motion_review

        kind = request_payload_data.get("kind", studio_contract.MODEL_KIND)
        if kind not in (studio_contract.MODEL_KIND, studio_contract.BAKED_KIND):
            raise ValueError("검수할 GLB 종류를 확인하세요.")
        content = read_recorded_file(revision_directory_path, project_manifest_data, kind)
        report = motion_review.review(parse_binary_model(content), request_payload_data)
        report.update(revision=project_manifest_data["revision"], sourceHash=project_manifest_data["files"][kind])
        return report
    if request_command_name in studio_contract.SURFACE_COMMANDS:
        from . import candidate_batch, depth_contours, surface

        if candidate_batch.FIELD in request_payload_data:
            if request_command_name != studio_contract.PREVIEW_GEOMETRY:
                raise ValueError("일괄 선별은 미리보기 전용입니다.")
            source = candidate_batch.source_for_request(
                project_root_directory, request_payload_data,
                lambda: read_recorded_file(revision_directory_path, project_manifest_data, studio_contract.MODEL_KIND),
            )
            return candidate_batch.screen(source, request_payload_data)

        source = read_recorded_file(revision_directory_path, project_manifest_data, "model")
        result = dict(revision=project_manifest_data["revision"], sourceHash=project_manifest_data["files"]["model"])
        if request_command_name == studio_contract.INSPECT_SURFACE:
            if "part" in request_payload_data or not {production.FIELD, depth_contours.FIELD}.intersection(request_payload_data):
                result.update(surface.inspect(parse_binary_model(source), request_payload_data))
            candidate = source
            previous = project_manifest_data["base"]
        else:
            output, report = surface.preview(source, request_payload_data)
            if "view" in request_payload_data:
                report["view"] = surface.inspect(parse_binary_model(output), request_payload_data["view"])
            result.update(report)
            candidate = output
            previous = project_manifest_data["revision"]
        if production.FIELD in request_payload_data:
            result[production.FIELD] = production.review(
                project_root_directory, candidate, request_payload_data[production.FIELD],
                previous, read_baseline_model, read_fitted_revision,
            )
        from . import frozen_review
        if depth_contours.FIELD in request_payload_data:
            result[depth_contours.FIELD] = depth_contours.inspect(
                project_root_directory, candidate, request_payload_data[depth_contours.FIELD], read_baseline_model
            )

        if frozen_review.FIELD in request_payload_data:
            result[frozen_review.FIELD] = frozen_review.inspect(
                project_root_directory, candidate, request_payload_data[frozen_review.FIELD], read_baseline_model
            )
        return result
    if request_command_name == studio_contract.READ_STUDIO_REVISION:
        result = dict(**project_manifest_data, revisions=available_revision_numbers)
        if reviews := work_review.catalog(project_root_directory):
            result["workReviews"] = reviews
        return result
    if request_command_name == studio_contract.READ_STUDIO_FILE:
        if work_review.FIELD in request_payload_data:
            return work_review.load(project_root_directory, request_payload_data[work_review.FIELD])
        file_kind_name = request_payload_data["kind"]
        input_file_bytes = read_recorded_file(revision_directory_path, project_manifest_data, file_kind_name)
        if file_kind_name == studio_contract.MODEL_KIND and request_payload_data.get(display_glb.DISPLAY) is True:
            compact = display_glb.compact(input_file_bytes)
            return dict(data=base64.b64encode(compact).decode(),
                        sha256=hashlib.sha256(compact).hexdigest(),
                        sourceHash=project_manifest_data["files"][file_kind_name])
        return dict(
            data=base64.b64encode(input_file_bytes).decode(),
            sha256=project_manifest_data["files"][file_kind_name],
        )
    motion_track_data = json.loads(read_recorded_file(revision_directory_path, project_manifest_data, "tracks"))
    first_frame_number = request_payload_data.get("start", 1)
    last_frame_number = request_payload_data.get(
        "end", min(len(motion_track_data["source"]), MAXIMUM_TRACK_WINDOW)
    )
    if (
        not 1 <= first_frame_number <= last_frame_number <= len(motion_track_data["source"])
        or last_frame_number - first_frame_number >= MAXIMUM_TRACK_WINDOW
    ):
        raise ValueError("한 번에 1~360프레임을 지정하세요.")
    selected_frame_slice = slice(first_frame_number - 1, last_frame_number)
    return dict(
        start=first_frame_number,
        end=last_frame_number,
        frames=[
            dict(
                frame=source_frame_index + 1,
                sourceWrists=motion_track_data["source"][source_frame_index][20:22],
                uncertain=source_frame_index + 1 in motion_track_data["uncertain"],
                reach=motion_track_data["reach"][source_frame_index],
                **{
                    track_stage_name: {
                        track_field_name: track_field_values[source_frame_index]
                        for track_field_name, track_field_values in motion_track_data[track_stage_name].items()
                    }
                    for track_stage_name in ("auto", "final")
                },
            )
            for source_frame_index in range(len(motion_track_data["source"]))[selected_frame_slice]
        ],
    )


def prepare_project_inputs(
    request_command_name, request_payload_data, previous_manifest_data, revision_file_bytes
):
    project_input_record = dict(
        contacts=previous_manifest_data.get("contacts", {}),
        evaluateAppearance=previous_manifest_data.get("evaluateAppearance", False),
        job=previous_manifest_data.get("job"),
        mapping=previous_manifest_data.get("mapping", {}),
        fit=previous_manifest_data.get("fit", True),
        curves=previous_manifest_data.get("curves", []),
    )
    if request_command_name == studio_contract.CREATE_STUDIO_PROJECT:
        if "model" in request_payload_data and "primitive" in request_payload_data:
            raise ValueError("불러올 GLB 또는 첫 도형 중 하나를 지정하세요.")
        if "model" in request_payload_data:
            revision_file_bytes["model"] = decode_studio_upload(request_payload_data["model"])
        elif "primitive" in request_payload_data:
            new_studio_model = StudioBinaryModel()
            edit_studio_model(new_studio_model, request_payload_data["primitive"])
            revision_file_bytes["model"] = new_studio_model.serialize_binary_model()
        else:
            revision_file_bytes["model"] = create_humanoid_model().serialize_binary_model()
    elif request_command_name == studio_contract.IMPROVE_STUDIO_APPEARANCE:
        if "reference" not in revision_file_bytes:
            raise ValueError("먼저 원화를 연결하세요.")
        revision_file_bytes["model"], initial_score_data, improvement_step_list = (
            improvement.improve_appearance_rounds(
                revision_file_bytes["model"],
                revision_file_bytes["reference"],
                request_payload_data["part"],
                request_payload_data.get("rounds", 2),
            )
        )
        project_input_record.update(
            evaluateAppearance=True, beforeAppearance=initial_score_data, improvements=improvement_step_list
        )
    elif request_command_name in (
        studio_contract.EVALUATE_STUDIO_APPEARANCE,
        studio_contract.REFINE_STUDIO_APPEARANCE,
    ):
        if "reference" not in revision_file_bytes:
            raise ValueError("먼저 8방향 원화를 연결하세요.")
        project_input_record.update(evaluateAppearance=True)
        fit_camera_requested = request_payload_data.get(camera_fit.FIT_CAMERA_FIELD, False)
        if type(fit_camera_requested) is not bool:
            raise ValueError("카메라 정합 여부는 참 또는 거짓으로 지정하세요.")
        fit_pose_requested = request_payload_data.get(pose_fit.FIT_POSE_FIELD, False)
        if type(fit_pose_requested) is not bool:
            raise ValueError("자세 정합 여부는 참 또는 거짓으로 지정하세요.")
        if fit_pose_requested:
            project_input_record.update(fitPose=True)
        if fit_camera_requested or fit_pose_requested:
            project_input_record.update(fitCamera=True)
        if request_command_name == studio_contract.REFINE_STUDIO_APPEARANCE:
            current_studio_model = parse_binary_model(revision_file_bytes["model"])
            silhouette_score_data, comparison_view_list, source_mesh_parts = (
                appearance.collect_comparison_views(current_studio_model, revision_file_bytes["reference"])
            )
            project_input_record.update(
                beforeAppearance=appearance.summarize_appearance_scores(
                    silhouette_score_data, comparison_view_list
                )
            )
            project_input_record.update(
                surfaceEdit=appearance.refine_surface_color(
                    current_studio_model, source_mesh_parts, comparison_view_list, request_payload_data["part"]
                )
            )
            revision_file_bytes["model"] = current_studio_model.serialize_binary_model()
    elif request_command_name == studio_contract.APPLY_GEOMETRY:
        from . import surface

        output, report = surface.preview(revision_file_bytes["model"], request_payload_data)
        if report["partContacts"]["newPenetrations"]:
            raise ValueError("새 부품 간 관통이 있습니다. 미리보기에서 부품 쌍을 확인하세요.")
        if not report["safeToApply"]:
            raise ValueError("수정한 부위에 자기 교차가 남아 있습니다. 미리보기의 면 번호를 확인하세요.")
        if report["candidateHash"] != request_payload_data["candidateHash"]:
            raise ValueError("미리보기 해시가 다릅니다.")
        revision_file_bytes["model"] = output
        project_input_record["surfaceEdit"] = report
    elif request_command_name == studio_contract.EDIT_STUDIO_MODEL:
        current_studio_model = parse_binary_model(revision_file_bytes["model"])
        edit_studio_model(current_studio_model, request_payload_data["edit"])
        revision_file_bytes["model"] = current_studio_model.serialize_binary_model()
    elif request_command_name == studio_contract.OPTIMIZE_STUDIO_SILHOUETTE:
        if "reference" not in revision_file_bytes:
            raise ValueError("먼저 8방향 원화 대조를 실행하세요.")
        current_studio_model = parse_binary_model(revision_file_bytes["model"])
        project_input_record["beforeOptimization"] = optimize_single_silhouette(
            current_studio_model, revision_file_bytes["reference"]
        )
        revision_file_bytes["model"] = current_studio_model.serialize_binary_model()
    elif request_command_name == studio_contract.CHECK_STUDIO_SILHOUETTE:
        revision_file_bytes["reference"] = decode_studio_upload(request_payload_data["reference"])
    elif request_command_name == studio_contract.LINK_STUDIO_MOTION:
        motion_job_identifier = request_payload_data["job"]
        motion_preview_record = execute_animation_command(
            motion_contract.PREVIEW, dict(id=motion_job_identifier)
        )
        if motion_preview_record["fps"] != studio_contract.SOURCE_FRAME_RATE:
            raise ValueError("AnimationGPT의 원본 20fps 이력을 선택하세요.")
        source_motion_buffer = BytesIO()
        np.save(
            source_motion_buffer, np.asarray(motion_preview_record["joints"], dtype="<f4"), allow_pickle=False
        )
        revision_file_bytes["motion"] = source_motion_buffer.getvalue()
        project_input_record.update(
            job=motion_job_identifier, mapping=request_payload_data.get("mapping", {}), curves=[]
        )
    elif request_command_name == studio_contract.EDIT_WEAPON_TRAJECTORY:
        if "motion" not in revision_file_bytes:
            raise ValueError("AnimationGPT 작업을 먼저 연결하세요.")
        if "contacts" in request_payload_data:
            project_input_record["contacts"] = request_payload_data["contacts"]
        if not any(
            request_field_name in request_payload_data for request_field_name in ("curve", "fit", "contacts")
        ) and not request_payload_data.get("clear"):
            raise ValueError("수정할 궤적이나 보정 설정을 지정하세요.")
        if request_payload_data.get("clear"):
            project_input_record["curves"] = []
        if "curve" in request_payload_data:
            project_input_record["curves"].append(request_payload_data["curve"])
    if "fit" in request_payload_data:
        if type(request_payload_data["fit"]) is not bool:
            raise ValueError("도달 범위 보정은 참 또는 거짓으로 지정하세요.")
        project_input_record["fit"] = request_payload_data["fit"]
    return project_input_record


def calculate_project_outputs(project_input_record, revision_file_bytes):
    current_studio_model = parse_binary_model(revision_file_bytes["model"])
    project_input_record.update(structure=inspect_model_structure(current_studio_model))
    if "reference" in revision_file_bytes:
        silhouette_test_data, revision_file_bytes["mask"] = evaluate_model_silhouette(
            current_studio_model, revision_file_bytes["reference"]
        )
        if silhouette_test_data["mean"] <= project_input_record.get("beforeOptimization", -1):
            raise ValueError("저장 직전 재측정에서 개선되지 않아 기존 리비전을 유지했습니다.")
        project_input_record.update(silhouette=silhouette_test_data)
        if project_input_record["evaluateAppearance"]:
            surface_depth_views = []
            _, comparison_view_list, source_mesh_parts = appearance.collect_comparison_views(
                current_studio_model, revision_file_bytes["reference"], depth_view_list=surface_depth_views
            )
            current_score_data = appearance.summarize_appearance_scores(
                silhouette_test_data, comparison_view_list
            )
            previous_score_data = project_input_record.get("beforeAppearance")
            if previous_score_data and (
                current_score_data["total"] <= previous_score_data["total"]
                or current_score_data["components"]["silhouette"]
                < previous_score_data["components"]["silhouette"]
            ):
                raise ValueError("종합 점수가 개선되지 않거나 윤곽이 악화돼 기존 리비전을 유지했습니다.")
            project_input_record.update(
                appearance=current_score_data,
                appearanceParts=[
                    current_studio_model.document["materials"][mesh_part_record["material"]].get(
                        "name", str(mesh_part_index)
                    )
                    for mesh_part_index, (mesh_part_record, _, _) in enumerate(source_mesh_parts)
                ],
            )
            project_input_record["features"], revision_file_bytes["heatmap"] = features.compare_feature_views(
                comparison_view_list
            )
            project_input_record["features"].update(
                contours=face_contour.evaluate_face_contours(
                    comparison_view_list, surface_depth_views[0], revision_file_bytes["reference"],
                    project_input_record["appearanceParts"], project_input_record["features"]["face"],
                )
            )
            revision_file_bytes["comparison"] = appearance.create_comparison_sheet(comparison_view_list)
            if project_input_record.get(camera_fit.FIT_CAMERA_FIELD):
                face_material_index = None
                if project_input_record["features"]["contours"] is not None:
                    face_material_index = face_contour.find_garam_face_index(project_input_record["appearanceParts"])
                camera_fit_report, fitted_comparison_views = camera_fit.evaluate_camera_alignment(
                    current_studio_model, comparison_view_list, face_material_index
                )
                project_input_record[camera_fit.CAMERA_REPORT_FIELD] = camera_fit_report
                revision_file_bytes[camera_fit.CAMERA_SHEET_FIELD] = appearance.create_comparison_sheet(fitted_comparison_views)
                if project_input_record.get(pose_fit.FIT_POSE_FIELD):
                    pose_fit_report, pose_comparison_views = pose_fit.evaluate_pose_alignment(
                        current_studio_model, comparison_view_list, camera_fit_report,
                        fitted_comparison_views, face_material_index
                    )
                    project_input_record[pose_fit.POSE_REPORT_FIELD] = pose_fit_report
                    revision_file_bytes[pose_fit.POSE_SHEET_FIELD] = appearance.create_comparison_sheet(pose_comparison_views)
    if "motion" in revision_file_bytes:
        raw_joint_positions = np.load(BytesIO(revision_file_bytes["motion"]), allow_pickle=False).astype(float)
        motion_track_data, motion_review_data = bake_studio_animation(
            current_studio_model,
            raw_joint_positions,
            project_input_record["curves"],
            project_input_record["mapping"],
            project_input_record["fit"],
            project_input_record.get("contacts", {}),
        )
        project_input_record.update(metrics=motion_review_data)
        revision_file_bytes.update(
            tracks=serialize_studio_json(motion_track_data), baked=current_studio_model.serialize_binary_model()
        )
    quality_warning_list = []
    if "silhouette" in project_input_record and not project_input_record["silhouette"]["passed"]:
        quality_warning_list.append(f"8방향 실루엣 평균이 {project_input_record['silhouette']['target']:.0%} 미만입니다.")
    if "metrics" in project_input_record:
        for warning_field_name, warning_display_label in [
            ("collisionFrames", "검날 중심선 교차"),
            ("slipFrames", "발 미끄러짐 의심"),
            ("wristFrames", "손목 꺾임 주의"),
        ]:
            if motion_review_data[warning_field_name]:
                quality_warning_list.append(
                    f"{warning_display_label} {len(motion_review_data[warning_field_name])}프레임"
                )
        if motion_review_data["final"]["both"] < motion_review_data["frames"]:
            quality_warning_list.append("양손 파지점 오차가 1cm를 넘는 프레임이 있습니다.")
    project_input_record.update(
        quality_warnings=quality_warning_list,
        quality=PROJECT_WARNING_STATUS if quality_warning_list else PROJECT_REVIEW_STATUS,
    )
    revision_file_bytes["report"] = serialize_studio_json(project_input_record)


def save_project_revision(project_root_directory, request_command_name, request_payload_data):
    """파일은 임시 하위 폴더에 완성하고 같은 파일 시스템에서 이름을 바꿔 한 번에 공개한다."""
    allowed_payload_fields = STUDIO_INPUT_FIELDS[request_command_name] | {"project", "base"}
    if set(request_payload_data) - allowed_payload_fields:
        raise ValueError("알 수 없는 스튜디오 입력 항목입니다.")
    project_root_directory.mkdir(parents=True, exist_ok=True)
    with (project_root_directory / PROJECT_LOCK_FILE).open("a") as revision_lock_file:
        fcntl.flock(revision_lock_file, fcntl.LOCK_EX)
        existing_revision_numbers = list_project_revisions(project_root_directory)
        current_revision_number = max(existing_revision_numbers, default=0)
        if request_command_name == studio_contract.APPLY_GEOMETRY:
            request_id = request_payload_data["requestId"]
            if not isinstance(request_id, str) or not PROJECT_NAME_PATTERN.fullmatch(request_id):
                raise ValueError("요청 ID 형식을 확인하세요.")
            for number in reversed(existing_revision_numbers):
                saved = read_project_manifest(require_project_revision(project_root_directory, number))
                if saved.get("request", {}).get("requestId") == request_id:
                    if saved["request"] != request_payload_data:
                        raise ValueError("이미 다른 작업에 사용한 요청 ID입니다.")
                    return revision_result(saved)
        creating_new_project = request_command_name == studio_contract.CREATE_STUDIO_PROJECT
        expected_revision_number = 0 if creating_new_project else request_payload_data["base"]
        if (
            type(expected_revision_number) is not int
            or current_revision_number != expected_revision_number
            or (not creating_new_project and not current_revision_number)
        ):
            raise ValueError(f"기준 리비전이 다릅니다. 최신 r{current_revision_number}을 확인하세요.")
        revision_file_bytes, previous_manifest_data = {}, {}
        if current_revision_number:
            source_revision_number = (
                request_payload_data["target"]
                if request_command_name == studio_contract.RESTORE_STUDIO_REVISION
                else current_revision_number
            )
            source_revision_directory = require_project_revision(project_root_directory, source_revision_number)
            previous_manifest_data = read_project_manifest(source_revision_directory)
            for file_kind_name in ("model", "motion", "reference"):
                if file_kind_name in previous_manifest_data["files"]:
                    revision_file_bytes[file_kind_name] = read_recorded_file(
                        source_revision_directory, previous_manifest_data, file_kind_name
                    )
        project_input_record = prepare_project_inputs(
            request_command_name, request_payload_data, previous_manifest_data, revision_file_bytes
        )
        project_input_record.update(
            project=project_root_directory.name,
            revision=current_revision_number + 1,
            base=current_revision_number,
            command=request_command_name,
            created=datetime.now(timezone.utc).isoformat(),
            request={
                record_field_name: record_field_value
                for record_field_name, record_field_value in request_payload_data.items()
                if record_field_name not in ("model", "reference")
            },
            sourceHashes=previous_manifest_data.get("files", {}),
        )
        calculate_project_outputs(project_input_record, revision_file_bytes)
        project_input_record["files"] = {
            record_field_name: hashlib.sha256(record_field_value).hexdigest()
            for record_field_name, record_field_value in revision_file_bytes.items()
        }
        pending_revision_directory = Path(tempfile.mkdtemp(dir=project_root_directory))
        try:
            for file_kind_name, output_file_bytes in revision_file_bytes.items():
                (pending_revision_directory / STUDIO_FILE_NAMES[file_kind_name]).write_bytes(output_file_bytes)
            (pending_revision_directory / STUDIO_METADATA_FILE).write_bytes(
                serialize_studio_json(project_input_record)
            )
            os.rename(pending_revision_directory, project_root_directory / f"r{current_revision_number + 1}")
        finally:
            if pending_revision_directory.exists():
                shutil.rmtree(pending_revision_directory)
        return revision_result(project_input_record)


def revision_result(record):
    """동일 요청 재시도 시 처음 저장한 결과를 반환한다."""
    return {key: record.get(key) for key in (
        "project", "revision", "files", "metrics", "silhouette", "improvements",
        "appearance", "beforeAppearance", "surfaceEdit",
    )}


def studio_capabilities():
    """현재 게이트웨이가 제공하는 제작 단계와 표정 검사 옵션을 프로젝트 조회 없이 반환한다."""
    from . import face_motion_review as motion, replay_review as replay
    from . import profile_recipe, production_stages, side_profile, garam_jaw

    return dict(
        productionStages=production_stages.production_stages(),
        profileStages=profile_recipe.capabilities(),
        replayStages=[
            dict(stage=stage, label=label, requiresReview=stage in replay.REVIEW_STAGES)
            for stage, (_, label) in replay.RECIPES.items()
        ],
        faceInspection=dict(
            sideProfile=side_profile.capabilities(),
            jawReplay=dict(stage=garam_jaw.STAGE, source=garam_jaw.SOURCE, angles=garam_jaw.OPEN_DEGREES),
            maxWorkers=motion.MAX_WORKERS,
            parallelSegments=list(motion.PARALLEL_SEGMENTS),
            requiresFullHeadForParallel=True,
        ),
    )


def execute_studio_command(request_command_name, request_payload_data):
    project_storage_root = studio_contract.STUDIO_PROJECT_ROOT
    try:
        if request_command_name == studio_contract.LIST_STUDIO_PROJECTS:
            if request_payload_data.get(studio_contract.COMMANDS_ONLY) is True:
                response = dict(commands=studio_contract.STUDIO_COMMAND_NAMES)
                if request_payload_data.get(studio_contract.INCLUDE_CAPABILITIES) is True:
                    response.update(studio_capabilities())
                return response
            if not project_storage_root.exists():
                return dict(projects=[])
            return dict(
                projects=[
                    dict(project=storage_entry_path.name, revision=max(revision_number_list))
                    for storage_entry_path in sorted(project_storage_root.iterdir())
                    if not storage_entry_path.is_symlink()
                    and PROJECT_NAME_PATTERN.fullmatch(storage_entry_path.name)
                    and (revision_number_list := list_project_revisions(storage_entry_path))
                ]
            )
        project_name_value = request_payload_data["project"]
        if not isinstance(project_name_value, str) or not PROJECT_NAME_PATTERN.fullmatch(project_name_value):
            raise ValueError("프로젝트 이름은 한글·영문·숫자·밑줄·붙임표 1~64자입니다.")
        project_root_directory = project_storage_root / project_name_value
        if project_root_directory.is_symlink():
            raise ValueError("연결된 외부 프로젝트는 지원하지 않습니다.")
        if request_command_name == studio_contract.COMPARE_REVIEW_SURFACE:
            from . import review_surface

            return review_surface.run(project_root_directory, request_payload_data)
        if request_command_name in (studio_contract.COMPARE_CONTOUR_SHAPE, studio_contract.PREVIEW_PATH_HEIGHT, studio_contract.PREVIEW_LEVEL):
            from . import contour_shape

            if not list_project_revisions(project_root_directory):
                raise ValueError("프로젝트를 찾을 수 없습니다.")
            if request_command_name == studio_contract.PREVIEW_LEVEL:
                return contour_shape.preview_level(project_root_directory, request_payload_data)
            if request_command_name == studio_contract.PREVIEW_PATH_HEIGHT:
                return contour_shape.preview(project_root_directory, request_payload_data)
            return contour_shape.run(project_root_directory, request_payload_data)
        if request_command_name == studio_contract.INSPECT_SECTION_STACK:
            from scripts import head_section_stack

            return head_section_stack.run(project_root_directory, request_payload_data)
        if request_command_name == studio_contract.FIT_HEAD_SECTIONS:
            from scripts import head_section_fit

            return head_section_fit.run(project_root_directory, request_payload_data)
        if request_command_name == studio_contract.FIT_HEAD_PANELS:
            from scripts import head_panel_sweep

            return head_panel_sweep.run(project_root_directory, request_payload_data)
        if request_command_name == studio_contract.MAP_CONTOURS:
            from . import ear_warp_review

            if not list_project_revisions(project_root_directory):
                raise ValueError("프로젝트를 찾을 수 없습니다.")
            return ear_warp_review.run(project_root_directory, request_payload_data)
        if request_command_name == studio_contract.CUT_EARS:
            from . import ear_cut

            if not list_project_revisions(project_root_directory):
                raise ValueError("프로젝트를 찾을 수 없습니다.")
            return ear_cut.run(project_root_directory, request_payload_data)
        if request_command_name == studio_contract.INSPECT_FACE:
            from . import face_motion_review, side_profile

            if not list_project_revisions(project_root_directory):
                raise ValueError("프로젝트를 찾을 수 없습니다.")
            if side_profile.FIELD in request_payload_data:
                return side_profile.run(project_root_directory, request_payload_data)
            return face_motion_review.run(project_root_directory, request_payload_data)
        if request_command_name == studio_contract.REPLAY_HEAD:
            from . import replay_review

            if not list_project_revisions(project_root_directory):
                raise ValueError("프로젝트를 찾을 수 없습니다.")
            return replay_review.run(project_root_directory, request_payload_data)
        if request_command_name in STUDIO_INPUT_FIELDS:
            return save_project_revision(project_root_directory, request_command_name, request_payload_data)
        if request_command_name in studio_contract.STUDIO_COMMAND_NAMES:
            return inspect_project_revision(project_root_directory, request_command_name, request_payload_data)
        raise ValueError("알 수 없는 스튜디오 명령입니다.")
    except (
        IndexError,
        KeyError,
        TypeError,
        AttributeError,
        struct.error,
        OverflowError,
        np.linalg.LinAlgError,
    ) as input_validation_error:
        raise ValueError(
            f"모델 구조와 필수 입력을 확인하세요. {input_validation_error}"
        ) from input_validation_error
