"""r27.32의 구강, 얼굴, 눈꺼풀과 표정 데이터를 유지하며 독립 안구의 중심을 맞춘다."""

import hashlib
import numpy as np
from . import appearance, display_glb, geometry, mannequin_socket, ocular_rig, surface

SOURCE_HASH = "eeb53dda4cf525ce6fff8f078026a588a9a59d2eb0866318933b7e6894e320bc"
CENTER = (0.032, 0.82968, 0.046)
RADIUS = 0.0211
IRIS_RADIUS = 0.0099
JOINTS = "joints"


def build(source, *, center=CENTER, radius=RADIUS, iris_radius=IRIS_RADIUS):
    """월드 좌표(m)의 중심과 반경으로 양쪽 구를 재배치한다. 기본 자세에서 관통하면 반환하지 않는다."""
    if hashlib.sha256(source).hexdigest() != SOURCE_HASH:
        raise ValueError("구강 재생성본의 해시를 확인하세요.")
    center = np.asarray(center, float)
    if (
        center.shape != (3,)
        or not np.isfinite(center).all()
        or not 0 < iris_radius < radius < center[0]
    ):
        raise ValueError("안구 중심과 안구·홍채 반경을 확인하세요.")
    model = geometry.parse_binary_model(source)
    skin = model.document[display_glb.SKINS][0]
    inverse = np.tile(np.eye(4), (2, 1, 1))
    head = surface.read_part(model, 0)
    for index, sign in enumerate((1, -1)):
        joint = skin[JOINTS][index]
        bone = model.nodes[joint]
        old = np.asarray(bone[geometry.NODE_POSITION_FIELD])
        pivot = center * [sign, 1, 1]
        part = surface.read_part(model, index + 1)
        offset = part[2] - old
        offset *= radius / np.linalg.norm(offset, axis=1)[:, None]
        points = pivot + offset
        if mannequin_socket.rotation_clearance(head[2], head[3], points, pivot) <= 1e-6:
            raise ValueError("안와와 안구의 여유가 부족합니다.")
        surface.write_part(model, part, points, part[3])
        attrs = part[1][ocular_rig.ATTRIBUTES]
        attrs[appearance.VERTEX_COLOR_FIELD] = model.append_accessor_values(
            ocular_rig.eye_colors(offset, sign, iris_radius), geometry.GLB_VECTOR_FORMAT
        )
        bone[geometry.NODE_POSITION_FIELD] = pivot.tolist()
        inverse[index, :3, 3] = -pivot
    skin[display_glb.INVERSE_BIND] = model.append_accessor_values(
        inverse.transpose(0, 2, 1), geometry.GLB_MATRIX_FORMAT
    )
    return display_glb.compact(model.serialize_binary_model())
