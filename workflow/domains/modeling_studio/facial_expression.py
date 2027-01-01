"""정면 +Z, 위쪽 +Y인 두상의 입 중심과 입 너비로 좌우 대칭 표정을 계산한다."""

import numpy as np

from . import display_glb, geometry, modeling, surface

SMILE = "LipSmile"
ROUND = "LipRound"
SPREAD = "LipSpread"
TARGETS = "targets"
EXTRAS = "extras"
COLOR = "COLOR_0"
POSITION = geometry.VERTEX_POSITION_FIELD
NORMAL = geometry.VERTEX_NORMAL_FIELD


def smooth(values):
    t = np.clip(values, 0, 1)
    return t * t * (3 - 2 * t)


def offsets(points, center, half_width):
    """입꼬리와 내벽에 연속적인 변위를 준다. 입력과 출력은 미터 단위다."""
    center = np.asarray(center, float)
    if (
        center.shape != (3,)
        or not np.isfinite(center).all()
        or not 0 < half_width < np.inf
    ):
        raise ValueError("입술 중심과 입꼬리까지의 거리를 확인하세요.")
    x, y, z = ((points - center) / half_width).T
    a = abs(x)
    mask = (
        smooth((z + 1.45) / 0.85)
        * smooth((2.35 - a) / 0.8)
        * smooth((1.36 - abs(y)) / 0.65)
    )
    corner = np.exp(-(((np.hypot(x, 0.35) - 1.18) / 0.80) ** 2) - (y / 0.69) ** 2)
    lips = np.exp(-((x / 1.24) ** 4) - (y / 0.57) ** 2)
    cheeks = np.exp(-(((a - 1.46) / 0.56) ** 2) - ((y - 0.49) / 0.74) ** 2)
    scale = (mask * half_width)[:, None]
    return {
        SMILE: scale
        * np.c_[
            0.16 * x * corner,
            0.186 * corner + 0.08 * cheeks,
            -0.09 * corner + 0.068 * cheeks,
        ],
        ROUND: scale * np.c_[-0.44 * x * lips, 0.22 * y * lips, 0.26 * lips],
        SPREAD: scale
        * np.c_[0.215 * x * lips, -0.18 * y * lips + 0.04 * corner, -0.063 * lips],
    }


ANIMATIONS = "animations"
WEIGHTS = "weights"
CHANNELS = "channels"
SAMPLERS = "samplers"
CUBIC = "CUBICSPLINE"


def extend_keys(model, node, count, added):
    """새 모프의 기본값을 0으로 둔다. 공유 샘플러를 분리하고 큐빅 접선도 확장한다."""
    for clip in model.document.get(ANIMATIONS, []):
        for channel in clip[CHANNELS]:
            target = channel["target"]
            if target.get("node") != node or target["path"] != WEIGHTS:
                continue
            samplers = clip[SAMPLERS]
            sampler = samplers[channel["sampler"]]
            frames = len(model.read_accessor_values(sampler["input"]))
            rows = frames * (3 if sampler.get("interpolation") == CUBIC else 1)
            keys = model.read_accessor_values(sampler["output"])
            if not count or keys.size != rows * count:
                raise ValueError("기존 표정 키와 모프 수가 다릅니다.")
            padded = np.pad(keys.reshape(rows, count), ((0, 0), (0, added)))
            output = model.append_accessor_values(padded, geometry.GLB_SCALAR_FORMAT)
            index = channel["sampler"]
            if sum(item["sampler"] == index for item in clip[CHANNELS]) > 1:
                channel["sampler"] = len(samplers)
                sampler = sampler.copy()
                samplers.append(sampler)
            sampler["output"] = output


def generate(blob, center, half_width, part_index=0):
    """기존 눈 감기 변형 및 본을 보존한다. 표정 이름이 중복되면 저장 전에 거부한다."""
    model = geometry.parse_binary_model(blob)
    node, primitive, points, faces, transform = surface.read_part(model, part_index)
    mesh = model.meshes[model.nodes[node]["mesh"]]
    targets = primitive.setdefault(TARGETS, [])
    names = mesh.setdefault(EXTRAS, {}).setdefault(modeling.MORPH_NAMES, [])
    weights = mesh.setdefault("weights", [0.0] * len(targets))
    if (
        len(mesh["primitives"]) != 1
        or len(names) != len(targets)
        or len(weights) != len(targets)
        or not np.allclose(transform, np.eye(4))
    ):
        raise ValueError("단일 기본 자세 메시와 기존 변형 이름 및 가중치를 확인하세요.")
    fields = offsets(points, center, half_width)
    if set(names).intersection(fields):
        raise ValueError("이미 입술 표정이 존재합니다.")

    def vector(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    extend_keys(model, node, len(targets), len(fields))
    neutral = surface.calculate_vertex_normals(points, faces)
    zero_color = (
        vector(np.zeros_like(points))
        if any(COLOR in target for target in targets)
        else None
    )
    for name, delta in fields.items():
        if not np.any(delta):
            raise ValueError("선택한 영역에 입술 정점이 없습니다.")
        normals = surface.calculate_vertex_normals(points + delta, faces)
        target = {POSITION: vector(delta), NORMAL: vector(normals - neutral)}
        if zero_color is not None:
            target[COLOR] = zero_color
        targets.append(target)
        names.append(name)
        weights.append(0.0)
    return display_glb.compact(model.serialize_binary_model())
