"""메시 생성, 국소 편집과 스킨 바인딩. 호출자는 변경한 GLB를 새 리비전으로 저장한다."""

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from .contract import HUMANOID_BONE_NAMES, HUMANOID_PARENT_INDICES, HAND_CENTER_NAMES, WEAPON_NODE_NAMES
from .geometry import (
    StudioBinaryModel,
    VERTEX_POSITION_FIELD,
    VERTEX_NORMAL_FIELD,
    VERTEX_JOINT_FIELD,
    VERTEX_WEIGHT_FIELD,
    GLB_VECTOR_FORMAT,
    GLB_QUATERNION_FORMAT,
    GLB_SCALAR_FORMAT,
    GLB_MATRIX_FORMAT,
    checked_numeric_array,
)
from .symmetry import MIRROR_SOURCE_FIELD, mirror_mesh_half, protects_hair_geometry
from .trajectory import normalize_vector_rows, rotate_between_vectors

MORPH_NAMES = "targetNames"

MODEL_EDIT_OPERATIONS = dict(
    add="primitive",
    sculpt="sculpt",
    mirror="mirror",
    weight="weight",
    pose="pose",
    reduce="reduce",
    bone="bone",
    bind="bind",
    equip="equip",
    material="material",
)
PRIMITIVE_SHAPE_NAMES = ("box", "sphere")
DEFAULT_BODY_JOINTS = np.array(
    [
        [0, 0.87, 0],
        [0.09, 0.82, 0],
        [-0.09, 0.82, 0],
        [0, 1, 0],
        [0.09, 0.46, 0.03],
        [-0.09, 0.46, 0.03],
        [0, 1.12, 0],
        [0.09, 0.08, 0],
        [-0.09, 0.08, 0],
        [0, 1.26, 0],
        [0.09, 0.05, 0.15],
        [-0.09, 0.05, 0.15],
        [0, 1.4, 0],
        [0.08, 1.33, 0],
        [-0.08, 1.33, 0],
        [0, 1.52, 0],
        [0.19, 1.32, 0],
        [-0.19, 1.32, 0],
        [0.37, 1.1, 0],
        [-0.37, 1.1, 0],
        [0.47, 0.9, 0.06],
        [-0.47, 0.9, 0.06],
    ]
)
MAXIMUM_MODEL_TRIANGLES = 500000
DEFAULT_SURFACE_COLOR = [0.4, 0.55, 0.7, 1]


def calculate_vertex_normals(vertex_position_array, triangle_index_array):
    triangle_vertex_values = vertex_position_array[triangle_index_array]
    triangle_face_normals = np.cross(
        triangle_vertex_values[:, 1] - triangle_vertex_values[:, 0],
        triangle_vertex_values[:, 2] - triangle_vertex_values[:, 0],
    )
    vertex_normal_values = np.zeros_like(vertex_position_array, dtype=float)
    for corner_column_index in range(3):
        np.add.at(vertex_normal_values, triangle_index_array[:, corner_column_index], triangle_face_normals)
    vertex_normal_values[np.linalg.norm(vertex_normal_values, axis=1) < 1.0e-9] = [0, 1, 0]
    return normalize_vector_rows(vertex_normal_values)


def build_primitive_arrays(primitive_shape_name, primitive_size_values):
    if primitive_shape_name == PRIMITIVE_SHAPE_NAMES[0]:
        unit_cube_positions = np.array(
            [
                [box_corner_x, box_corner_y, box_corner_z]
                for box_corner_x in [-1.0, 1.0]
                for box_corner_y in [-1.0, 1.0]
                for box_corner_z in [-1.0, 1.0]
            ]
        )
        cube_face_indices = np.array(
            [
                [0, 1, 3],
                [0, 3, 2],
                [4, 6, 7],
                [4, 7, 5],
                [0, 4, 5],
                [0, 5, 1],
                [2, 3, 7],
                [2, 7, 6],
                [0, 2, 6],
                [0, 6, 4],
                [1, 5, 7],
                [1, 7, 3],
            ]
        )
        return unit_cube_positions[cube_face_indices].reshape(-1, 3) * primitive_size_values / 2, np.arange(
            36
        ).reshape(-1, 3)
    if primitive_shape_name != PRIMITIVE_SHAPE_NAMES[1]:
        raise ValueError("상자와 구체만 지원합니다.")
    sphere_vertex_rows = [[0, 1, 0]]
    sphere_triangle_rows = []
    for layer_row_index in range(1, 12):
        vertical_angle_value = np.pi * layer_row_index / 12
        for slice_column_index in range(20):
            lateral_angle_value = np.pi * slice_column_index / 10
            sphere_vertex_rows.append(
                [
                    np.sin(vertical_angle_value) * np.cos(lateral_angle_value),
                    np.cos(vertical_angle_value),
                    np.sin(vertical_angle_value) * np.sin(lateral_angle_value),
                ]
            )
            first_column_index = (layer_row_index - 1) * 20 + 1 + slice_column_index
            next_column_index = (layer_row_index - 1) * 20 + 1 + (slice_column_index + 1) % 20
            if layer_row_index == 1:
                sphere_triangle_rows.append([0, next_column_index, first_column_index])
            else:
                sphere_triangle_rows.extend(
                    [
                        [first_column_index - 20, next_column_index - 20, first_column_index],
                        [next_column_index - 20, next_column_index, first_column_index],
                    ]
                )
            if layer_row_index == 11:
                sphere_triangle_rows.append([first_column_index, next_column_index, 221])
    sphere_vertex_rows.append([0, -1, 0])
    return np.array(sphere_vertex_rows) * primitive_size_values / 2, np.array(sphere_triangle_rows)


def append_mesh_geometry(
    studio_binary_model,
    mesh_display_name,
    vertex_position_array,
    triangle_index_array,
    material_color_values,
    parent_node_index=None,
):
    if len(checked_numeric_array(material_color_values, (4,))) != 4 or not all(
        0 <= color_channel_value <= 1 for color_channel_value in material_color_values
    ):
        raise ValueError("재질 색상은 0~1 사이의 RGBA입니다.")
    material_record_list = studio_binary_model.document.setdefault("materials", [])
    material_record_list.append(
        dict(
            pbrMetallicRoughness=dict(
                baseColorFactor=material_color_values, metallicFactor=0.15, roughnessFactor=0.65
            )
        )
    )
    attribute_record_data = {
        VERTEX_POSITION_FIELD: studio_binary_model.append_accessor_values(
            vertex_position_array, GLB_VECTOR_FORMAT, include_value_bounds=True
        ),
        VERTEX_NORMAL_FIELD: studio_binary_model.append_accessor_values(
            calculate_vertex_normals(vertex_position_array, triangle_index_array), GLB_VECTOR_FORMAT
        ),
    }
    triangle_accessor_index = studio_binary_model.append_accessor_values(
        triangle_index_array, GLB_SCALAR_FORMAT, 5125
    )
    studio_binary_model.meshes.append(
        dict(
            name=mesh_display_name,
            primitives=[
                dict(
                    attributes=attribute_record_data,
                    indices=triangle_accessor_index,
                    material=len(material_record_list) - 1,
                )
            ],
        )
    )
    return studio_binary_model.append_model_node(
        mesh_display_name, parent_node_index, mesh=len(studio_binary_model.meshes) - 1
    )


def add_default_equipment(studio_binary_model):
    if any(required_node_name in studio_binary_model.names for required_node_name in WEAPON_NODE_NAMES):
        raise ValueError("이미 무기 노드가 있습니다. 기존 파지점을 편집하세요.")
    for hand_bone_name, center_node_name in zip(HUMANOID_BONE_NAMES[20:], HAND_CENTER_NAMES):
        if center_node_name not in studio_binary_model.names:
            studio_binary_model.append_model_node(
                center_node_name, studio_binary_model.names[hand_bone_name], translation=[0, -0.045, 0.035]
            )
    studio_binary_model.rebuild_parent_lookup()
    weapon_root_index = studio_binary_model.append_model_node(
        WEAPON_NODE_NAMES[0], studio_binary_model.names[HAND_CENTER_NAMES[1]]
    )
    for socket_display_name, local_length_value in zip(WEAPON_NODE_NAMES[1:], [-0.135, 0, 1.2, 0.06]):
        studio_binary_model.append_model_node(
            socket_display_name, weapon_root_index, translation=[0, 0, local_length_value]
        )
    for part_display_name, part_size_values, part_center_depth, part_color_values in [
        ("Hilt", [0.035, 0.035, 0.26], -0.07, [0.21, 0.09, 0.045, 1]),
        ("Guard", [0.32, 0.04, 0.04], 0.06, [0.78, 0.42, 0.12, 1]),
        ("Blade", [0.06, 0.014, 1.12], 0.64, [0.65, 0.76, 0.88, 1]),
    ]:
        vertex_position_array, triangle_index_array = build_primitive_arrays(
            PRIMITIVE_SHAPE_NAMES[0], np.array(part_size_values)
        )
        append_mesh_geometry(
            studio_binary_model,
            part_display_name,
            vertex_position_array + [0, 0, part_center_depth],
            triangle_index_array,
            part_color_values,
            weapon_root_index,
        )


def bind_character_meshes(studio_binary_model, rest_joints=DEFAULT_BODY_JOINTS, weight_provider=None):
    if studio_binary_model.document.get("skins"):
        raise ValueError("기존 스킨은 웨이트 편집을 이용하세요.")
    if not any(required_node_name in studio_binary_model.names for required_node_name in HUMANOID_BONE_NAMES):
        body_node_indices = []
        for bone_table_index, bone_display_name in enumerate(HUMANOID_BONE_NAMES):
            parent_body_index = HUMANOID_PARENT_INDICES[bone_table_index]
            local_joint_position = rest_joints[bone_table_index].copy()
            if parent_body_index >= 0:
                local_joint_position -= rest_joints[parent_body_index]
            body_node_indices.append(
                studio_binary_model.append_model_node(
                    bone_display_name,
                    body_node_indices[parent_body_index] if parent_body_index >= 0 else None,
                    translation=local_joint_position.tolist(),
                )
            )
        studio_binary_model.rebuild_parent_lookup()
    body_node_indices = [
        studio_binary_model.names[required_node_name] for required_node_name in HUMANOID_BONE_NAMES
    ]
    world_default_matrices = studio_binary_model.calculate_world_transforms()
    body_rest_matrices = world_default_matrices[body_node_indices]
    inverse_bind_matrices = np.linalg.inv(body_rest_matrices).transpose(0, 2, 1)
    studio_binary_model.document["skins"] = [
        dict(
            joints=body_node_indices,
            skeleton=body_node_indices[0],
            inverseBindMatrices=studio_binary_model.append_accessor_values(
                inverse_bind_matrices, GLB_MATRIX_FORMAT
            ),
        )
    ]
    joint_search_tree = cKDTree(body_rest_matrices[:, :3, 3])
    for mesh_node_index, mesh_part_record, vertex_position_array, _ in studio_binary_model.collect_mesh_parts():
        if (
            not np.allclose(world_default_matrices[mesh_node_index], np.eye(4))
            or mesh_node_index in studio_binary_model.parents
        ):
            raise ValueError("자동 바인딩은 월드 변환을 적용한 루트 메시를 사용하세요.")
        if weight_provider:
            nearest_joint_indices, nearest_joint_weights = weight_provider(
                studio_binary_model.nodes[mesh_node_index]["name"], vertex_position_array, rest_joints
            )
        else:
            nearest_joint_distances, nearest_joint_indices = joint_search_tree.query(vertex_position_array, k=4)
            nearest_joint_weights = np.exp(-32 * (nearest_joint_distances - nearest_joint_distances[:, :1]))
            nearest_joint_weights /= nearest_joint_weights.sum(axis=1, keepdims=True)
        mesh_part_record["attributes"][VERTEX_JOINT_FIELD] = studio_binary_model.append_accessor_values(
            nearest_joint_indices, GLB_QUATERNION_FORMAT, 5123
        )
        mesh_part_record["attributes"][VERTEX_WEIGHT_FIELD] = studio_binary_model.append_accessor_values(
            nearest_joint_weights, GLB_QUATERNION_FORMAT
        )
        studio_binary_model.nodes[mesh_node_index]["skin"] = 0


def create_humanoid_model():
    studio_binary_model = StudioBinaryModel()
    combined_vertex_rows, combined_triangle_rows = [], []
    for body_joint_index, parent_joint_index in enumerate(HUMANOID_PARENT_INDICES):
        if parent_joint_index < 0:
            continue
        bone_start_position = DEFAULT_BODY_JOINTS[parent_joint_index]
        bone_end_position = DEFAULT_BODY_JOINTS[body_joint_index]
        bone_length_value = np.linalg.norm(bone_end_position - bone_start_position)
        cross_section_width = 0.26 if body_joint_index in (3, 6, 9) else 0.102
        if body_joint_index == 15:
            cross_section_width = 0.19
        local_vertex_rows, local_triangle_rows = build_primitive_arrays(
            PRIMITIVE_SHAPE_NAMES[1],
            np.array([cross_section_width, bone_length_value + 0.09, cross_section_width * 0.83]),
        )
        bone_direction_matrix = rotate_between_vectors(
            np.array([0.0, 1.0, 0.0]), bone_end_position - bone_start_position
        )
        combined_triangle_rows.append(local_triangle_rows + sum(map(len, combined_vertex_rows)))
        combined_vertex_rows.append(
            local_vertex_rows @ bone_direction_matrix.T + (bone_start_position + bone_end_position) / 2
        )
    append_mesh_geometry(
        studio_binary_model,
        "Body",
        np.vstack(combined_vertex_rows),
        np.vstack(combined_triangle_rows),
        DEFAULT_SURFACE_COLOR,
    )
    bind_character_meshes(studio_binary_model)
    add_default_equipment(studio_binary_model)
    studio_binary_model.rebuild_parent_lookup()
    return studio_binary_model


def replace_weight_region(
    studio_binary_model, mesh_node_index, mesh_part_record, brush_strength_values, target_bone_name
):
    skin_table_index = studio_binary_model.nodes[mesh_node_index]["skin"]
    skin_joint_list = studio_binary_model.document["skins"][skin_table_index]["joints"]
    target_joint_index = skin_joint_list.index(studio_binary_model.names[target_bone_name])
    attribute_table_data = mesh_part_record["attributes"]
    joint_index_array = studio_binary_model.read_accessor_values(attribute_table_data[VERTEX_JOINT_FIELD])
    vertex_weight_array = studio_binary_model.read_accessor_values(
        attribute_table_data[VERTEX_WEIGHT_FIELD]
    ).astype(float)
    affected_vertex_ids = np.flatnonzero(brush_strength_values > 0)
    for vertex_row_index in affected_vertex_ids:
        selected_joint_slots = joint_index_array[vertex_row_index]
        selected_weight_slots = vertex_weight_array[vertex_row_index]
        target_slot_index = (
            int(np.argmax(selected_joint_slots == target_joint_index))
            if target_joint_index in selected_joint_slots
            else int(np.argmin(selected_weight_slots))
        )
        if selected_joint_slots[target_slot_index] != target_joint_index:
            selected_joint_slots[target_slot_index] = target_joint_index
            selected_weight_slots[target_slot_index] = 0
        selected_weight_slots *= 1 - brush_strength_values[vertex_row_index]
        selected_weight_slots[target_slot_index] += brush_strength_values[vertex_row_index]
        selected_weight_slots /= selected_weight_slots.sum()
    attribute_table_data[VERTEX_JOINT_FIELD] = studio_binary_model.append_accessor_values(
        joint_index_array, GLB_QUATERNION_FORMAT, 5123
    )
    attribute_table_data[VERTEX_WEIGHT_FIELD] = studio_binary_model.append_accessor_values(
        vertex_weight_array, GLB_QUATERNION_FORMAT
    )


def simplify_mesh_part(
    studio_binary_model, mesh_part_record, vertex_position_array, triangle_index_array, cell_size_metres
):
    # 같은 정점 셀에서 대표 정점의 UV와 웨이트를 함께 이동한다. 무너진 면·중복 면을 제외한다.
    if not 0.00001 <= cell_size_metres <= 0.1 or mesh_part_record.get("targets"):
        raise ValueError("모프가 없는 메시와 0.01~100mm 셀을 사용하세요.")
    _, kept_vertex_indices, cluster_vertex_indices = np.unique(
        np.rint(vertex_position_array / cell_size_metres), axis=0, return_index=True, return_inverse=True
    )
    reduced_triangle_rows = cluster_vertex_indices[triangle_index_array]
    reduced_triangle_rows = reduced_triangle_rows[
        np.all(np.diff(np.sort(reduced_triangle_rows, axis=1), axis=1) > 0, axis=1)
    ]
    reduced_triangle_rows = np.unique(reduced_triangle_rows, axis=0)
    if not len(reduced_triangle_rows) or len(reduced_triangle_rows) >= len(triangle_index_array):
        raise ValueError("보존할 면이 없거나 감소하지 않았습니다. 다른 셀 크기를 지정하세요.")
    for attribute_field_name, accessor_table_index in list(mesh_part_record["attributes"].items()):
        if attribute_field_name in (VERTEX_NORMAL_FIELD, VERTEX_POSITION_FIELD):
            continue
        source_vertex_values = studio_binary_model.read_accessor_values(accessor_table_index)
        accessor_element_type = studio_binary_model.document["accessors"][accessor_table_index]["type"]
        mesh_part_record["attributes"][attribute_field_name] = studio_binary_model.append_accessor_values(
            source_vertex_values[kept_vertex_indices],
            accessor_element_type,
            5123 if attribute_field_name == VERTEX_JOINT_FIELD else 5126,
        )
    mesh_part_record["indices"] = studio_binary_model.append_accessor_values(
        reduced_triangle_rows, GLB_SCALAR_FORMAT, 5125
    )
    return vertex_position_array[kept_vertex_indices], reduced_triangle_rows


def edit_mesh_surface(studio_binary_model, model_edit_request, edit_operation_name):
    selected_mesh_index = model_edit_request["part"]
    if type(selected_mesh_index) is not int or selected_mesh_index < 0:
        raise ValueError("메시 번호는 0 이상 정수입니다.")
    mesh_node_index, mesh_part_record, vertex_position_array, triangle_index_array = list(
        studio_binary_model.collect_mesh_parts()
    )[selected_mesh_index]
    if edit_operation_name in (MODEL_EDIT_OPERATIONS["mirror"], MODEL_EDIT_OPERATIONS["reduce"]):
        from .topology import QUAD_DATA

        mesh_part_record.get("extras", {}).pop(QUAD_DATA, None)
    if edit_operation_name == MODEL_EDIT_OPERATIONS["mirror"]:
        vertex_position_array, triangle_index_array = mirror_mesh_half(
            studio_binary_model, mesh_node_index, mesh_part_record, vertex_position_array,
            triangle_index_array, model_edit_request.get(MIRROR_SOURCE_FIELD),
        )
    elif edit_operation_name == MODEL_EDIT_OPERATIONS["reduce"]:
        vertex_position_array, triangle_index_array = simplify_mesh_part(
            studio_binary_model,
            mesh_part_record,
            vertex_position_array,
            triangle_index_array,
            float(model_edit_request["cell"]),
        )
    elif edit_operation_name == MODEL_EDIT_OPERATIONS["material"]:
        surface_color_values = checked_numeric_array(model_edit_request["color"], (4,))
        if np.any((surface_color_values < 0) | (surface_color_values > 1)):
            raise ValueError("색상은 0~1 범위입니다.")
        material_record_list = studio_binary_model.document.setdefault("materials", [])
        material_record_list.append(
            dict(pbrMetallicRoughness=dict(baseColorFactor=surface_color_values.tolist(), metallicFactor=0))
        )
        mesh_part_record["material"] = len(material_record_list) - 1
        return
    else:
        brush_center_point = checked_numeric_array(model_edit_request["center"], (3,))
        brush_radius_metres = float(model_edit_request["radius"])
        if not 0 < brush_radius_metres <= 5:
            raise ValueError("브러시 반경을 확인하세요.")
        brush_strength_values = (
            np.maximum(
                0, 1 - np.linalg.norm(vertex_position_array - brush_center_point, axis=1) / brush_radius_metres
            )
            ** 2
        )
        if not np.any(brush_strength_values):
            raise ValueError("반경 안에 정점이 없습니다.")
        if edit_operation_name == MODEL_EDIT_OPERATIONS["weight"]:
            paint_strength_value = float(model_edit_request["strength"])
            if not 0 < paint_strength_value <= 1:
                raise ValueError("웨이트 강도는 0 초과 1 이하입니다.")
            return replace_weight_region(
                studio_binary_model,
                mesh_node_index,
                mesh_part_record,
                brush_strength_values * paint_strength_value,
                model_edit_request["bone"],
            )
        vertex_position_array += brush_strength_values[:, None] * checked_numeric_array(
            model_edit_request["delta"], (3,)
        )
    for attribute_field_name, attribute_value_array in (
        (VERTEX_POSITION_FIELD, vertex_position_array),
        (VERTEX_NORMAL_FIELD, calculate_vertex_normals(vertex_position_array, triangle_index_array)),
    ):
        mesh_part_record["attributes"][attribute_field_name] = studio_binary_model.append_accessor_values(
            attribute_value_array,
            GLB_VECTOR_FORMAT,
            include_value_bounds=attribute_field_name == VERTEX_POSITION_FIELD,
        )


def edit_studio_model(studio_binary_model, model_edit_request):
    from . import mannequin

    edit_operation_name = model_edit_request["operation"]
    if edit_operation_name == MODEL_EDIT_OPERATIONS["add"]:
        size_vector_values = checked_numeric_array(model_edit_request["size"], (3,))
        if np.min(size_vector_values) <= 0:
            raise ValueError("크기는 양수입니다.")
        position_vector_values = checked_numeric_array(model_edit_request["position"], (3,))
        vertex_position_array, triangle_index_array = build_primitive_arrays(
            model_edit_request["shape"], size_vector_values
        )
        append_mesh_geometry(
            studio_binary_model,
            model_edit_request["name"],
            vertex_position_array + position_vector_values,
            triangle_index_array,
            model_edit_request.get("color", DEFAULT_SURFACE_COLOR),
        )
    elif edit_operation_name == MODEL_EDIT_OPERATIONS["pose"]:
        selected_node_record = studio_binary_model.nodes[studio_binary_model.names[model_edit_request["node"]]]
        if "position" in model_edit_request:
            selected_node_record["translation"] = checked_numeric_array(
                model_edit_request["position"], (3,)
            ).tolist()
        if "degrees" in model_edit_request:
            selected_node_record["rotation"] = (
                Rotation.from_euler(
                    "xyz", checked_numeric_array(model_edit_request["degrees"], (3,)), degrees=True
                )
                .as_quat()
                .tolist()
            )
    elif edit_operation_name == MODEL_EDIT_OPERATIONS["bone"]:
        if model_edit_request["name"] in studio_binary_model.names:
            raise ValueError("이미 있는 본 이름입니다.")
        parent_node_index = (
            studio_binary_model.names[model_edit_request["parent"]]
            if model_edit_request.get("parent")
            else None
        )
        studio_binary_model.append_model_node(
            model_edit_request["name"],
            parent_node_index,
            translation=checked_numeric_array(model_edit_request["position"], (3,)).tolist(),
        )
    elif edit_operation_name == mannequin.BIND:
        mannequin.bind(studio_binary_model, model_edit_request)
    elif edit_operation_name == MODEL_EDIT_OPERATIONS["bind"]:
        bind_character_meshes(studio_binary_model)
    elif edit_operation_name == MODEL_EDIT_OPERATIONS["equip"]:
        add_default_equipment(studio_binary_model)
    elif edit_operation_name in MODEL_EDIT_OPERATIONS.values():
        edit_mesh_surface(studio_binary_model, model_edit_request, edit_operation_name)
    else:
        raise ValueError("알 수 없는 모델 편집 명령입니다.")
    studio_binary_model.rebuild_parent_lookup()


def inspect_model_structure(studio_binary_model, *, triangle_limit=None):
    if triangle_limit is None:
        triangle_limit = MAXIMUM_MODEL_TRIANGLES
    mesh_parts_summary = [
        dict(
            node=mesh_node_index,
            name=studio_binary_model.nodes[mesh_node_index].get("name", str(mesh_node_index)),
            hairProtected=protects_hair_geometry(studio_binary_model, mesh_node_index, mesh_part_record),
            vertices=len(vertex_position_values),
            triangles=len(mesh_triangle_indices),
            center=((vertex_position_values.min(0) + vertex_position_values.max(0)) / 2).tolist(),
        )
        for mesh_node_index, mesh_part_record, vertex_position_values, mesh_triangle_indices in studio_binary_model.collect_mesh_parts()
    ]
    triangle_count_total = sum(mesh_part_data["triangles"] for mesh_part_data in mesh_parts_summary)
    if not 0 < triangle_count_total <= triangle_limit:
        raise ValueError(f"삼각형 수가 1~{triangle_limit:,}개인 모델을 사용하세요.")
    return dict(
        parts=mesh_parts_summary,
        morphNames=sorted({
            name
            for mesh in studio_binary_model.document.get("meshes", [])
            if isinstance(mesh.get("extras"), dict)
            for names in [mesh["extras"].get(MORPH_NAMES)]
            if isinstance(names, list) and any(
                len(primitive.get("targets", [])) == len(names)
                for primitive in mesh.get("primitives", [])
            )
            for name in names if isinstance(name, str)
        }),
        triangles=triangle_count_total,
        nodes=[
            dict(
                name=model_node_item.get("name", ""),
                position=model_node_item.get("translation", [0, 0, 0]),
                rotation=model_node_item.get("rotation", [0, 0, 0, 1]),
                parent=studio_binary_model.parents.get(node_table_index),
            )
            for node_table_index, model_node_item in enumerate(studio_binary_model.nodes)
        ],
        skins=len(studio_binary_model.document.get("skins", [])),
    )
