"""22관절의 이동을 보존하고 장비 편집본에만 두 링크 IK를 적용한다."""

import numpy as np
from .contract import HUMANOID_BONE_NAMES, HUMANOID_PARENT_INDICES, HAND_CENTER_NAMES, WEAPON_NODE_NAMES
from .trajectory import normalize_vector_rows, rotate_between_vectors

ARM_JOINT_GROUPS = ((16, 18, 20), (17, 19, 21))
TORSO_BRANCH_TARGETS = {0: 3, 9: 12}
FOOT_JOINT_INDICES = [7, 8, 10, 11]


def transform_vector_batch(rotation_matrix_array, input_vector_array):
    return (rotation_matrix_array @ input_vector_array[..., None])[..., 0]


def anatomical_body_basis(joint_position_array):
    left_direction_axis = normalize_vector_rows(
        joint_position_array[..., 1, :] - joint_position_array[..., 2, :]
    )
    torso_vertical_axis = joint_position_array[..., 3, :] - joint_position_array[..., 0, :]
    forward_direction_axis = normalize_vector_rows(np.cross(left_direction_axis, torso_vertical_axis))
    return np.stack(
        [left_direction_axis, np.cross(forward_direction_axis, left_direction_axis), forward_direction_axis],
        axis=-1,
    )


def resolve_rig_nodes(studio_binary_model, body_name_mapping):
    required_node_names = [
        body_name_mapping.get(required_node_name, required_node_name)
        for required_node_name in HUMANOID_BONE_NAMES + HAND_CENTER_NAMES + WEAPON_NODE_NAMES
    ]
    missing_node_names = [
        required_node_name
        for required_node_name in required_node_names
        if required_node_name not in studio_binary_model.names
    ]
    if missing_node_names:
        raise ValueError("본·장비 대응이 필요합니다. " + ", ".join(missing_node_names))
    mapped_node_indices = [
        studio_binary_model.names[required_node_name] for required_node_name in required_node_names
    ]
    if len(set(mapped_node_indices)) != len(mapped_node_indices):
        raise ValueError("각 본과 파지점은 서로 다른 노드여야 합니다.")
    if any(
        not np.allclose(model_node_item.get("scale", [1, 1, 1]), 1)
        for model_node_item in studio_binary_model.nodes
    ):
        raise ValueError("리타기팅 전에 모델의 크기 변환을 적용하세요.")
    return mapped_node_indices[:22], mapped_node_indices[22:24], mapped_node_indices[24:]


def retarget_body_track(studio_binary_model, body_node_indices, raw_joint_positions):
    default_world_matrices = studio_binary_model.calculate_world_transforms()
    rig_joint_positions = default_world_matrices[body_node_indices, :3, 3]
    rig_bone_vectors = rig_joint_positions[1:] - rig_joint_positions[list(HUMANOID_PARENT_INDICES[1:])]
    motion_bone_vectors = raw_joint_positions[:, 1:] - raw_joint_positions[:, list(HUMANOID_PARENT_INDICES[1:])]
    source_bone_lengths = np.linalg.norm(motion_bone_vectors, axis=-1)
    if source_bone_lengths.min() < 1.0e-6 or np.linalg.norm(rig_bone_vectors, axis=-1).min() < 1.0e-6:
        raise ValueError("길이가 0인 본이 있습니다.")
    # 루트의 프레임별 병진을 단일 축척으로 옮긴다. 손목과 발의 이동을 제자리로 고정하지 않는다.
    body_scale_factor = float(
        np.linalg.norm(rig_bone_vectors[[3, 6]], axis=1).sum()
        / np.median(source_bone_lengths[:, [3, 6]].sum(1))
    )
    local_position_array, local_rotation_array = [
        np.repeat(default_local_values[None], len(raw_joint_positions), axis=0)
        for default_local_values in studio_binary_model.default_local_transforms()
    ]
    root_node_index = body_node_indices[0]
    root_world_positions = (raw_joint_positions[:, 0] - raw_joint_positions[0, 0]) * body_scale_factor
    root_world_positions[:, 1] += rig_joint_positions[0, 1]
    root_parent_index = studio_binary_model.parents.get(root_node_index)
    root_parent_matrix = np.eye(4) if root_parent_index is None else default_world_matrices[root_parent_index]
    local_position_array[:, root_node_index] = (
        root_world_positions - root_parent_matrix[:3, 3]
    ) @ root_parent_matrix[:3, :3]
    root_world_turns = anatomical_body_basis(raw_joint_positions) @ anatomical_body_basis(rig_joint_positions).T
    child_target_lookup = {
        parent_joint_index: child_joint_index
        for child_joint_index, parent_joint_index in enumerate(HUMANOID_PARENT_INDICES)
        if parent_joint_index >= 0
    }
    child_target_lookup.update(TORSO_BRANCH_TARGETS)
    global_rotation_table = {}
    for current_node_index in studio_binary_model.order:
        parent_world_rotations = global_rotation_table.get(
            studio_binary_model.parents.get(current_node_index), np.eye(3)
        )
        current_node_rotations = parent_world_rotations @ local_rotation_array[:, current_node_index]
        if current_node_index in body_node_indices:
            current_body_index = body_node_indices.index(current_node_index)
            if current_body_index == 0:
                current_node_rotations = root_world_turns @ default_world_matrices[current_node_index, :3, :3]
            elif current_body_index in child_target_lookup:
                target_body_index = child_target_lookup[current_body_index]
                local_child_vector = (
                    default_world_matrices[current_node_index, :3, :3].T
                    @ rig_bone_vectors[target_body_index - 1]
                )
                current_bone_vectors = current_node_rotations @ local_child_vector
                current_node_rotations = (
                    rotate_between_vectors(current_bone_vectors, motion_bone_vectors[:, target_body_index - 1])
                    @ current_node_rotations
                )
            local_rotation_array[:, current_node_index] = (
                parent_world_rotations.swapaxes(-1, -2) @ current_node_rotations
            )
        global_rotation_table[current_node_index] = current_node_rotations
    retarget_world_matrices = studio_binary_model.calculate_world_transforms(
        local_position_array, local_rotation_array
    )
    foot_node_indices = [body_node_indices[foot_joint_index] for foot_joint_index in FOOT_JOINT_INDICES]
    minimum_foot_height = retarget_world_matrices[:, foot_node_indices, 1, 3].min()
    local_position_array[:, root_node_index] += (
        rig_joint_positions[FOOT_JOINT_INDICES, 1].min() - minimum_foot_height
    ) * root_parent_matrix[1, :3]
    return local_position_array, local_rotation_array


def measure_grip_layout(rest_world_matrices, body_node_indices, hand_center_indices, weapon_node_indices):
    weapon_node_index, left_grip_index, right_grip_index, tip_node_index, guard_node_index = weapon_node_indices
    rest_weapon_rotation = rest_world_matrices[weapon_node_index, :3, :3]
    rest_weapon_position = rest_world_matrices[weapon_node_index, :3, 3]
    weapon_local_points = (
        rest_world_matrices[[left_grip_index, right_grip_index, tip_node_index, guard_node_index], :3, 3]
        - rest_weapon_position
    ) @ rest_weapon_rotation
    grip_center_offset = weapon_local_points[:2].mean(0)
    weapon_local_axis = weapon_local_points[1] - weapon_local_points[0]
    if np.linalg.norm(weapon_local_axis) < 0.01:
        raise ValueError("왼손과 오른손 파지점이 너무 가깝습니다.")
    hand_node_indices = body_node_indices[20:22]
    relative_wrist_offsets = (
        rest_world_matrices[hand_node_indices, :3, 3] - rest_world_matrices[hand_center_indices, :3, 3]
    ) @ rest_weapon_rotation
    return dict(
        axis=normalize_vector_rows(weapon_local_axis),
        center=grip_center_offset,
        points=weapon_local_points - grip_center_offset,
        wrists=weapon_local_points[:2] - grip_center_offset + relative_wrist_offsets,
        hands=rest_weapon_rotation.T @ rest_world_matrices[hand_node_indices, :3, :3],
        rotation=rest_weapon_rotation,
    )


def solve_arm_position(
    shoulder_world_positions, elbow_world_positions, wrist_world_positions, target_wrist_positions
):
    upper_arm_lengths = np.linalg.norm(elbow_world_positions - shoulder_world_positions, axis=1)
    lower_arm_lengths = np.linalg.norm(wrist_world_positions - elbow_world_positions, axis=1)
    desired_arm_vectors = target_wrist_positions - shoulder_world_positions
    desired_arm_lengths = np.linalg.norm(desired_arm_vectors, axis=1)
    desired_arm_axes = normalize_vector_rows(desired_arm_vectors)
    limited_arm_lengths = desired_arm_lengths.clip(
        abs(upper_arm_lengths - lower_arm_lengths) + 1.0e-5, upper_arm_lengths + lower_arm_lengths - 1.0e-5
    )
    elbow_axis_distances = (upper_arm_lengths**2 - lower_arm_lengths**2 + limited_arm_lengths**2) / (
        2 * limited_arm_lengths
    )
    elbow_pole_vectors = elbow_world_positions - shoulder_world_positions
    elbow_plane_vectors = elbow_pole_vectors - desired_arm_axes * (elbow_pole_vectors * desired_arm_axes).sum(
        1, keepdims=True
    )
    fallback_elbow_axes = np.cross(desired_arm_axes, np.eye(3)[np.argmin(abs(desired_arm_axes), axis=1)])
    elbow_plane_vectors = np.where(
        np.linalg.norm(elbow_plane_vectors, axis=1, keepdims=True) < 1.0e-6,
        fallback_elbow_axes,
        elbow_plane_vectors,
    )
    elbow_plane_heights = np.sqrt(np.maximum(0, upper_arm_lengths**2 - elbow_axis_distances**2))
    solved_elbow_positions = (
        shoulder_world_positions
        + desired_arm_axes * elbow_axis_distances[:, None]
        + normalize_vector_rows(elbow_plane_vectors) * elbow_plane_heights[:, None]
    )
    return solved_elbow_positions, shoulder_world_positions + limited_arm_lengths[:, None] * desired_arm_axes


def fit_weapon_reach(
    center_position_track, world_rotation_track, grip_layout_data, body_world_matrices, body_node_indices
):
    # 강체 전체를 최소한으로 이동한다. 팔 길이·검 길이·방향은 바꾸지 않고 이동량은 검수 데이터에 남긴다.
    wrist_offset_values = grip_layout_data["wrists"] @ world_rotation_track.transpose(0, 2, 1)
    adjusted_position_track = center_position_track.copy()
    for fit_iteration_index in range(16):
        for side_group_index, arm_node_group in enumerate(ARM_JOINT_GROUPS):
            arm_shoulder_positions, arm_elbow_positions, arm_wrist_positions = [
                body_world_matrices[:, body_node_indices[arm_joint_index], :3, 3]
                for arm_joint_index in arm_node_group
            ]
            requested_wrist_positions = adjusted_position_track + wrist_offset_values[:, side_group_index]
            _, reachable_wrist_positions = solve_arm_position(
                arm_shoulder_positions, arm_elbow_positions, arm_wrist_positions, requested_wrist_positions
            )
            adjusted_position_track += reachable_wrist_positions - requested_wrist_positions
    return adjusted_position_track


def solve_both_arms(
    studio_binary_model,
    body_node_indices,
    body_world_matrices,
    grip_layout_data,
    center_position_track,
    world_rotation_track,
    local_rotation_array,
):
    for side_group_index, arm_node_group in enumerate(ARM_JOINT_GROUPS):
        upper_node_index, lower_node_index, hand_node_index = [
            body_node_indices[arm_joint_index] for arm_joint_index in arm_node_group
        ]
        if (
            studio_binary_model.parents[lower_node_index] != upper_node_index
            or studio_binary_model.parents[hand_node_index] != lower_node_index
        ):
            raise ValueError("팔과 손목 사이의 추가 본을 정리한 뒤 IK를 실행하세요.")
        arm_shoulder_positions, arm_elbow_positions, arm_wrist_positions = [
            body_world_matrices[:, body_node_indices[arm_joint_index], :3, 3]
            for arm_joint_index in arm_node_group
        ]
        requested_wrist_positions = (
            center_position_track + world_rotation_track @ grip_layout_data["wrists"][side_group_index]
        )
        solved_elbow_positions, solved_wrist_positions = solve_arm_position(
            arm_shoulder_positions, arm_elbow_positions, arm_wrist_positions, requested_wrist_positions
        )
        upper_world_rotations = (
            rotate_between_vectors(
                arm_elbow_positions - arm_shoulder_positions, solved_elbow_positions - arm_shoulder_positions
            )
            @ body_world_matrices[:, upper_node_index, :3, :3]
        )
        lower_world_rotations = (
            rotate_between_vectors(
                arm_wrist_positions - arm_elbow_positions, solved_wrist_positions - solved_elbow_positions
            )
            @ body_world_matrices[:, lower_node_index, :3, :3]
        )
        shoulder_parent_index = studio_binary_model.parents[upper_node_index]
        local_rotation_array[:, upper_node_index] = (
            body_world_matrices[:, shoulder_parent_index, :3, :3].transpose(0, 2, 1) @ upper_world_rotations
        )
        local_rotation_array[:, lower_node_index] = (
            upper_world_rotations.transpose(0, 2, 1) @ lower_world_rotations
        )
        local_rotation_array[:, hand_node_index] = (
            lower_world_rotations.transpose(0, 2, 1)
            @ world_rotation_track
            @ grip_layout_data["hands"][side_group_index]
        )
