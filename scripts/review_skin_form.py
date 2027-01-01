"""고정 원화 r27.1의 넓은 피부면에서 조명을 추정해 턱·귀를 피부 단색으로 검수한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion
from scipy.spatial import cKDTree

from scripts import review_jaw_depth as jaw
from scripts.review_ear_landmarks import CENTERS, FRONT_CENTER, ONE_SIDE_FLAG, MATCH_ORDER
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import geometry, head_sheet, surface
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as review

SKIN = np.array([255.0, 183.0, 128.0])
JAW_CENTERS = {0: 207, 1: 207, 2: 244, 6: 170, 7: 207}
EARS = "ears.png"
JAW = "jaw.png"
FULL = "views.png"
REPORT = "lighting.json"


def light_fit(normals, green):
    """원화 피부의 녹색 채널로 환경광과 방향광을 강건 회귀한다. 재질은 모든 픽셀에서 같다."""
    if len(green) < 100:
        raise ValueError("조명 추정용 피부 표본이 부족합니다.")
    design = np.column_stack([np.ones(len(green)), normals])
    weights = np.ones(len(green))
    for _ in range(6):
        coefficients, _, rank, _ = np.linalg.lstsq(
            design * weights[:, None], green * weights, rcond=None
        )
        if rank < 4:
            raise ValueError("피부 법선 방향이 부족합니다.")
        errors = abs(design @ coefficients - green)
        weights = np.sqrt(
            np.minimum(1.0, max(3.0, 2 * np.median(errors)) / np.maximum(errors, 1e-6))
        )
    return coefficients


OCCLUDED = "ear-occlusion.png"


def ear_occlusion(points, faces, normals):
    """귀 주변 18mm 이내에서 서로 마주 보는 면의 입체각을 근사한다. 광선 교차 검사는 생략한다."""
    xyz = points * 1000
    a, b, c = xyz[faces].transpose(1, 0, 2)
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 6
    weights = np.bincount(faces.ravel(), weights=areas.repeat(3), minlength=len(points))
    x, y, z = xyz.T
    ids = np.flatnonzero((abs(x) > 55) & (y > 775) & (y < 863) & (z < 15) & (z > -65))
    if not len(ids):
        return np.zeros(len(points))
    tree = cKDTree(xyz)
    obscured = np.zeros(len(xyz))
    for group in np.array_split(ids, max(1, len(ids) // 300)):
        close = tree.query_ball_point(xyz[group], 18)
        origin = np.repeat(group, [len(i) for i in close])
        dest = np.concatenate(close)
        ray = xyz[dest] - xyz[origin]
        dist = np.maximum((ray**2).sum(1), 0.01)
        origin_cos = np.maximum((ray * normals[origin]).sum(1), 0)
        dest_cos = np.maximum(-(ray * normals[dest]).sum(1), 0)
        form = (
            origin_cos * dest_cos * weights[dest] / (np.pi * dist**2) * (1 - dist / 324)
        )
        obscured[group] = np.bincount(origin, weights=form, minlength=len(points))[
            group
        ]
    return np.clip(obscured, 0, 0.85)


def render(mesh, slot, view, rgb, mask, relative, *, occlusion=None):
    points, faces, normals = mesh
    depth, body, vertices, weights = dc.rasterize(points, faces, slot, view)
    start = (len(body) - head_sheet.SIZE) // 2
    crop = slice(start, start + head_sheet.SIZE)

    def interpolate(values):
        image = np.zeros((*body.shape, 3))
        image[body] = (values[vertices] * weights[:, :, None]).sum(axis=1)
        return image[crop]

    n = interpolate(normals)
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-8)
    x, y, z = np.moveaxis(interpolate(points) * 1000, -1, 0)
    actual = depth[crop]
    visible = body[crop]
    shared = binary_erosion(visible & mask, iterations=3)
    # 귀와 하악, 눈썹·눈·입의 색과 음영을 조명 추정에서 제외한다.
    broad = shared & (
        (y > 855) | ((y > 785) & (y < 810) & (abs(x) > 28) & (abs(x) < 54) & (z > 40))
    )
    coeff = light_fit(n[broad], rgb[:, :, 1][broad].astype(float))
    intensity = np.clip((coeff[0] + n @ coeff[1:]) / SKIN[1], 0.25, 1.35)
    if occlusion is not None:
        cover = np.zeros(body.shape)
        cover[body] = (occlusion[vertices] * weights).sum(axis=1)
        intensity *= 1 - 0.9 * cover[crop]
    skin = np.clip(intensity[:, :, None] * SKIN, 0, 255).astype(np.uint8)
    skin[~visible] = 255
    scale, bias = dc.fit_relative_depth(relative, actual, broad)
    target = relative * scale + bias

    def contours(interval):
        a = dc.contour_lines(target, shared, interval)
        b = dc.contour_lines(actual, shared, interval)
        panel = np.full_like(rgb, 18)
        panel[shared] = 52
        panel[a] = jaw.AI
        panel[b] = jaw.MESH
        panel[a & b] = jaw.BOTH
        return panel

    return (
        skin,
        contours(4),
        contours(5),
        {
            "slot": slot,
            "pixels": int(broad.sum()),
            "coefficients": coeff.tolist(),
            "scale": scale,
            "bias": bias,
        },
    )


def run(root, key, out, *, include_occlusion=False, one_side=False):
    item = review.entries(root)[key]
    views = fixed_views(root, item)
    blob = review.read_asset(root, item, review.MODEL)
    points, faces = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )[2:4]
    mesh = points, faces, surface.calculate_vertex_normals(points, faces)
    archive = root / trial.INPUTS / trial.DEPTH / head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != jaw.DEPTH_HASH:
        raise ValueError("r27.1 원화 깊이 파일을 확인하세요.")
    with np.load(archive) as data:
        rgb, mask, depth = (data[k] for k in (trial.RGB, trial.MASK, trial.DEPTH))
    ears, lower, full, records = [], [], [], []
    occluded = []
    occlusion = ear_occlusion(*mesh) if include_occlusion else None
    for slot in (MATCH_ORDER if one_side else range(len(views))):
        view = views[slot]
        ref = rgb[slot]
        skin, ear, chin, record = render(
            mesh, slot, view, ref, mask[slot].astype(bool), depth[slot]
        )
        records.append(record)
        full.append(np.hstack([ref, skin, chin]))
        if slot in CENTERS or (one_side and slot == 0):
            cx = FRONT_CENTER if slot == 0 else CENTERS[slot]
            if occlusion is not None:
                shadow, *_ = render(
                    mesh,
                    slot,
                    view,
                    ref,
                    mask[slot].astype(bool),
                    depth[slot],
                    occlusion=occlusion,
                )
                occluded.append(
                    np.hstack(
                        [
                            im[123:283, cx - 68 : cx + 68]
                            for im in (ref, skin, shadow, ear)
                        ]
                    )
                )
            ears.append(
                np.hstack([im[123:283, cx - 68 : cx + 68] for im in (ref, skin, ear)])
            )
        if slot in JAW_CENTERS:
            cx = JAW_CENTERS[slot]
            lower.append(
                np.hstack(
                    [im[223:381, cx - 135 : cx + 135] for im in (ref, skin, chin)]
                )
            )
    out.mkdir(exist_ok=False)
    if occluded:
        Image.fromarray(np.vstack(occluded)).save(out / OCCLUDED)
    for name, rows in [(EARS, ears), (JAW, lower), (FULL, full)]:
        Image.fromarray(np.vstack(rows)).save(out / name)
    (out / REPORT).write_text(
        json.dumps(
            {
                "reviewId": key,
                "sha256": hashlib.sha256(blob).hexdigest(),
                "skin": SKIN.tolist(),
                "views": records,
            },
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("out", type=Path)
    parser.add_argument("--occlusion", action="store_true")
    parser.add_argument(ONE_SIDE_FLAG, action="store_true", help="대칭 귀의 정면·측면·앞사선·뒤사선 순으로 검수")
    args = parser.parse_args()
    run(args.root.resolve(), args.key, args.out, include_occlusion=args.occlusion, one_side=args.one_side)
