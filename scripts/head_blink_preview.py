"""정면 적층 두상에서 안와 경계를 찾아 두께가 있는 눈꺼풀을 연결한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from scripts import head_mapped_ear as ear
from scripts import rebuild_front_head as fresh
from scripts.head_gaze_preview import ROTATION
from workflow.domains.modeling_studio import (
    blink_clearance,
    display_glb,
    geometry,
    modeling,
    surface,
)
from workflow.domains.modeling_studio import mannequin_socket as socket
from workflow.domains.modeling_studio import ocular_rig as rig
from workflow.domains.modeling_studio import replay_lids as lids


def rows(rim, t):
    layers = lids._layers(rim, t).reshape(31, len(rim), 3)
    v = np.r_[np.linspace(0, 1, 17)[1:], np.linspace(1, 0, 16)[:-1]]
    x = rim[:, 0]
    u = (x - x.min()) / np.ptp(x)
    if t == 1:
        seam = (
            rim[x.argmin(), 1] * (1 - u)
            + rim[x.argmax(), 1] * u
            - 3.12 * np.sin(np.pi * u)
            + 0.02 * np.sin(np.pi * u) ** 2
        )
        layers[:, :, 1] = rim[:, 1] + v[:, None] * (seam - rim[:, 1]) * (
            0.999 - 0.055 * abs(2 * u - 1) ** 24
        )
    layers[:, :, 0] = x + v[:, None] * (0.22 + 0.18 * t) * (0.5 - u)
    layers[:, :, 2] = rim[:, 2] + v[:, None] * (1.2 + 1.2 * t)
    if t == 1:
        # 접촉선의 앞뒤 위치를 같은 가로 좌표에서 일치시켜 측면 틈을 줄인다.
        profile = np.polyval(np.polyfit(u, rim[:, 2], 4), u)
        layers[:, :, 2] += v[:, None] * 0.90 * (profile - rim[:, 2])
    front = np.vstack([rim[None], layers[:16]])
    for j, k in enumerate(v[16:]):
        u = k * 16
        i = min(int(u), 15)
        layers[16 + j] = (1 - u + i) * front[i] + (u - i) * front[i + 1] - [0, 0, 0.45]
    return layers.reshape(-1, 3)


def connect(points, faces):
    normals = surface.calculate_vertex_normals(points, faces)
    joined = faces.copy()
    neutral = [points]
    closed = [points]
    start = len(points)
    for sign in (1, -1):
        reflect = np.array([sign, 1, 1])
        center = fresh.head.world(socket.EYE_CENTER[None])[0] * reflect
        offset = points - center
        inner = (np.linalg.norm(offset, axis=1) * 1550 < socket.EYE_RADIUS + 1.25) & (
            (offset * normals).sum(1) < 0
        )
        count = inner[faces].sum(1)
        border = faces[count == 1]
        edges = border[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        edges = edges[~inner[edges].any(1)]
        ring = np.unique(edges)
        if len(ring) < 16 or not all(
            np.array_equal(np.sort(column), ring) for column in edges.T
        ):
            raise ValueError("연속된 안와 경계가 필요합니다.")
        rim = points[ring] * reflect * 1000
        linked = border[inner[border]]
        back = (
            points[linked[np.argsort(edges[:, 1 if sign > 0 else 0])]] * reflect * 1000
        )
        shift = (back - rim) * 0.01 + [0, 0, 0.45]
        opened = rows(rim, lids.NEUTRAL) * reflect * 0.001
        shut = rows(rim, 1.0) * reflect * 0.001
        for layer in (opened, shut):
            layer.reshape(31, len(rim), 3)[16:] += (
                np.linspace(0, 1, 15)[:, None, None] * shift * reflect * 0.001
            )
        neutral.append(opened)
        closed.append(shut)
        end = start + len(opened)
        layers = np.vstack([ring, np.arange(start, end).reshape(-1, len(ring))])
        remap = np.arange(len(points))
        remap[ring] = layers[-1]
        cut = (count == 1) | (count == 2)
        joined[: len(faces)][cut] = remap[faces[cut]]
        i, j = np.searchsorted(ring, edges).T
        a, b = layers[:-1, i].ravel(), layers[:-1, j].ravel()
        c, d = layers[1:, i].ravel(), layers[1:, j].ravel()
        patch = (
            np.vstack([np.c_[a, b, c], np.c_[b, d, c]])
            if sign > 0
            else np.vstack([np.c_[a, b, d], np.c_[a, d, c]])
        )
        joined = np.vstack([joined, patch])
        start = end
    return np.vstack(neutral), np.vstack(closed), joined


CLIP = "BlinkCheck"
WEIGHTS = "weights"
PREVIEW = "blink.png"
REPORT = "blink.json"
KEYS = np.array([[0, 0], [1, 1], [0, 0], [1, 0], [0, 0], [0, 1], [0, 0]], float)


COMBINED = "GazeBlinkCheck"
GAZE_KEYS = np.array(
    [
        [0, 0],
        [-15, 0],
        [-15, 0],
        [0, 10],
        [0, 10],
        [15, 0],
        [15, 0],
        [0, -10],
        [0, -10],
        [0, 0],
    ]
)
BLINK_KEYS = np.zeros_like(GAZE_KEYS)
BLINK_KEYS[2::2] = 1
SIDE_SLOTS = (ear.review.FRONT, ear.review.SIDE, 6)


def combined_clip(model, node):
    times = model.append_accessor_values(
        np.arange(len(GAZE_KEYS)) * 0.22,
        geometry.GLB_SCALAR_FORMAT,
        include_value_bounds=True,
    )
    rotations = Rotation.from_euler("YX", GAZE_KEYS * [1, -1], degrees=True).as_quat()
    rotation = model.append_accessor_values(rotations, geometry.GLB_QUATERNION_FORMAT)
    weights = model.append_accessor_values(BLINK_KEYS, geometry.GLB_SCALAR_FORMAT)
    channels = [
        {"sampler": 0, "target": {"node": model.names[name], "path": ROTATION}}
        for name in rig.BONES
    ]
    channels.append({"sampler": 1, "target": {"node": node, "path": WEIGHTS}})
    return {
        "name": COMBINED,
        "samplers": [
            {"input": times, "output": rotation},
            {"input": times, "output": weights},
        ],
        "channels": channels,
    }


def refit_globes(model, base, closed, faces, depth_mm, radius_mm):
    """시선 회전 키는 유지하고 안구 중심, 역바인드, 구면과 개폐 양끝의 안와를 함께 보정한다."""
    skin = model.document[rig.SKINS][0]
    radius = radius_mm * 0.001
    inverse = np.tile(np.eye(4), (2, 1, 1))
    for index, name in enumerate(rig.BONES):
        joint = model.names[name]
        if skin["joints"][index] != joint:
            raise ValueError("안구 본 순서를 확인하세요.")
        bone = model.nodes[joint]
        pivot = np.array(bone[geometry.NODE_POSITION_FIELD], float)
        if not 0.010 < radius < abs(pivot[0]) or not np.isfinite(depth_mm):
            raise ValueError("안구 중심과 반경을 확인하세요.")
        item = surface.read_part(model, index + 1)
        offset = item[2] - pivot
        offset *= radius / np.linalg.norm(offset, axis=1)[:, None]
        pivot[2] = depth_mm * 0.001
        bone[geometry.NODE_POSITION_FIELD] = pivot.tolist()
        inverse[index, :3, 3] = -pivot
        surface.write_part(model, item, offset + pivot, item[3])
        item[1][rig.ATTRIBUTES][rig.appearance.VERTEX_COLOR_FIELD] = (
            model.append_accessor_values(
                rig.eye_colors(offset, 1 - 2 * index, 0.010), geometry.GLB_VECTOR_FORMAT
            )
        )
    skin[display_glb.INVERSE_BIND] = model.append_accessor_values(
        inverse.transpose(0, 2, 1), geometry.GLB_MATRIX_FORMAT
    )
    center = pivot * [-1, 1, 1]
    return tuple(
        rig.fit_socket(points, faces, center, radius) for points in (base, closed)
    )


def build(data, globe=None):
    model = geometry.parse_binary_model(data)
    head = surface.read_part(model, 0)
    if display_glb.TARGETS in head[1] or len(head[1][rig.ATTRIBUTES]) != 2:
        raise ValueError("정적 피부의 위치와 법선만 지원합니다.")
    base, closed, faces = connect(*head[2:4])
    if globe is not None:
        base, closed = refit_globes(model, base, closed, faces, *globe)
    surface.write_part(model, head, base, faces)
    mesh = model.meshes[model.nodes[head[0]]["mesh"]]
    mesh.update(weights=[0.0, 0.0], extras={modeling.MORPH_NAMES: lids.BLINK_NAMES})
    normal = surface.calculate_vertex_normals(base.astype("f"), faces)

    def vector(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    targets = []
    for sign in (1, -1):
        delta = closed - base
        delta[sign * base[:, 0] < 0] = 0
        moved = surface.calculate_vertex_normals((base + delta).astype("f"), faces)
        targets.append(
            {
                geometry.VERTEX_POSITION_FIELD: vector(delta),
                geometry.VERTEX_NORMAL_FIELD: vector(moved - normal),
            }
        )
    head[1][display_glb.TARGETS] = targets
    times = model.append_accessor_values(
        [0, 0.16, 0.38, 0.78, 1.05, 1.45, 1.75],
        geometry.GLB_SCALAR_FORMAT,
        include_value_bounds=True,
    )
    output = model.append_accessor_values(KEYS, geometry.GLB_SCALAR_FORMAT)
    model.document[rig.ANIMATIONS].append(
        {
            "name": CLIP,
            "samplers": [{"input": times, "output": output}],
            "channels": [{"sampler": 0, "target": {"node": head[0], "path": WEIGHTS}}],
        }
    )
    model.document[rig.ANIMATIONS].append(combined_clip(model, head[0]))
    return model.serialize_binary_model()


def inspect(data, aligned):
    model = geometry.parse_binary_model(data, readonly=True)
    blink_clearance.check_binding(model)
    _, prim, p, f, _ = surface.read_part(model, 0)
    left, right = [
        model.read_accessor_values(t[geometry.VERTEX_POSITION_FIELD])
        for t in prim[display_glb.TARGETS]
    ]
    eyes = [surface.read_part(model, i)[2:4] for i in (1, 2)]
    bounds = []
    for name, (eye, _) in zip(rig.BONES, eyes):
        pivot = np.array(model.nodes[model.names[name]][geometry.NODE_POSITION_FIELD])
        radius = np.linalg.norm(eye - pivot, axis=1).max()
        low, pending = blink_clearance.separation(
            p[f] - pivot, left[f], right[f], radius
        )
        bounds.append(
            {"lowerMm": float(low) * 1000 if not pending else None, "pending": pending}
        )
    sheet = Image.new("L", (720, 400))
    intersections = []
    visible = []
    eyes_depth = [ear.render(*eye, aligned, ear.review.FRONT) for eye in eyes]
    for i, (a, b) in enumerate(
        [(0, 0), (0.25, 0.25), (0.5, 0.5), (0.75, 0.75), (1, 1), (1, 0), (0, 1), (0, 0)]
    ):
        q = p + a * left + b * right
        intersections.append(fresh.topology.self_intersections(q, f)["count"])
        depth, mask = ear.render(q, f, aligned, ear.review.FRONT)
        visible.append(
            [
                int((valid & (~mask | (field > depth))).sum())
                for field, valid in eyes_depth
            ]
        )
        img = fresh.render([(q, f), *eyes], aligned, ear.review.FRONT)
        sheet.paste(
            Image.fromarray(img[166:216, 117:297]).resize((360, 100)),
            (i % 2 * 360, i // 2 * 100),
        )
    closed = []
    clip = model.document[rig.ANIMATIONS][-1]
    rotations = model.read_accessor_values(clip["samplers"][0]["output"])
    weights = model.read_accessor_values(clip["samplers"][1]["output"]).reshape(-1, 2)
    for slot in SIDE_SLOTS:
        depth, mask = ear.render(p + left + right, f, aligned, slot)
        for frame in np.flatnonzero((weights == 1).all(1)):
            tr, rot = model.default_local_transforms()
            for name in rig.BONES:
                rot[model.names[name]] = Rotation.from_quat(
                    rotations[frame]
                ).as_matrix()
            world = model.calculate_world_transforms(tr, rot)
            counts = []
            for node, primitive, points, faces in list(model.collect_mesh_parts())[1:]:
                matrices = model.calculate_vertex_matrices(node, primitive, world)
                moved = (matrices[:, :3, :3] @ points[:, :, None])[:, :, 0] + matrices[
                    :, :3, 3
                ]
                field, valid = ear.render(moved, faces, aligned, slot)
                counts.append(int((valid & (~mask | (field > depth))).sum()))
            closed.append({"slot": slot, "frame": int(frame), "visiblePx": counts})
    return sheet, {
        "closedGaze": closed,
        "bounds": bounds,
        "intersections": intersections,
        "visibleEyePx": visible,
    }


def run(root, source, candidate, out, globe=None):
    views, _, _ = ear.inputs(root, source)
    data = build((candidate / ear.stage.MODEL).read_bytes(), globe)
    sheet, report = inspect(data, ear.cut.aligned_views(views))
    print(report)
    out.mkdir(exist_ok=False)
    sheet.save(out / PREVIEW)
    (out / REPORT).write_text(json.dumps(report, indent=2))
    if any(report["intersections"]) or any(
        item["pending"] for item in report["bounds"]
    ):
        raise ValueError("눈꺼풀 교차 또는 미확정 간격을 확인하세요.")
    (out / ear.stage.MODEL).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "candidate", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument(
        "--globe", nargs=2, type=float, metavar=("DEPTH_MM", "RADIUS_MM")
    )
    run(**vars(parser.parse_args()))
