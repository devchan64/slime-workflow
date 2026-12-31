"""프레임 표본에서 검날 중심선과 변형된 스킨 삼각형의 교차를 검사한다."""

import numpy as np
from .geometry import VERTEX_JOINT_FIELD, VERTEX_WEIGHT_FIELD
from .rigging import FOOT_JOINT_INDICES
from .trajectory import normalize_vector_rows

CONTACT_HEIGHT_METRES = 0.025
CONTACT_SLIP_METRES = 0.025
WRIST_ANGLE_WARNING = 110.0


def intersect_blade_triangles(
    mesh_vertex_positions, triangle_vertex_indices, blade_start_point, blade_end_point
):
    blade_line_vector = blade_end_point - blade_start_point
    # 선분을 포함하는 두 평면에서 삼각형이 한쪽에만 있으면 정밀 검사를 생략한다.
    first_plane_normal = np.cross(blade_line_vector, np.eye(3)[np.argmin(abs(blade_line_vector))])
    second_plane_normal = np.cross(first_plane_normal, blade_line_vector)
    remaining_face_indices = triangle_vertex_indices
    for plane_normal_vector in (first_plane_normal, second_plane_normal):
        positive_plane_flags = (
            mesh_vertex_positions @ plane_normal_vector
        ) >= blade_start_point @ plane_normal_vector
        corner_side_flags = positive_plane_flags[remaining_face_indices]
        remaining_face_indices = remaining_face_indices[
            (corner_side_flags[:, 0] != corner_side_flags[:, 1])
            | (corner_side_flags[:, 0] != corner_side_flags[:, 2])
        ]
        if not len(remaining_face_indices):
            return []
    first_corner_values, second_corner_values, third_corner_values = mesh_vertex_positions[
        remaining_face_indices
    ].transpose(1, 0, 2)
    first_edge_vectors = second_corner_values - first_corner_values
    second_edge_vectors = third_corner_values - first_corner_values
    determinant_cross_vectors = np.cross(blade_line_vector, second_edge_vectors)
    triangle_determinant_values = (first_edge_vectors * determinant_cross_vectors).sum(1)
    inverse_determinant_values = np.divide(
        1.0,
        triangle_determinant_values,
        out=np.zeros_like(triangle_determinant_values),
        where=abs(triangle_determinant_values) > 1.0e-11,
    )
    origin_offset_vectors = blade_start_point - first_corner_values
    intersection_cross_vectors = np.cross(origin_offset_vectors, first_edge_vectors)
    first_corner_weights = (origin_offset_vectors * determinant_cross_vectors).sum(
        1
    ) * inverse_determinant_values
    second_corner_weights = (intersection_cross_vectors @ blade_line_vector) * inverse_determinant_values
    line_parameter_values = (second_edge_vectors * intersection_cross_vectors).sum(
        1
    ) * inverse_determinant_values
    intersection_point_mask = (
        (inverse_determinant_values != 0)
        & (first_corner_weights >= 0)
        & (second_corner_weights >= 0)
        & (first_corner_weights + second_corner_weights <= 1)
        & (line_parameter_values >= 0)
        & (line_parameter_values <= 1)
    )
    return (
        blade_start_point + line_parameter_values[intersection_point_mask, None] * blade_line_vector
    ).tolist()


def inspect_blade_collisions(studio_binary_model, world_transform_track, weapon_node_indices):
    frame_intersection_points = [[] for _ in world_transform_track]
    for (
        mesh_node_index,
        mesh_part_record,
        vertex_position_array,
        triangle_vertex_indices,
    ) in studio_binary_model.collect_mesh_parts():
        mesh_node_record = studio_binary_model.nodes[mesh_node_index]
        if "skin" not in mesh_node_record:
            continue
        skin_record_data = studio_binary_model.document["skins"][mesh_node_record["skin"]]
        inverse_bind_matrices = (
            studio_binary_model.read_accessor_values(skin_record_data["inverseBindMatrices"])
            .reshape(-1, 4, 4)
            .transpose(0, 2, 1)
        )
        joint_index_array = studio_binary_model.read_accessor_values(
            mesh_part_record["attributes"][VERTEX_JOINT_FIELD]
        )
        vertex_weight_array = studio_binary_model.read_accessor_values(
            mesh_part_record["attributes"][VERTEX_WEIGHT_FIELD]
        )
        homogeneous_vertex_positions = np.column_stack(
            [vertex_position_array, np.ones(len(vertex_position_array))]
        )
        skin_matrix_track = world_transform_track[:, skin_record_data["joints"]] @ inverse_bind_matrices
        for frame_table_index, skin_matrix_values in enumerate(skin_matrix_track):
            blade_start_point = world_transform_track[frame_table_index, weapon_node_indices[4], :3, 3]
            blade_end_point = world_transform_track[frame_table_index, weapon_node_indices[3], :3, 3]
            mesh_vertex_positions = np.einsum(
                "ij,ijkl,il->ik",
                vertex_weight_array,
                skin_matrix_values[joint_index_array, :3],
                homogeneous_vertex_positions,
            )
            if np.any(
                (mesh_vertex_positions.max(0) < np.minimum(blade_start_point, blade_end_point))
                | (mesh_vertex_positions.min(0) > np.maximum(blade_start_point, blade_end_point))
            ):
                continue
            intersection_point_list = intersect_blade_triangles(
                mesh_vertex_positions, triangle_vertex_indices, blade_start_point, blade_end_point
            )
            frame_intersection_points[frame_table_index].extend(intersection_point_list[:8])
    return frame_intersection_points


def calculate_motion_warnings(final_joint_positions, hand_center_positions):
    foot_position_values = final_joint_positions[:, FOOT_JOINT_INDICES]
    foot_contact_flags = (
        foot_position_values[:, :, 1] <= foot_position_values[:, :, 1].min(0) + CONTACT_HEIGHT_METRES
    )
    foot_delta_values = np.linalg.norm(np.diff(foot_position_values[:, :, [0, 2]], axis=0), axis=-1)
    foot_slip_flags = (
        foot_contact_flags[1:] & foot_contact_flags[:-1] & (foot_delta_values > CONTACT_SLIP_METRES)
    )
    forearm_axis_values = normalize_vector_rows(
        final_joint_positions[:, 20:22] - final_joint_positions[:, 18:20]
    )
    hand_axis_values = normalize_vector_rows(
        np.asarray(hand_center_positions) - final_joint_positions[:, 20:22]
    )
    wrist_angle_values = np.degrees(np.arccos((forearm_axis_values * hand_axis_values).sum(2).clip(-1, 1)))
    return dict(
        slipFrames=(np.flatnonzero(foot_slip_flags.any(1)) + 2).tolist(),
        wristFrames=(np.flatnonzero(wrist_angle_values.max(1) > WRIST_ANGLE_WARNING) + 1).tolist(),
        wristMax=float(wrist_angle_values.max()),
    )
