"""같은 장면에 몸체·자동·최종 클립을 추가한다. 가져온 클립을 덮어쓰지 않는다."""

from . import contact
import numpy as np
from scipy.spatial.transform import Rotation
from .contract import SOURCE_FRAME_RATE, STUDIO_CLIP_NAMES
from .geometry import (
    GLB_QUATERNION_FORMAT,
    GLB_SCALAR_FORMAT,
    GLB_VECTOR_FORMAT,
    NODE_POSITION_FIELD,
    NODE_ROTATION_FIELD,
)
from .rigging import (
    resolve_rig_nodes,
    retarget_body_track,
    measure_grip_layout,
    fit_weapon_reach,
    solve_both_arms,
    transform_vector_batch,
    FOOT_JOINT_INDICES,
)
from .validation import calculate_motion_warnings, inspect_blade_collisions
from .trajectory import predict_weapon_track, apply_curve_interval, adjacent_axis_angles

MAXIMUM_MOTION_FRAMES = 1200
GRIP_TOLERANCE_METRES = 0.01


def continuous_quaternion_values(world_rotation_track):
    raw_rotation_values = Rotation.from_matrix(world_rotation_track).as_quat()
    step_dot_products = (raw_rotation_values[1:] * raw_rotation_values[:-1]).sum(1)
    raw_rotation_values[1:] *= np.cumprod(np.where(step_dot_products < 0, -1.0, 1.0))[:, None]
    return raw_rotation_values


def append_animation_clip(
    studio_binary_model, clip_display_name, local_position_array, local_rotation_array, target_node_indices
):
    time_accessor_index = studio_binary_model.append_accessor_values(
        np.arange(len(local_position_array)) / SOURCE_FRAME_RATE, GLB_SCALAR_FORMAT, include_value_bounds=True
    )
    animation_clip_record = dict(name=clip_display_name, channels=[], samplers=[])
    for target_node_index in sorted(set(target_node_indices)):
        for path_field_name, output_key_values, element_format_name in (
            (NODE_POSITION_FIELD, local_position_array[:, target_node_index], GLB_VECTOR_FORMAT),
            (
                NODE_ROTATION_FIELD,
                continuous_quaternion_values(local_rotation_array[:, target_node_index]),
                GLB_QUATERNION_FORMAT,
            ),
        ):
            key_output_index = studio_binary_model.append_accessor_values(
                output_key_values, element_format_name
            )
            target_node_record = dict(node=target_node_index, path=path_field_name)
            animation_clip_record["channels"].append(
                dict(sampler=len(animation_clip_record["samplers"]), target=target_node_record)
            )
            animation_clip_record["samplers"].append(
                dict(input=time_accessor_index, output=key_output_index, interpolation="STEP")
            )
    studio_binary_model.document.setdefault("animations", []).append(animation_clip_record)


def mount_weapon_track(
    studio_binary_model,
    weapon_node_index,
    local_position_array,
    local_rotation_array,
    center_position_track,
    world_rotation_track,
    grip_layout_data,
):
    weapon_world_origins = center_position_track - world_rotation_track @ grip_layout_data["center"]
    parent_node_index = studio_binary_model.parents.get(weapon_node_index)
    if parent_node_index is None:
        local_position_array[:, weapon_node_index] = weapon_world_origins
        local_rotation_array[:, weapon_node_index] = world_rotation_track
    else:
        parent_world_track = studio_binary_model.calculate_world_transforms(
            local_position_array, local_rotation_array
        )[:, parent_node_index]
        inverse_parent_track = parent_world_track[:, :3, :3].transpose(0, 2, 1)
        local_position_array[:, weapon_node_index] = transform_vector_batch(
            inverse_parent_track, weapon_world_origins - parent_world_track[:, :3, 3]
        )
        local_rotation_array[:, weapon_node_index] = inverse_parent_track @ world_rotation_track


def summarize_weapon_track(
    studio_binary_model,
    local_position_array,
    local_rotation_array,
    hand_center_indices,
    weapon_node_indices,
    center_position_track,
    world_rotation_track,
):
    world_transform_track = studio_binary_model.calculate_world_transforms(
        local_position_array, local_rotation_array
    )
    observed_grip_positions = world_transform_track[:, :, :3, 3][:, weapon_node_indices[1:3]]
    observed_hand_positions = world_transform_track[:, :, :3, 3][:, hand_center_indices]
    grip_error_values = np.linalg.norm(observed_hand_positions - observed_grip_positions, axis=-1)
    weapon_axis_values = observed_grip_positions[:, 1] - observed_grip_positions[:, 0]
    hand_axis_values = observed_hand_positions[:, 1] - observed_hand_positions[:, 0]
    tip_position_values = world_transform_track[:, weapon_node_indices[3], :3, 3]
    tip_speed_values = np.r_[
        0.0, np.linalg.norm(np.diff(tip_position_values, axis=0), axis=-1) * SOURCE_FRAME_RATE
    ]
    axis_turn_values = adjacent_axis_angles(weapon_axis_values)
    summary_track_data = dict(
        center=center_position_track.tolist(),
        rotation=continuous_quaternion_values(world_rotation_track).tolist(),
        tip=tip_position_values.tolist(),
        hands=observed_hand_positions.tolist(),
        grips=observed_grip_positions.tolist(),
        gap=grip_error_values.tolist(),
        speed=tip_speed_values.tolist(),
        degrees=axis_turn_values.tolist(),
    )
    summary_metric_data = dict(
        maxTurn=float(axis_turn_values.max()),
        peakSpeed=float(tip_speed_values.max()),
        worstGripMm=float(grip_error_values.max() * 1000),
        both=int(np.sum(grip_error_values.max(1) <= GRIP_TOLERANCE_METRES)),
        flipped=int(np.sum((hand_axis_values * weapon_axis_values).sum(1) < 0)),
    )
    return summary_track_data, summary_metric_data, world_transform_track


def bake_studio_animation(
    studio_binary_model,
    raw_joint_positions,
    curve_edit_history,
    body_name_mapping,
    enable_reach_fit,
    contact_options_data=None,
):
    if contact_options_data is None:
        contact_options_data = {}
    if (
        not isinstance(contact_options_data, dict)
        or set(contact_options_data) - {"feet", "fingers", "radius"}
        or any(
            type(contact_options_data.get(option_field_name, False)) is not bool
            for option_field_name in ("feet", "fingers")
        )
    ):
        raise ValueError("발과 손가락 보정 옵션을 확인하세요.")
    grip_radius_metres = float(contact_options_data.get("radius", contact.DEFAULT_GRIP_RADIUS))
    if not 0.005 <= grip_radius_metres <= 0.05:
        raise ValueError("손잡이 반경은 5~50mm입니다.")
    if (
        raw_joint_positions.ndim != 3
        or raw_joint_positions.shape[1:] != (22, 3)
        or not 2 <= len(raw_joint_positions) <= MAXIMUM_MOTION_FRAMES
        or not np.isfinite(raw_joint_positions).all()
    ):
        raise ValueError("2~1200프레임의 유한한 22관절 모션이 필요합니다.")
    if any(
        animation_clip_record.get("name") in STUDIO_CLIP_NAMES
        for animation_clip_record in studio_binary_model.document.get("animations", [])
    ):
        raise ValueError("이미 베이크한 파일입니다. 편집 프로젝트의 원본 GLB를 선택하세요.")
    body_node_indices, hand_center_indices, weapon_node_indices = resolve_rig_nodes(
        studio_binary_model, body_name_mapping
    )
    rest_world_matrices = studio_binary_model.calculate_world_transforms()
    grip_layout_data = measure_grip_layout(
        rest_world_matrices, body_node_indices, hand_center_indices, weapon_node_indices
    )
    local_position_array, local_rotation_array = retarget_body_track(
        studio_binary_model, body_node_indices, raw_joint_positions
    )
    body_world_matrices = studio_binary_model.calculate_world_transforms(
        local_position_array, local_rotation_array
    )
    body_joint_positions = body_world_matrices[:, :, :3, 3][:, body_node_indices]
    automatic_center_values, automatic_rotation_values, source_quality_data = predict_weapon_track(
        raw_joint_positions,
        body_joint_positions[:, 20:22],
        grip_layout_data["rotation"],
        grip_layout_data["axis"],
    )
    append_animation_clip(
        studio_binary_model,
        STUDIO_CLIP_NAMES[0],
        local_position_array,
        local_rotation_array,
        body_node_indices + [weapon_node_indices[0]],
    )
    motion_track_data = dict(
        source=raw_joint_positions.tolist(), body=body_joint_positions.tolist(), **source_quality_data
    )
    motion_review_data = dict(
        frames=len(raw_joint_positions),
        fps=SOURCE_FRAME_RATE,
        uncertain=source_quality_data["uncertain"],
        sourceMaxTurn=max(source_quality_data["rawDegrees"]),
    )
    for motion_stage_index, motion_stage_name in enumerate(("auto", "final"), 1):
        center_position_track, world_rotation_track = (
            automatic_center_values.copy(),
            automatic_rotation_values.copy(),
        )
        edited_local_positions, edited_local_rotations = (
            local_position_array.copy(),
            local_rotation_array.copy(),
        )
        finger_node_indices = []
        if motion_stage_index == 2:
            for curve_edit_record in curve_edit_history:
                apply_curve_interval(
                    center_position_track, world_rotation_track, curve_edit_record, grip_layout_data["axis"]
                )
            requested_position_track = center_position_track.copy()
            if enable_reach_fit:
                center_position_track = fit_weapon_reach(
                    center_position_track,
                    world_rotation_track,
                    grip_layout_data,
                    body_world_matrices,
                    body_node_indices,
                )
            reach_distance_values = np.linalg.norm(center_position_track - requested_position_track, axis=1)
            motion_track_data.update(
                reach=reach_distance_values.tolist(), requested=requested_position_track.tolist()
            )
            motion_review_data.update(
                reachMaxCm=float(100 * reach_distance_values.max()), reachFit=enable_reach_fit
            )
            solve_both_arms(
                studio_binary_model,
                body_node_indices,
                body_world_matrices,
                grip_layout_data,
                center_position_track,
                world_rotation_track,
                edited_local_rotations,
            )
            if contact_options_data.get("feet"):
                motion_review_data.update(
                    footContacts=contact.apply_foot_contacts(
                        studio_binary_model, body_node_indices, body_world_matrices, edited_local_rotations
                    )
                )
            if contact_options_data.get("fingers"):
                finger_node_indices = contact.apply_finger_contacts(
                    studio_binary_model,
                    body_node_indices,
                    hand_center_indices,
                    world_rotation_track @ grip_layout_data["axis"],
                    studio_binary_model.calculate_world_transforms(
                        edited_local_positions, edited_local_rotations
                    ),
                    edited_local_rotations,
                    grip_radius_metres,
                )
                motion_review_data.update(fingerChains=len(finger_node_indices) // 2)
        mount_weapon_track(
            studio_binary_model,
            weapon_node_indices[0],
            edited_local_positions,
            edited_local_rotations,
            center_position_track,
            world_rotation_track,
            grip_layout_data,
        )
        append_animation_clip(
            studio_binary_model,
            STUDIO_CLIP_NAMES[motion_stage_index],
            edited_local_positions,
            edited_local_rotations,
            body_node_indices + [weapon_node_indices[0]] + finger_node_indices,
        )
        motion_track_data[motion_stage_name], motion_review_data[motion_stage_name], world_transform_track = (
            summarize_weapon_track(
                studio_binary_model,
                edited_local_positions,
                edited_local_rotations,
                hand_center_indices,
                weapon_node_indices,
                center_position_track,
                world_rotation_track,
            )
        )
    final_joint_positions = world_transform_track[:, :, :3, 3][:, body_node_indices]
    motion_track_data.update(
        solved=final_joint_positions.tolist(), clips=STUDIO_CLIP_NAMES, weaponNode=weapon_node_indices[0]
    )
    motion_review_data.update(
        footDriftMm=float(
            np.max(
                abs(final_joint_positions[:, FOOT_JOINT_INDICES] - body_joint_positions[:, FOOT_JOINT_INDICES])
            )
            * 1000
        )
    )
    blade_collision_values = inspect_blade_collisions(
        studio_binary_model, world_transform_track, weapon_node_indices
    )
    motion_track_data.update(collisions=blade_collision_values)
    motion_review_data.update(
        collisionFrames=[
            frame_sample_index + 1
            for frame_sample_index, frame_contact_points in enumerate(blade_collision_values)
            if frame_contact_points
        ],
        **calculate_motion_warnings(final_joint_positions, motion_track_data["final"]["hands"]),
    )
    return motion_track_data, motion_review_data
