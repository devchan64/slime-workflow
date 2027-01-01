"""외부 URI가 없는 GLB 2.0만 편집한다. 원래 메시·텍스처·애니메이션은 유지한다."""

import json
import struct
import numpy as np
from scipy.spatial.transform import Rotation

GLB_HEADER_MAGIC = b"glTF"
GLB_JSON_CHUNK = b"JSON"
GLB_BINARY_CHUNK = b"BIN\x00"
GLB_DATA_TYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
GLB_ELEMENT_WIDTHS = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4, MAT4=16)
VERTEX_POSITION_FIELD = "POSITION"
VERTEX_NORMAL_FIELD = "NORMAL"
VERTEX_JOINT_FIELD = "JOINTS_0"
VERTEX_WEIGHT_FIELD = "WEIGHTS_0"
NODE_ROTATION_FIELD = "rotation"
NODE_POSITION_FIELD = "translation"
UNIT_QUATERNION_VALUES = [0, 0, 0, 1]
GLB_VECTOR_FORMAT = "VEC3"
GLB_MATRIX_FORMAT = "MAT4"
GLB_QUATERNION_FORMAT = "VEC4"
GLB_SCALAR_FORMAT = "SCALAR"


def checked_numeric_array(input_numeric_values, expected_array_shape):
    numeric_array_values = np.asarray(input_numeric_values, dtype=float)
    if numeric_array_values.shape != expected_array_shape or not np.isfinite(numeric_array_values).all():
        raise ValueError(f"유한한 좌표 {expected_array_shape}개가 필요합니다.")
    if np.max(np.abs(numeric_array_values)) > 10000:
        raise ValueError("작업 좌표 범위를 벗어났습니다.")
    return numeric_array_values


def encode_binary_chunk(chunk_type_code, chunk_byte_data, padding_byte_value):
    padded_byte_data = chunk_byte_data + padding_byte_value * (-len(chunk_byte_data) % 4)
    return struct.pack("<I4s", len(padded_byte_data), chunk_type_code) + padded_byte_data


def parse_binary_model(model_file_bytes, *, readonly=False):
    magic_header_value, format_version_number, model_file_length = struct.unpack_from("<4sII", model_file_bytes)
    if (magic_header_value, format_version_number, model_file_length) != (
        GLB_HEADER_MAGIC,
        2,
        len(model_file_bytes),
    ):
        raise ValueError("GLB 2.0 파일을 선택하세요.")
    json_byte_length, json_chunk_code = struct.unpack_from("<I4s", model_file_bytes, 12)
    binary_chunk_start = 20 + json_byte_length
    binary_byte_length, binary_chunk_code = struct.unpack_from("<I4s", model_file_bytes, binary_chunk_start)
    if (json_chunk_code, binary_chunk_code) != (
        GLB_JSON_CHUNK,
        GLB_BINARY_CHUNK,
    ) or binary_chunk_start + 8 + binary_byte_length != model_file_length:
        raise ValueError("내장 바이너리 청크가 필요합니다.")
    model_document_data = json.loads(model_file_bytes[20:binary_chunk_start])
    if len(model_document_data["buffers"]) != 1 or any(
        "uri" in source_file_record
        for source_file_record in model_document_data["buffers"] + model_document_data.get("images", [])
    ):
        raise ValueError("외부 파일을 참조할 수 없습니다.")
    if model_document_data.get("extensionsRequired"):
        raise ValueError("필수 확장 없이 내보낸 GLB만 편집할 수 있습니다.")
    data = memoryview(model_file_bytes)[binary_chunk_start + 8 :]
    return StudioBinaryModel(model_document_data, data.toreadonly() if readonly else bytearray(data))


class StudioBinaryModel:
    def __init__(self, model_document_data=None, binary_buffer_data=None):
        self.document = model_document_data or dict(
            asset=dict(version="2.0"),
            nodes=[],
            meshes=[],
            accessors=[],
            bufferViews=[],
            buffers=[dict(byteLength=0)],
            scenes=[dict(nodes=[])],
            scene=0,
        )
        self.binary = binary_buffer_data or bytearray()
        self.nodes = self.document["nodes"]
        self.meshes = self.document["meshes"]
        self.rebuild_parent_lookup()

    def rebuild_parent_lookup(self):
        self.parents = {}
        self.names = {}
        for node_table_index, model_node_record in enumerate(self.nodes):
            if "matrix" in model_node_record:
                raise ValueError("행렬 노드는 이동·회전·크기로 변환 후 불러오세요.")
            if model_node_record.get("name"):
                self.names[model_node_record["name"]] = node_table_index
            for child_node_index in model_node_record.get("children", []):
                if child_node_index in self.parents or not 0 <= child_node_index < len(self.nodes):
                    raise ValueError("잘못된 본 연결입니다.")
                self.parents[child_node_index] = node_table_index
        self.order = []
        pending_node_indices = [
            node_table_index
            for node_table_index in range(len(self.nodes))
            if node_table_index not in self.parents
        ]
        while pending_node_indices:
            parent_node_index = pending_node_indices.pop()
            self.order.append(parent_node_index)
            pending_node_indices.extend(self.nodes[parent_node_index].get("children", []))
        if len(self.order) != len(self.nodes):
            raise ValueError("순환하는 본 연결입니다.")

    def append_model_node(self, node_display_name, parent_node_index=None, **node_property_values):
        if (
            not isinstance(node_display_name, str)
            or not node_display_name.strip()
            or any(existing_node_data.get("name") == node_display_name for existing_node_data in self.nodes)
        ):
            raise ValueError("중복되지 않는 노드 이름을 입력하세요.")
        new_node_index = len(self.nodes)
        parent_node_record = (
            self.document["scenes"][self.document.get("scene", 0)]
            if parent_node_index is None
            else self.nodes[parent_node_index]
        )
        child_list_field = "nodes" if parent_node_index is None else "children"
        parent_node_record.setdefault(child_list_field, []).append(new_node_index)
        self.nodes.append(dict(name=node_display_name, **node_property_values))
        return new_node_index

    def read_accessor_values(self, accessor_table_index):
        accessor_data_record = self.document["accessors"][accessor_table_index]
        if "sparse" in accessor_data_record:
            raise ValueError("희소 정점 데이터는 지원하지 않습니다.")
        buffer_view_record = self.document["bufferViews"][accessor_data_record["bufferView"]]
        scalar_data_type = np.dtype(GLB_DATA_TYPES[accessor_data_record["componentType"]])
        row_byte_length = GLB_ELEMENT_WIDTHS[accessor_data_record["type"]] * scalar_data_type.itemsize
        row_stride_length = buffer_view_record.get("byteStride", row_byte_length)
        data_start_offset = accessor_data_record.get("byteOffset", 0)
        accessor_row_count = accessor_data_record["count"]
        if (
            not 0 < accessor_row_count <= 6000000
            or row_stride_length < row_byte_length
            or data_start_offset < 0
            or (
                data_start_offset + (accessor_row_count - 1) * row_stride_length + row_byte_length
                > buffer_view_record["byteLength"]
            )
        ):
            raise ValueError("정점 데이터의 길이가 잘못되었습니다.")
        raw_vertex_array = np.ndarray(
            (accessor_row_count, row_byte_length // scalar_data_type.itemsize),
            dtype=scalar_data_type,
            buffer=self.binary,
            offset=buffer_view_record.get("byteOffset", 0) + data_start_offset,
            strides=(row_stride_length, scalar_data_type.itemsize),
        ).copy()
        if accessor_data_record.get("normalized"):
            return np.maximum(-1, raw_vertex_array.astype(float) / np.iinfo(scalar_data_type).max)
        if not np.isfinite(raw_vertex_array).all():
            raise ValueError("유한하지 않은 GLB 좌표입니다.")
        return raw_vertex_array

    def append_accessor_values(
        self, input_numeric_values, element_type_name, scalar_type_code=5126, include_value_bounds=False
    ):
        typed_numeric_values = np.asarray(input_numeric_values, dtype=GLB_DATA_TYPES[scalar_type_code]).reshape(
            -1, GLB_ELEMENT_WIDTHS[element_type_name]
        )
        if not len(typed_numeric_values) or not np.isfinite(typed_numeric_values).all():
            raise ValueError("저장할 정점이나 키를 확인하세요.")
        self.binary.extend(bytes(-len(self.binary) % 4))
        buffer_view_table = self.document["bufferViews"]
        buffer_view_table.append(
            dict(buffer=0, byteOffset=len(self.binary), byteLength=typed_numeric_values.nbytes)
        )
        self.binary.extend(typed_numeric_values.tobytes())
        accessor_data_record = dict(
            bufferView=len(buffer_view_table) - 1,
            count=len(typed_numeric_values),
            componentType=scalar_type_code,
            type=element_type_name,
        )
        if include_value_bounds:
            accessor_data_record.update(
                min=[column.min().item() for column in typed_numeric_values.T],
                max=[column.max().item() for column in typed_numeric_values.T],
            )
        self.document["accessors"].append(accessor_data_record)
        return len(self.document["accessors"]) - 1

    def collect_mesh_parts(self):
        for mesh_node_index, model_node_record in enumerate(self.nodes):
            if "mesh" not in model_node_record:
                continue
            for mesh_part_record in self.meshes[model_node_record["mesh"]]["primitives"]:
                if mesh_part_record.get("mode", 4) != 4 or "indices" not in mesh_part_record:
                    raise ValueError("인덱스가 있는 삼각형 메시가 필요합니다.")
                vertex_position_array = self.read_accessor_values(
                    mesh_part_record["attributes"][VERTEX_POSITION_FIELD]
                )
                triangle_index_array = self.read_accessor_values(mesh_part_record["indices"]).reshape(-1, 3)
                if triangle_index_array.dtype.kind != "u" or triangle_index_array.max() >= len(
                    vertex_position_array
                ):
                    raise ValueError("삼각형 인덱스 범위 오류입니다.")
                yield mesh_node_index, mesh_part_record, vertex_position_array, triangle_index_array

    def default_local_transforms(self):
        local_position_array = np.array(
            [model_node_item.get(NODE_POSITION_FIELD, [0, 0, 0]) for model_node_item in self.nodes], float
        )
        local_rotation_array = Rotation.from_quat(
            [model_node_item.get(NODE_ROTATION_FIELD, UNIT_QUATERNION_VALUES) for model_node_item in self.nodes]
        ).as_matrix()
        return local_position_array, local_rotation_array

    def calculate_world_transforms(self, local_position_array=None, local_rotation_array=None):
        if local_position_array is None:
            local_position_array, local_rotation_array = self.default_local_transforms()
        world_transform_array = np.broadcast_to(np.eye(4), (*local_position_array.shape[:-1], 4, 4)).copy()
        world_transform_array[..., :3, 3] = local_position_array
        world_transform_array[..., :3, :3] = (
            local_rotation_array
            * np.array([model_node_item.get("scale", [1, 1, 1]) for model_node_item in self.nodes])[:, None, :]
        )
        for child_node_index in self.order:
            if child_node_index in self.parents:
                world_transform_array[..., child_node_index, :, :] = (
                    world_transform_array[..., self.parents[child_node_index], :, :]
                    @ world_transform_array[..., child_node_index, :, :]
                )
        return world_transform_array

    def calculate_vertex_matrices(self, mesh_node_index, mesh_part_record, world_transform_array):
        model_node_record = self.nodes[mesh_node_index]
        if "skin" not in model_node_record:
            return world_transform_array[mesh_node_index][None]
        skin_data_record = self.document["skins"][model_node_record["skin"]]
        inverse_bind_matrices = (
            self.read_accessor_values(skin_data_record["inverseBindMatrices"])
            .reshape(-1, 4, 4)
            .transpose(0, 2, 1)
        )
        skin_transform_array = world_transform_array[skin_data_record["joints"]] @ inverse_bind_matrices
        joint_index_array = self.read_accessor_values(mesh_part_record["attributes"][VERTEX_JOINT_FIELD])
        vertex_weight_array = self.read_accessor_values(mesh_part_record["attributes"][VERTEX_WEIGHT_FIELD])
        if np.any(vertex_weight_array < 0) or not np.allclose(vertex_weight_array.sum(1), 1, atol=0.001):
            raise ValueError("웨이트를 정규화해야 합니다.")
        return np.einsum("ij,ijkl->ikl", vertex_weight_array, skin_transform_array[joint_index_array])

    def serialize_binary_model(self):
        self.document["buffers"][0]["byteLength"] = len(self.binary)
        model_json_bytes = json.dumps(self.document, allow_nan=False, separators=(",", ":")).encode()
        json_chunk = encode_binary_chunk(GLB_JSON_CHUNK, model_json_bytes, b" ")
        padding = bytes(-len(self.binary) % 4)
        binary_size = len(self.binary) + len(padding)
        binary_header = struct.pack("<I4s", binary_size, GLB_BINARY_CHUNK)
        file_size = 12 + len(json_chunk) + len(binary_header) + binary_size
        header = struct.pack("<4sII", GLB_HEADER_MAGIC, 2, file_size)
        return b"".join((header, json_chunk, binary_header, self.binary, padding))
