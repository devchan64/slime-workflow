"""정면 적층 두상에서 입술 둘레를 교체하고 구강과 하악을 연결한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from scripts import head_mapped_ear as ear
from scripts.head_gaze_preview import ROTATION
from workflow.domains.modeling_studio import (
    appearance,
    contacts,
    display_glb,
    geometry,
    lip_weights,
    ocular_rig,
    patch_rebuild,
    surface,
)
from workflow.domains.modeling_studio import replay_mouth as mouth

JAW_PENALTY_OPTION = "--jaw-penalty"
LIP_PROFILE_OPTION = "--lip-profile"
CLIP = "JawCheck"
WIDTH = 25
HEIGHT = 7
CENTER = 768.5
LIP_ROWS = 12
INNER_COLOR = np.array([0.14, 0.019, 0.022])
LIP_TINT = np.array([1.0, 0.65, 0.52])


SEAM_HALF_WIDTH = 20


def fit_lip_surface(points, rows, half_width_mm, recess_mm, fullness_mm):
    """정합된 좌우 피부 표면을 보간해 새 입술에 적용하고 내벽 9mm에서 원래 단면으로 복귀한다."""
    from scipy.interpolate import LinearNDInterpolator

    if not (
        18 <= half_width_mm <= 22 and 0 <= recess_mm <= 2 and 0 <= fullness_mm <= 2
    ):
        raise ValueError("입술 반폭과 접촉선 깊이 및 볼륨 범위를 확인하세요.")
    x, y, z = points.T
    skin = points[(abs(x) < WIDTH + 9) & (abs(y - CENTER) < HEIGHT + 11) & (z > 60)]
    if len(skin) < 3:
        raise ValueError("절개 전 피부의 깊이 표본이 부족합니다.")
    depth = LinearNDInterpolator(skin[:, :2], skin[:, 2])
    lips = np.stack(rows[:LIP_ROWS])
    x, y, z = lips.transpose(2, 0, 1)
    t = np.linspace(0, 1, LIP_ROWS + 1)[1:, None]
    u = x[-1] / SEAM_HALF_WIDTH
    x += t * (half_width_mm - SEAM_HALF_WIDTH) * u
    y += t * (0.56 * u**2 - 0.22)
    z[:] = (depth(x, y) + depth(-x, y)) * 0.5
    if not np.isfinite(z).all():
        raise ValueError("입술이 절개 전 피부의 보간 범위를 벗어났습니다.")
    arch = np.maximum(0, 1 - u**2)
    z += fullness_mm * np.where(y > CENTER, 0.5, 1) * np.sin(np.pi * t) ** 2 * arch
    z -= recess_mm * t**6
    delta = lips[-1] - rows[LIP_ROWS - 1]
    result = list(lips)
    for ring, section in zip(rows[LIP_ROWS:], mouth.SECTIONS, strict=True):
        distance = section[2]
        moved = ring + delta * (1 - mouth.smooth(distance / 9))
        # 접촉선 뒤쪽을 살짝 내려 정면에서 입 안이 투과되는 것을 줄인다.
        moved[:, 1] -= 0.65 * np.exp(-(((distance - 2) / 2) ** 2))
        result.append(moved)
    return result


def _cut_cavity(points, faces, lip_profile=None):
    """mm 좌표에서 원판 하나만 절제하고 새 입술과 내벽을 연결한다."""
    x, y, z = points.T
    inside = ((x / WIDTH) ** 2 + ((y - CENTER) / HEIGHT) ** 2 < 1) & (z > 64)
    cut = inside[faces].any(1)
    rim = np.array(patch_rebuild.disk_rim(faces[cut]))
    angle = np.unwrap(np.arctan2((y[rim] - CENTER) / HEIGHT, x[rim] / WIDTH))
    if np.any(np.diff(np.r_[angle, angle[0] + 2 * np.pi]) <= 0):
        raise ValueError("입술 외곽의 각도 순서를 확인하세요.")
    co, si = np.cos(angle), np.sin(angle)
    outer = points[rim]
    seam = np.c_[
        SEAM_HALF_WIDTH * co, CENTER + 0.6 * co**2 + 0.065 * si, 87 - 8 * co**2
    ]
    # 중앙에서 살짝 내려오는 윗입술과 양쪽 입꼬리의 곡률을 분리한다.
    cupid = np.exp(-(((abs(co) - 0.24) / 0.18) ** 2))
    seam[:, 1] += 0.35 * cupid - 0.22 * np.exp(-((co / 0.16) ** 2))
    rows = []
    weights = [mouth.smooth((785 - y) / 44) * mouth.smooth((z + 10) / 55)]
    # 입술 가까이에서 턱의 회전량을 아랫입술까지 연속적으로 전달한다.
    local = (
        mouth.smooth((45 - abs(x)) / 25)
        * mouth.smooth((z - 55) / 18)
        * mouth.smooth((30 - abs(y - CENTER)) / 16)
    )
    weights[0] += local * (mouth.smooth((CENTER + 9 - y) / 18) - weights[0])
    for t in np.linspace(0, 1, LIP_ROWS + 1)[1:]:
        row = (1 - t) * outer + t * seam
        blend = mouth.smooth(t / 0.45)
        # 불규칙한 절개 테두리에서 시작한 굴곡이 입술까지 이어지지 않게 한다.
        profile = 88.2 - 10 * co**2 + 0.75 * si
        row[:, 2] += blend * (1 - t) * (profile - outer[:, 2])
        row[:, 2] += (
            np.sin(t * np.pi) * si**2 * np.where(si > 0, 1.5 + 0.6 * cupid, 1.85)
        )
        rows.append(row)
        weights.append((1 - t) * weights[0][rim] + t * (0.5 - 0.47 * si))
    for width, height, depth, center in mouth.SECTIONS:
        ring = np.c_[
            width * co,
            center + height * si,
            86 - 10 * co**2 * (1 - mouth.smooth(depth / 43)),
        ]
        row = seam + (ring - seam) * mouth.smooth(depth / 9)
        row[:, 1] += height * si * (1 - mouth.smooth(depth / 9))
        row[:, 2] -= depth
        rows.append(row)
        t = mouth.smooth(depth / 18)
        weights.append(0.5 - 0.47 * ((1 - t) * si + t * np.clip(1.55 * si, -1, 1)))
    if lip_profile is not None:
        rows = fit_lip_surface(points, rows, *lip_profile)
    vertices = np.vstack([points, *rows, [0, 765, 16]])
    weights = np.concatenate([*weights, [0.5]])
    grid = np.vstack(
        [rim, np.arange(len(points), len(vertices) - 1).reshape(-1, len(rim))]
    )
    nxt = np.roll(grid, -1, axis=1)
    a, b = grid[:-1].ravel(), nxt[:-1].ravel()
    c, d = grid[1:].ravel(), nxt[1:].ravel()
    patch = np.vstack(
        [
            np.c_[a, b, c],
            np.c_[b, d, c],
            np.c_[grid[-1], nxt[-1], np.full(len(rim), len(vertices) - 1)],
        ]
    )
    joined = np.vstack([faces[~cut], patch])
    used, remap = np.unique(joined, return_inverse=True)
    return vertices[used] / 1000, remap.reshape(-1, 3), weights[used], used, rim


def cavity(points, faces):
    return _cut_cavity(points, faces)[:4]


def cavity_colors(colors, used, rim):
    """절개 전 정점 번호로 피부색을 보존하고 새 입술 고리는 경계색에서 시작한다."""
    if (
        colors.ndim != 2
        or colors.shape[1] not in (3, 4)
        or not np.isfinite(colors).all()
    ):
        raise ValueError("유한한 RGB 또는 RGBA 정점색이 필요합니다.")
    border = colors[rim]
    rows = []
    for fraction in np.linspace(0, 1, LIP_ROWS + 1)[1:]:
        row = border.astype(float)
        row[:, :3] *= 1 + mouth.smooth(fraction) * (LIP_TINT - 1)
        rows.append(row)
    inside = np.ones((len(mouth.SECTIONS) * len(rim) + 1, colors.shape[1]))
    inside[:, :3] = INNER_COLOR
    return np.vstack([colors, *rows, inside])[used]


def check_vertex_counts(model):
    """절개 전후에 피부 속성과 각 표정 변형의 정점 수를 대조한다."""
    for node, primitive, points, _ in model.collect_mesh_parts():
        groups = [
            primitive[display_glb.ATTRIBUTES],
            *primitive.get(display_glb.TARGETS, []),
        ]
        for group in groups:
            for field, accessor in group.items():
                if len(model.read_accessor_values(accessor)) != len(points):
                    raise ValueError(
                        f"노드 {node}의 {field} 정점 수가 일치하지 않습니다."
                    )


def build(data, *, lip_profile=None, jaw_penalty=None):
    model = geometry.parse_binary_model(data)
    check_vertex_counts(model)
    part = surface.read_part(model, 0)
    points, faces, weights, used, rim = _cut_cavity(
        part[2] * 1000, part[3], lip_profile
    )
    attrs = part[1][display_glb.ATTRIBUTES]
    if appearance.VERTEX_COLOR_FIELD in attrs:
        colors = model.read_accessor_values(attrs[appearance.VERTEX_COLOR_FIELD])
        mapped = cavity_colors(colors, used, rim)
        layout = (
            geometry.GLB_VECTOR_FORMAT
            if mapped.shape[1] == 3
            else geometry.GLB_QUATERNION_FORMAT
        )
        attrs[appearance.VERTEX_COLOR_FIELD] = model.append_accessor_values(
            mapped, layout
        )
    surface.write_part(model, part, points, faces)
    for target in part[1][display_glb.TARGETS]:
        for key, accessor in target.items():
            delta = model.read_accessor_values(accessor)
            keep = used < len(delta)
            padded = np.zeros_like(points)
            padded[keep] = delta[used[keep]]
            target[key] = model.append_accessor_values(
                padded, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
            )
    if jaw_penalty is not None:
        added = np.flatnonzero(used >= len(part[2]))
        lip_rows = added[: LIP_ROWS * len(rim)].reshape(LIP_ROWS, len(rim))
        weights = lip_weights.fit(points, faces, weights, lip_rows, jaw_penalty)
    root, jaw = mouth._bind(model, part, weights)
    mouth._add_parts(model, root, jaw)
    times = model.append_accessor_values(
        [0, 0.4, 0.8, 1.2, 1.6], geometry.GLB_SCALAR_FORMAT, include_value_bounds=True
    )
    keys = Rotation.from_euler(
        "x", np.array([0, 6, 12, 6, 0])[:, None], degrees=True
    ).as_quat()
    output = model.append_accessor_values(keys, geometry.GLB_QUATERNION_FORMAT)
    model.document[ocular_rig.ANIMATIONS].append(
        {
            "name": CLIP,
            "samplers": [{"input": times, "output": output}],
            "channels": [{"sampler": 0, "target": {"node": jaw, "path": ROTATION}}],
        }
    )
    check_vertex_counts(model)
    return model.serialize_binary_model()


SHEET = "jaw.png"
REPORT = "jaw.json"


def pose(model, angle):
    tr, rot = model.default_local_transforms()
    rot[model.names[mouth.JAW]] = Rotation.from_euler(
        "x", angle, degrees=True
    ).as_matrix()
    world = model.calculate_world_transforms(tr, rot)
    parts = []
    for node, prim, points, faces in model.collect_mesh_parts():
        transforms = model.calculate_vertex_matrices(node, prim, world)
        moved = (transforms[:, :3, :3] @ points[:, :, None])[:, :, 0] + transforms[
            :, :3, 3
        ]
        parts.append((moved, faces))
    return parts


def run(root, source, candidate, out, lip_profile=None, jaw_penalty=None):
    views, _, _ = ear.inputs(root, source)
    data = build(
        (candidate / ear.stage.MODEL).read_bytes(),
        lip_profile=lip_profile,
        jaw_penalty=jaw_penalty,
    )
    model = geometry.parse_binary_model(data, readonly=True)
    sheet = Image.new("L", (900, 450))
    report = []
    for j, angle in enumerate((0, 6, 12)):
        parts = pose(model, angle)
        hits = [ear.topology.self_intersections(*part)["count"] for part in parts]
        pairs = contacts.inspect(parts, set(range(len(parts))), cross_only=True)
        row = {"angle": angle, "self": hits, "contacts": pairs}
        print(str(row)[:400], flush=True)
        report.append(row)
        for i, slot in enumerate((0, 1, 2)):
            image = ear.fresh.render(parts, views, slot)
            start = (132, 188, 226)[i]
            sheet.paste(
                Image.fromarray(image[246:321, start : start + 150]).resize((300, 150)),
                (300 * i, 150 * j),
            )
    out.mkdir(exist_ok=False)
    sheet.save(out / SHEET)
    (out / REPORT).write_text(json.dumps(report, indent=2))
    if any(any(row["self"]) or row["contacts"] for row in report):
        raise ValueError("구강 개폐 중 교차를 확인하세요.")
    (out / ear.stage.MODEL).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "candidate", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument(
        LIP_PROFILE_OPTION,
        type=float,
        nargs=3,
        metavar=("HALF_WIDTH_MM", "RECESS_MM", "FULLNESS_MM"),
    )
    parser.add_argument(JAW_PENALTY_OPTION, type=float)
    run(**vars(parser.parse_args()))
