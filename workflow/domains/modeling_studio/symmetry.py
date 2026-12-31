"""바인드 자세의 로컬 X=0에서 자른 뒤 교차 정점을 공유하는 반쪽 복사."""

import numpy as np
from .geometry import (
    VERTEX_POSITION_FIELD, VERTEX_NORMAL_FIELD, VERTEX_JOINT_FIELD,
    VERTEX_WEIGHT_FIELD, GLB_SCALAR_FORMAT,
)

HAIR_NAME_MARKERS = ("hair", "머리카락", "chestnut layers", "앞머리", "뒷머리")
BONE_SIDE_PREFIXES = {"Left": "Right", "Right": "Left"}
CENTRAL_JOINT_NAMES = ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "Root")
SEAM_DISTANCE_LIMIT = 1e-7
MIRROR_SOURCE_FIELD = "sourceSign"
MIRROR_EXTRA_ATTRIBUTES = ("TEXCOORD_0", "TEXCOORD_1", "COLOR_0")


def protects_hair_geometry(studio_binary_model, mesh_node_index, mesh_part_record):
    mesh_node_record = studio_binary_model.nodes[mesh_node_index]
    mesh_name_list = [mesh_node_record.get("name", ""),
                      studio_binary_model.meshes[mesh_node_record["mesh"]].get("name", "")]
    if "material" in mesh_part_record:
        mesh_name_list.append(studio_binary_model.document["materials"][mesh_part_record["material"]].get("name", ""))
    return any(marker_name_text in display_name_text.lower()
               for display_name_text in mesh_name_list for marker_name_text in HAIR_NAME_MARKERS)


def cut_source_triangles(vertex_position_array, triangle_index_array, source_side_sign):
    """반쪽의 새 정점을 원본 두 정점과 보간 비율로 반환한다."""
    signed_vertex_distances = vertex_position_array[:, 0].astype(float) * source_side_sign
    signed_vertex_distances[abs(signed_vertex_distances) <= SEAM_DISTANCE_LIMIT] = 0
    edge_vertex_lookup = {}
    interpolation_source_list = []
    clipped_triangle_list = []

    def register_cut_vertex(first_vertex_index, second_vertex_index):
        ordered_edge_key = tuple(sorted((first_vertex_index, second_vertex_index)))
        if ordered_edge_key not in edge_vertex_lookup:
            first_vertex_index, second_vertex_index = ordered_edge_key
            start_distance_value = signed_vertex_distances[first_vertex_index]
            end_distance_value = signed_vertex_distances[second_vertex_index]
            interpolation_ratio_value = (start_distance_value / (start_distance_value - end_distance_value)
                                         if first_vertex_index != second_vertex_index else 0)
            edge_vertex_lookup[ordered_edge_key] = len(interpolation_source_list)
            interpolation_source_list.append((first_vertex_index, second_vertex_index, interpolation_ratio_value))
        return edge_vertex_lookup[ordered_edge_key]

    for triangle_vertex_indices in triangle_index_array.tolist():
        if max(signed_vertex_distances[triangle_vertex_indices]) <= 0:
            continue
        polygon_vertex_list = []
        for corner_index_value, current_vertex_index in enumerate(triangle_vertex_indices):
            previous_vertex_index = triangle_vertex_indices[corner_index_value-1]
            if signed_vertex_distances[previous_vertex_index] * signed_vertex_distances[current_vertex_index] < 0:
                polygon_vertex_list.append(register_cut_vertex(previous_vertex_index, current_vertex_index))
            if signed_vertex_distances[current_vertex_index] >= 0:
                polygon_vertex_list.append(register_cut_vertex(current_vertex_index, current_vertex_index))
        for polygon_corner_index in range(2, len(polygon_vertex_list)):
            clipped_triangle_list.append([polygon_vertex_list[0], polygon_vertex_list[polygon_corner_index-1],
                                          polygon_vertex_list[polygon_corner_index]])
    if not clipped_triangle_list:
        raise ValueError("선택한 쪽에 복사할 면이 없습니다.")
    return interpolation_source_list, np.asarray(clipped_triangle_list)


def resolve_mirror_joints(studio_binary_model, mesh_node_index, active_joint_indices):
    skin_table_index = studio_binary_model.nodes[mesh_node_index]["skin"]
    joint_node_indices = studio_binary_model.document["skins"][skin_table_index]["joints"]
    joint_name_list = [studio_binary_model.nodes[node_table_index].get("name", "") for node_table_index in joint_node_indices]
    joint_pair_lookup = np.arange(len(joint_name_list))
    for joint_table_index in active_joint_indices:
        joint_name_text = joint_name_list[joint_table_index]
        if joint_name_text in CENTRAL_JOINT_NAMES:
            continue
        for source_side_prefix, target_side_prefix in BONE_SIDE_PREFIXES.items():
            if joint_name_text.startswith(source_side_prefix):
                target_joint_name = target_side_prefix + joint_name_text[len(source_side_prefix):]
                if joint_name_list.count(target_joint_name) == 1 and joint_name_list.count(joint_name_text) == 1:
                    joint_pair_lookup[joint_table_index] = joint_name_list.index(target_joint_name)
                    break
        else:
            raise ValueError(f"좌우 대응 본을 확인하세요. {joint_name_text}")
    return joint_pair_lookup


def mirror_skin_attributes(studio_binary_model, mesh_node_index, source_attribute_values,
                           interpolation_source_list, copied_vertex_indices):
    joint_index_array = source_attribute_values[VERTEX_JOINT_FIELD].astype(int)
    vertex_weight_array = source_attribute_values[VERTEX_WEIGHT_FIELD]
    joint_pair_lookup = resolve_mirror_joints(studio_binary_model, mesh_node_index,
                                              np.unique(joint_index_array[vertex_weight_array > 0]))
    source_joint_values = np.zeros((len(interpolation_source_list), 4), int)
    source_weight_values = np.zeros_like(source_joint_values, float)
    copied_vertex_set = set(copied_vertex_indices)
    for output_vertex_index, (first_vertex_index, second_vertex_index, blend_ratio_value) in enumerate(interpolation_source_list):
        weight_by_joint = {}
        for source_vertex_index, blend_factor_value in ((first_vertex_index, 1-blend_ratio_value),
                                                        (second_vertex_index, blend_ratio_value)):
            for joint_table_index, joint_weight_value in zip(joint_index_array[source_vertex_index],
                                                             vertex_weight_array[source_vertex_index]):
                if joint_weight_value * blend_factor_value <= 0:
                    continue
                target_joint_indices = [joint_table_index]
                if output_vertex_index not in copied_vertex_set:
                    target_joint_indices.append(joint_pair_lookup[joint_table_index])
                for target_joint_index in target_joint_indices:
                    weight_by_joint[target_joint_index] = (weight_by_joint.get(target_joint_index, 0)
                        + joint_weight_value * blend_factor_value / len(target_joint_indices))
        # 중심선에서 네 슬롯을 넘으면 좌우 쌍을 함께 남기거나 함께 제외한다.
        selected_joint_indices = []
        for joint_table_index in sorted(weight_by_joint, key=weight_by_joint.get, reverse=True):
            if joint_table_index in selected_joint_indices:
                continue
            paired_joint_index = joint_pair_lookup[joint_table_index]
            joint_slot_group = [joint_table_index]
            if output_vertex_index not in copied_vertex_set and paired_joint_index != joint_table_index:
                joint_slot_group.append(paired_joint_index)
            if len(selected_joint_indices) + len(joint_slot_group) <= 4:
                selected_joint_indices.extend(joint_slot_group)
        if not selected_joint_indices:
            raise ValueError("유효한 본 웨이트가 없습니다.")
        for slot_table_index, joint_table_index in enumerate(selected_joint_indices):
            source_joint_values[output_vertex_index, slot_table_index] = joint_table_index
            source_weight_values[output_vertex_index, slot_table_index] = weight_by_joint[joint_table_index]
    source_weight_values /= source_weight_values.sum(axis=1, keepdims=True)
    return {
        VERTEX_JOINT_FIELD: np.vstack((source_joint_values, joint_pair_lookup[source_joint_values[copied_vertex_indices]])),
        VERTEX_WEIGHT_FIELD: np.vstack((source_weight_values, source_weight_values[copied_vertex_indices])),
    }


def mirror_mesh_half(studio_binary_model, mesh_node_index, mesh_part_record, vertex_position_array,
                     triangle_index_array, source_side_sign):
    if type(source_side_sign) is not int or source_side_sign not in (-1, 1):
        raise ValueError("남길 쪽을 -1 또는 1로 선택하세요.")
    if protects_hair_geometry(studio_binary_model, mesh_node_index, mesh_part_record):
        raise ValueError("머리카락은 대칭 복사할 수 없습니다.")
    source_attribute_indices = mesh_part_record["attributes"]
    supported_attribute_fields = {VERTEX_POSITION_FIELD, VERTEX_NORMAL_FIELD, VERTEX_JOINT_FIELD,
                                  VERTEX_WEIGHT_FIELD, *MIRROR_EXTRA_ATTRIBUTES}
    if mesh_part_record.get("targets") or set(source_attribute_indices) - supported_attribute_fields:
        raise ValueError("모프 또는 추가 정점 속성이 있는 메시입니다.")
    interpolation_source_list, source_triangle_indices = cut_source_triangles(
        vertex_position_array, triangle_index_array, source_side_sign
    )
    first_vertex_indices, second_vertex_indices, blend_ratio_values = map(np.asarray, zip(*interpolation_source_list))
    source_position_values = vertex_position_array[first_vertex_indices].copy()
    seam_vertex_mask = (first_vertex_indices != second_vertex_indices) | (abs(source_position_values[:,0]) <= SEAM_DISTANCE_LIMIT)
    copied_vertex_indices = np.flatnonzero(~seam_vertex_mask)
    reflected_vertex_indices = np.arange(len(source_position_values))
    reflected_vertex_indices[copied_vertex_indices] = len(source_position_values) + np.arange(len(copied_vertex_indices))
    output_triangle_indices = np.vstack((source_triangle_indices, reflected_vertex_indices[source_triangle_indices[:, ::-1]]))
    source_attribute_values = {attribute_field_name: studio_binary_model.read_accessor_values(attribute_table_index)
                               for attribute_field_name, attribute_table_index in source_attribute_indices.items()}
    output_attribute_values = {}
    if VERTEX_JOINT_FIELD in source_attribute_values or VERTEX_WEIGHT_FIELD in source_attribute_values:
        output_attribute_values.update(mirror_skin_attributes(studio_binary_model, mesh_node_index,
                                        source_attribute_values, interpolation_source_list, copied_vertex_indices))
    for attribute_field_name in (VERTEX_POSITION_FIELD, *MIRROR_EXTRA_ATTRIBUTES):
        if attribute_field_name not in source_attribute_values:
            continue
        input_attribute_values = source_attribute_values[attribute_field_name]
        sampled_attribute_values = (input_attribute_values[first_vertex_indices] * (1-blend_ratio_values[:,None])
                                    + input_attribute_values[second_vertex_indices] * blend_ratio_values[:,None])
        output_attribute_values[attribute_field_name] = np.vstack((sampled_attribute_values, sampled_attribute_values[copied_vertex_indices]))
    output_position_values = output_attribute_values.pop(VERTEX_POSITION_FIELD)
    output_position_values[np.flatnonzero(seam_vertex_mask),0] = 0
    output_position_values[len(source_position_values):,0] *= -1
    for attribute_field_name, attribute_value_array in output_attribute_values.items():
        input_accessor_record = studio_binary_model.document["accessors"][source_attribute_indices[attribute_field_name]]
        source_attribute_indices[attribute_field_name] = studio_binary_model.append_accessor_values(
            attribute_value_array, input_accessor_record["type"], 5123 if attribute_field_name == VERTEX_JOINT_FIELD else 5126
        )
    mesh_part_record["indices"] = studio_binary_model.append_accessor_values(output_triangle_indices, GLB_SCALAR_FORMAT, 5125)
    return output_position_values, output_triangle_indices
