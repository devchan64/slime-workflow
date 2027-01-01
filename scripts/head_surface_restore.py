"""r27.1 정면 적층 두상의 피부 요철을 복원하고 표정의 위치 키는 보존한다."""

import numpy as np
from scipy.spatial import cKDTree

from scripts import rebuild_front_head as fresh
from scripts.head_rounded_skin import fair_patch
from workflow.domains.modeling_studio import display_glb, geometry, surface
from workflow.domains.modeling_studio import mannequin_socket as socket


def skin_weights(points):
    """미터 좌표에서 귀, 입술, 코, 안와 내부를 제외하고 주변으로 완만하게 감쇠한다."""
    s = fresh.head.smooth
    x, y, z = (points * 1000).T
    x = abs(x)
    eye = s((32 - abs(x - 34)) / 10) * s((23 - abs(y - 830)) / 10) * s((z - 5) / 10)
    ear = s((x - 59) / 10) * s((43 - abs(y - 814)) / 12) * s((38 - abs(z + 19)) / 13)
    mouth = s((39 - x) / 11) * s((17 - abs(y - 768)) / 7) * s((z - 7) / 7)
    nose = s((26 - x) / 11) * s((40 - abs(y - 803)) / 12) * s((z - 55) / 10)
    weight = (
        (1 - eye)
        * (1 - ear)
        * (1 - mouth)
        * (1 - nose)
        * s((y - 704) / 3)
        * s((939 - y) / 14)
    )
    center = fresh.head.world(socket.EYE_CENTER)
    distance = np.linalg.norm(np.c_[x, y, z] - center * 1000, axis=1)
    weight[distance < 29] = 0
    return weight


def restore(data):
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    weight = skin_weights(p)
    targets = prim[display_glb.TARGETS]
    for target in targets:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        weight[np.any(delta != 0, axis=1)] = 0
    q = fair_patch(p, f, weight, 90)
    # 큰 곡면에 생기는 수축을 축별로 보상한다.
    q += (q - [0, 0.823, 0.0]) * [0.010, 0.006, 0.009] * weight[:, None]
    q = q.astype("f").astype(float)
    if not np.array_equal(q[weight == 0], p[weight == 0]):
        raise ValueError("보호 영역이 바뀌었습니다.")
    if cKDTree(q).query(q * surface.REFLECTION)[0].max() > 1e-7:
        raise ValueError("두상 좌우 대응이 깨졌습니다.")
    if fresh.topology.self_intersections(q, f)["count"]:
        raise ValueError("복원한 피부에 자기 교차가 있습니다.")
    surface.write_part(model, part, q, f)
    normals = surface.calculate_vertex_normals(q, f)
    for target in targets:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        moved = surface.calculate_vertex_normals(q + delta, f)
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            moved - normals, geometry.GLB_VECTOR_FORMAT
        )
    return model.serialize_binary_model()
