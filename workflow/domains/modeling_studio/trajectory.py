"""손목선, 강체 무기 경로와 사용자 수정 키를 분리한다. 입력 배열을 직접 변경하지 않는다."""

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation, Slerp
from .geometry import checked_numeric_array

MINIMUM_WRIST_SEPARATION = 0.065
MAXIMUM_SOURCE_TURN = 75.0
MAXIMUM_CURVE_WIDTH = 20
CURVE_INTERVAL_FIELDS = frozenset(("start", "end", "smooth", "keys"))
CURVE_KEY_FIELDS = frozenset(("frame", "center", "direction", "rotation", "roll"))
GEOMETRY_LENGTH_TOLERANCE = 1.0e-8


def normalize_vector_rows(vector_row_values):
    vector_length_values = np.linalg.norm(vector_row_values, axis=-1, keepdims=True)
    return vector_row_values / np.maximum(vector_length_values, GEOMETRY_LENGTH_TOLERANCE)


def rotate_between_vectors(start_axis_values, end_axis_values):
    """반대 방향에서는 가장 덜 평행한 축을 선택해 180도 회전을 정의한다."""
    start_unit_axes, end_unit_axes = np.broadcast_arrays(
        normalize_vector_rows(start_axis_values), normalize_vector_rows(end_axis_values)
    )
    rotation_axis_vectors = np.cross(start_unit_axes, end_unit_axes)
    rotation_axis_lengths = np.linalg.norm(rotation_axis_vectors, axis=-1)
    rotation_angle_values = np.arctan2(rotation_axis_lengths, (start_unit_axes * end_unit_axes).sum(-1))
    fallback_basis_vectors = np.eye(3)[np.argmin(abs(start_unit_axes), axis=-1)]
    rotation_axis_vectors = np.where(
        (rotation_axis_lengths < GEOMETRY_LENGTH_TOLERANCE)[..., None],
        np.cross(start_unit_axes, fallback_basis_vectors),
        rotation_axis_vectors,
    )
    return Rotation.from_rotvec(
        normalize_vector_rows(rotation_axis_vectors) * rotation_angle_values[..., None]
    ).as_matrix()


def adjacent_axis_angles(weapon_axis_values):
    unit_axis_values = normalize_vector_rows(weapon_axis_values)
    successive_cosine_values = (unit_axis_values[1:] * unit_axis_values[:-1]).sum(1)
    return np.r_[0.0, np.degrees(np.arccos(successive_cosine_values.clip(-1, 1)))]


def transport_weapon_rotation(unit_axis_values, reference_weapon_rotation, local_grip_axis):
    # 축을 중심으로 한 회전은 손목 두 점만으로 정해지지 않으므로 직전 프레임의 날 방향을 최소 회전으로 운반한다.
    previous_axis_value = reference_weapon_rotation @ local_grip_axis
    axis_rotation_steps = rotate_between_vectors(
        np.vstack([previous_axis_value, unit_axis_values[:-1]]), unit_axis_values
    )
    current_world_rotation = reference_weapon_rotation
    output_rotation_list = []
    for step_rotation_matrix in axis_rotation_steps:
        current_world_rotation = step_rotation_matrix @ current_world_rotation
        output_rotation_list.append(current_world_rotation)
    return np.stack(output_rotation_list)


def predict_weapon_track(raw_joint_positions, body_wrist_positions, reference_weapon_rotation, local_grip_axis):
    source_wrist_line = raw_joint_positions[:, 21] - raw_joint_positions[:, 20]
    source_wrist_distance = np.linalg.norm(source_wrist_line, axis=1)
    source_turn_values = adjacent_axis_angles(source_wrist_line)
    trusted_frame_mask = (source_wrist_distance >= MINIMUM_WRIST_SEPARATION) & (
        source_turn_values < MAXIMUM_SOURCE_TURN
    )
    if not trusted_frame_mask.any():
        raise ValueError("양손 방향을 결정할 수 없습니다. 손목 간격과 원본 모션을 확인하세요.")
    trusted_frame_indices = np.flatnonzero(trusted_frame_mask)
    trusted_axis_values = normalize_vector_rows(source_wrist_line[trusted_frame_mask])
    trusted_world_rotations = transport_weapon_rotation(
        trusted_axis_values, reference_weapon_rotation, local_grip_axis
    )
    if len(trusted_frame_indices) == 1:
        automatic_rotation_values = np.repeat(trusted_world_rotations, len(source_wrist_line), axis=0)
    else:
        interpolation_frame_values = np.arange(len(source_wrist_line)).clip(
            trusted_frame_indices[0], trusted_frame_indices[-1]
        )
        automatic_rotation_values = Slerp(trusted_frame_indices, Rotation.from_matrix(trusted_world_rotations))(
            interpolation_frame_values
        ).as_matrix()
    automatic_center_values = body_wrist_positions.mean(1)
    return (
        automatic_center_values,
        automatic_rotation_values,
        dict(
            separation=source_wrist_distance.tolist(),
            rawDegrees=source_turn_values.tolist(),
            uncertain=(np.flatnonzero(~trusted_frame_mask) + 1).tolist(),
        ),
    )


def apply_curve_interval(center_position_track, world_rotation_track, curve_edit_record, local_grip_axis):
    """양 끝을 기본 키로 포함한다. 중간 키를 명시하면 해당 위치·회전이 보간보다 우선한다."""
    if set(curve_edit_record) - CURVE_INTERVAL_FIELDS or any(
        type(curve_edit_record[frame_field_name]) is not int for frame_field_name in ("start", "end")
    ):
        raise ValueError("수정 구간 필드와 정수 프레임 번호를 확인하세요.")
    first_frame_index = curve_edit_record["start"] - 1
    last_frame_index = curve_edit_record["end"] - 1
    if not (0 <= first_frame_index < last_frame_index < len(center_position_track)):
        raise ValueError("수정 구간의 시작과 끝을 확인하세요.")
    smooth_width_frames = float(curve_edit_record.get("smooth", 0))
    if not 0 <= smooth_width_frames <= MAXIMUM_CURVE_WIDTH:
        raise ValueError("평활 폭은 0~20프레임입니다.")
    curve_frame_range = np.arange(first_frame_index, last_frame_index + 1)
    key_frame_records = curve_edit_record.get("keys", [])
    if not isinstance(key_frame_records, list) or len(key_frame_records) > len(curve_frame_range):
        raise ValueError("키 개수를 확인하세요.")
    if smooth_width_frames:
        inner_interval_slots = curve_frame_range[1:-1]
        center_position_track[inner_interval_slots] = gaussian_filter1d(
            center_position_track[curve_frame_range], smooth_width_frames, axis=0, mode="nearest"
        )[1:-1]
        relative_step_rotations = Rotation.from_matrix(world_rotation_track[curve_frame_range])
        # q와 -q의 평균이 0이 되는 것을 막기 위해 구간의 부호를 먼저 일치시킨다.
        raw_quaternion_samples = relative_step_rotations.as_quat()
        step_dot_products = (raw_quaternion_samples[1:] * raw_quaternion_samples[:-1]).sum(1)
        raw_quaternion_samples[1:] *= np.cumprod(np.where(step_dot_products < 0, -1.0, 1.0))[:, None]
        filtered_rotation_samples = gaussian_filter1d(
            raw_quaternion_samples, smooth_width_frames, axis=0, mode="nearest"
        )
        world_rotation_track[inner_interval_slots] = (
            Rotation.from_quat(filtered_rotation_samples[1:-1]).as_matrix()
            if len(inner_interval_slots)
            else world_rotation_track[inner_interval_slots]
        )
    if not key_frame_records:
        if not smooth_width_frames:
            raise ValueError("평활 폭 또는 키를 입력하세요.")
        return
    anchor_frame_indices = {first_frame_index, last_frame_index}
    inserted_frame_indices = set()
    for edit_key_record in key_frame_records:
        if (
            set(edit_key_record) - CURVE_KEY_FIELDS
            or len(edit_key_record) < 2
            or type(edit_key_record["frame"]) is not int
            or ("direction" in edit_key_record and "rotation" in edit_key_record)
        ):
            raise ValueError("키에는 정수 프레임과 수정값이 필요합니다. 방향과 회전은 하나만 지정하세요.")
        key_frame_index = edit_key_record["frame"] - 1
        if (
            type(key_frame_index) is not int
            or key_frame_index not in curve_frame_range
            or key_frame_index in inserted_frame_indices
        ):
            raise ValueError("중복되었거나 구간 밖인 키입니다.")
        inserted_frame_indices.add(key_frame_index)
        anchor_frame_indices.add(key_frame_index)
        if "center" in edit_key_record:
            center_position_track[key_frame_index] = checked_numeric_array(edit_key_record["center"], (3,))
        if "rotation" in edit_key_record:
            world_rotation_track[key_frame_index] = Rotation.from_quat(
                checked_numeric_array(edit_key_record["rotation"], (4,))
            ).as_matrix()
        elif "direction" in edit_key_record:
            target_axis_value = checked_numeric_array(edit_key_record["direction"], (3,))
            if np.linalg.norm(target_axis_value) < GEOMETRY_LENGTH_TOLERANCE:
                raise ValueError("검의 방향 벡터가 0입니다.")
            current_axis_value = world_rotation_track[key_frame_index] @ local_grip_axis
            world_rotation_track[key_frame_index] = (
                rotate_between_vectors(current_axis_value, target_axis_value)
                @ world_rotation_track[key_frame_index]
            )
        if "roll" in edit_key_record:
            roll_angle_value = float(edit_key_record["roll"])
            if not np.isfinite(roll_angle_value):
                raise ValueError("유한한 비틀기 각도가 필요합니다.")
            world_rotation_track[key_frame_index] = (
                world_rotation_track[key_frame_index]
                @ Rotation.from_rotvec(local_grip_axis * np.deg2rad(roll_angle_value)).as_matrix()
            )
    anchor_frame_indices = sorted(anchor_frame_indices)
    for axis_column_index in range(3):
        center_position_track[curve_frame_range, axis_column_index] = np.interp(
            curve_frame_range,
            anchor_frame_indices,
            center_position_track[anchor_frame_indices, axis_column_index],
        )
    world_rotation_track[curve_frame_range] = Slerp(
        anchor_frame_indices, Rotation.from_matrix(world_rotation_track[anchor_frame_indices])
    )(curve_frame_range).as_matrix()
