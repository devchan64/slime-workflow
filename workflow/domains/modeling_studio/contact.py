"""수정 클립에서만 접지 구간과 손잡이 원통을 기준으로 두 링크 관절을 푼다."""

import numpy as np
from scipy.spatial.transform import Rotation
from .rigging import solve_arm_position
from .trajectory import rotate_between_vectors, normalize_vector_rows
from .validation import CONTACT_HEIGHT_METRES

LEG_CONTACT_CHAINS = ((1, 4, 7, 10), (2, 5, 8, 11))
HAND_FINGER_NAMES = ("Index", "Middle", "Ring", "Pinky", "Thumb")
MAXIMUM_FOOT_OFFSET = 0.075
CONTACT_TARGET_STEP = 0.018
CONTACT_RELAXATION_STEPS = 3
MAXIMUM_FINGER_TURN = 18.0
DEFAULT_GRIP_RADIUS = 0.018
FINGER_PAD_DEPTH = 0.009


def solve_segment_targets(
    studio_binary_model,
    world_transform_track,
    local_rotation_track,
    chain_node_indices,
    end_target_positions,
    preserve_end_rotation,
):
    upper_node_index, lower_node_index, end_node_index = chain_node_indices
    parent_node_index = studio_binary_model.parents[upper_node_index]
    if (
        studio_binary_model.parents.get(lower_node_index) != upper_node_index
        or studio_binary_model.parents.get(end_node_index) != lower_node_index
    ):
        raise ValueError("접지와 파지 IK에는 직접 연결한 세 관절이 필요합니다.")
    upper_world_points, lower_world_points, end_world_points = [
        world_transform_track[:, chain_node_index, :3, 3] for chain_node_index in chain_node_indices
    ]
    new_lower_points, new_end_points = solve_arm_position(
        upper_world_points, lower_world_points, end_world_points, end_target_positions
    )
    upper_world_rotation = (
        rotate_between_vectors(lower_world_points - upper_world_points, new_lower_points - upper_world_points)
        @ world_transform_track[:, upper_node_index, :3, :3]
    )
    lower_world_rotation = (
        rotate_between_vectors(end_world_points - lower_world_points, new_end_points - new_lower_points)
        @ world_transform_track[:, lower_node_index, :3, :3]
    )
    local_rotation_track[:, upper_node_index] = (
        world_transform_track[:, parent_node_index, :3, :3].transpose(0, 2, 1) @ upper_world_rotation
    )
    local_rotation_track[:, lower_node_index] = upper_world_rotation.transpose(0, 2, 1) @ lower_world_rotation
    if preserve_end_rotation:
        local_rotation_track[:, end_node_index] = (
            lower_world_rotation.transpose(0, 2, 1) @ world_transform_track[:, end_node_index, :3, :3]
        )


def calculate_foot_offsets(ankle_world_points, toe_world_points):
    # 발목 또는 발끝이 바닥 근처에서 연속으로 머무는 구간에만 고정점을 둔다.
    contact_offset_track = np.zeros_like(ankle_world_points)
    contact_frame_mask = np.zeros(len(ankle_world_points), bool)
    for contact_point_track in (ankle_world_points, toe_world_points):
        floor_height_value = contact_point_track[:, 1].min()
        low_frame_mask = contact_point_track[:, 1] <= floor_height_value + CONTACT_HEIGHT_METRES
        contact_edge_indices = np.flatnonzero(np.diff(np.r_[False, low_frame_mask, False]))
        for first_frame_index, end_frame_index in contact_edge_indices.reshape(-1, 2):
            if end_frame_index - first_frame_index < 2:
                continue
            interval_frame_slice = slice(first_frame_index, end_frame_index)
            interval_point_values = contact_point_track[interval_frame_slice]
            contact_anchor_value = np.median(interval_point_values, axis=0)
            contact_anchor_value[1] = interval_point_values[:, 1].min()
            interval_offset_values = contact_anchor_value - interval_point_values
            interval_offset_values *= np.minimum(
                1, MAXIMUM_FOOT_OFFSET / np.maximum(1.0e-8, np.linalg.norm(interval_offset_values, axis=1))
            )[:, None]
            available_frame_mask = ~contact_frame_mask[interval_frame_slice]
            contact_offset_track[interval_frame_slice][available_frame_mask] = interval_offset_values[
                available_frame_mask
            ]
            contact_frame_mask[interval_frame_slice] = True
    # 발끝과 발목의 고정점이 바뀌는 순간 두 프레임에 수평 오차를 나눠 적용한다.
    for _ in range(CONTACT_RELAXATION_STEPS):
        for contact_point_track in (toe_world_points, ankle_world_points):
            low_frame_mask = (
                contact_point_track[:, 1] <= contact_point_track[:, 1].min() + CONTACT_HEIGHT_METRES
            )
            step_frame_indices = np.flatnonzero(low_frame_mask[:-1] & low_frame_mask[1:])
            horizontal_step_values = np.diff((contact_point_track + contact_offset_track)[:, [0, 2]], axis=0)[
                step_frame_indices
            ]
            excess_step_ratio = np.maximum(
                0, 1 - CONTACT_TARGET_STEP / np.maximum(1.0e-8, np.linalg.norm(horizontal_step_values, axis=1))
            )
            half_step_offsets = (
                np.insert(horizontal_step_values * excess_step_ratio[:, None], 1, 0, axis=1) * 0.5
            )
            contact_offset_track[step_frame_indices] += half_step_offsets
            contact_offset_track[step_frame_indices + 1] -= half_step_offsets
            contact_offset_track *= np.minimum(
                1, MAXIMUM_FOOT_OFFSET / np.maximum(1.0e-8, np.linalg.norm(contact_offset_track, axis=1))
            )[:, None]
    # 앞뒤 한 프레임에 가중치를 낮춰 접지 진입과 이탈을 완화한다.
    original_offset_track = contact_offset_track.copy()
    contact_offset_track[~contact_frame_mask] = (
        0.35
        * (
            np.vstack([original_offset_track[1:], np.zeros(3)])
            + np.vstack([np.zeros(3), original_offset_track[:-1]])
        )
    )[~contact_frame_mask]
    return contact_offset_track, contact_frame_mask


def apply_foot_contacts(studio_binary_model, body_node_indices, body_world_matrices, local_rotation_track):
    contact_frame_lists = []
    for leg_chain_indices in LEG_CONTACT_CHAINS:
        thigh_node_index, knee_node_index, ankle_node_index, toe_node_index = [
            body_node_indices[body_joint_index] for body_joint_index in leg_chain_indices
        ]
        ankle_world_points = body_world_matrices[:, ankle_node_index, :3, 3]
        contact_offset_track, contact_frame_mask = calculate_foot_offsets(
            ankle_world_points, body_world_matrices[:, toe_node_index, :3, 3]
        )
        contact_frame_lists.append((np.flatnonzero(contact_frame_mask) + 1).tolist())
        solve_segment_targets(
            studio_binary_model,
            body_world_matrices,
            local_rotation_track,
            (thigh_node_index, knee_node_index, ankle_node_index),
            ankle_world_points + contact_offset_track,
            True,
        )
    return contact_frame_lists


def apply_finger_contacts(
    studio_binary_model,
    body_node_indices,
    hand_center_indices,
    weapon_axis_track,
    world_transform_track,
    local_rotation_track,
    grip_radius_metres,
):
    edited_finger_indices = []
    for wrist_node_index, grip_node_index in zip(body_node_indices[20:22], hand_center_indices):
        hand_name_prefix = studio_binary_model.nodes[wrist_node_index]["name"]
        for finger_name_value in HAND_FINGER_NAMES:
            finger_chain_names = [
                hand_name_prefix + finger_name_value + str(finger_link_index) for finger_link_index in (1, 2, 3)
            ]
            if not all(
                finger_node_name in studio_binary_model.names for finger_node_name in finger_chain_names
            ):
                continue
            chain_node_indices = [
                studio_binary_model.names[finger_node_name] for finger_node_name in finger_chain_names
            ]
            finger_end_positions = world_transform_track[:, chain_node_indices[2], :3, 3]
            finger_axis_offset = finger_end_positions - world_transform_track[:, grip_node_index, :3, 3]
            radial_finger_offset = finger_axis_offset - weapon_axis_track * (
                weapon_axis_track * finger_axis_offset
            ).sum(1, keepdims=True)
            target_end_positions = (
                finger_end_positions
                - radial_finger_offset
                + normalize_vector_rows(radial_finger_offset) * (grip_radius_metres + FINGER_PAD_DEPTH)
            )
            previous_rotation_values = local_rotation_track[:, chain_node_indices[:2]].copy()
            solve_segment_targets(
                studio_binary_model,
                world_transform_track,
                local_rotation_track,
                chain_node_indices,
                target_end_positions,
                False,
            )
            # 손잡이 반대편으로 손가락이 넘어가지 않도록 기존 파지 자세에서 회전 폭을 제한한다.
            for chain_slot_index, finger_node_index in enumerate(chain_node_indices[:2]):
                previous_joint_rotation = previous_rotation_values[:, chain_slot_index]
                rotation_delta_values = Rotation.from_matrix(
                    previous_joint_rotation.transpose(0, 2, 1) @ local_rotation_track[:, finger_node_index]
                ).as_rotvec()
                rotation_delta_values *= np.minimum(
                    1,
                    np.deg2rad(MAXIMUM_FINGER_TURN)
                    / np.maximum(1.0e-8, np.linalg.norm(rotation_delta_values, axis=1)),
                )[:, None]
                local_rotation_track[:, finger_node_index] = (
                    previous_joint_rotation @ Rotation.from_rotvec(rotation_delta_values).as_matrix()
                )
                edited_finger_indices.append(finger_node_index)
    if not edited_finger_indices:
        raise ValueError("손가락 3절 본을 찾을 수 없습니다. 손가락 보정을 해제하세요.")
    return edited_finger_indices
