"""측면우선 r27.15의 정면 귀를 실제 측면 카메라에 역투영하고 귀 뿌리를 국소 정합한다."""

import argparse
import json
import shutil

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter1d, map_coordinates

from scripts import head_contour_passes as contour
from scripts import head_side_first as head
from scripts import head_surface_overlay as overlay

BASE = "r27.15"
TRACE = head.EAR_TRACE
METRICS = "ear-correspondence.json"
ANCHORS = "ear-anchors.npz"
REGIONS = {"upper": (162, 186), "middle": (186, 235), "lobe": (235, 264)}
COLORS = {
    "missing": (55, 130, 255),
    "outside": (255, 62, 40),
    "hidden": (255, 190, 5),
    "inside": (0, 200, 128),
}
RIM_LEVEL = 88
ROOT_STRENGTH = 0.60


def helix():
    mask = Image.new("L", (head.SIZE, head.SIZE))
    ImageDraw.Draw(mask).polygon(head.HELIX, fill=1)
    return np.asarray(mask, dtype=bool)


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def anchors(front):
    """수동 기준선과 정면 실루엣을 같은 행에 놓는다. 이륜 하단은 귓불까지 이어진다."""
    mask = helix()
    rim = head.SIZE - 1 - mask[:, ::-1].argmax(1)
    rim[:162] = 165
    rim[264:] = 188
    rows = np.arange(head.SIZE)
    return {
        "sideRoot": gaussian_filter1d(rim.astype(float), 3),
        "frontRoot": np.interp(rows, overlay.EAR_ROOT_ROWS, overlay.EAR_ROOT_WIDTHS),
        "frontOuter": overlay.MID - front.argmax(1),
    }


def remap(points, views, lines, strength=ROOT_STRENGTH):
    """원화의 귀 뿌리보다 돌출된 얼굴 옆면을 대칭으로 내리고 이륜 안쪽에서는 감쇠한다."""
    front_scale = head.review.camera(head.FRONT, views)[1][0, 0]
    origin, axes = head.review.camera(head.SIDE, views)
    col, row, _ = (points @ axes.T + origin).T
    radius = abs(points[:, 0]) * front_scale
    active = ease((row - 145) / 24) * ease((278 - row) / 23)
    rows = np.arange(head.SIZE)
    rim = np.interp(row, rows, lines["sideRoot"])
    anchor = np.interp(row, rows, lines["frontRoot"])
    fall = ease((col - rim + 9) / 14) * ease((269 - col) / 59)
    excess = np.logaddexp(0, (radius - anchor + 3) / 2) * 2
    change = -strength * excess * fall * (0.36 + 0.64 * ease((col - 180) / 24))
    updated = points.copy()
    updated[:, 0] += np.sign(points[:, 0]) * active * change / front_scale
    return updated


def reprojection(points, faces, views, front, side):
    """정면 왼쪽 귀만 측면 카메라로 검사한다. 가려진 표본은 대응 성공에서 제외한다."""
    fo, fa = head.review.camera(head.FRONT, views)
    so, sa = head.review.camera(head.SIDE, views)
    target, _, rgb = front
    z, visible = head.review.projected(points, faces, views, head.FRONT, target.shape)
    d, valid = head.review.projected(points, faces, views, head.SIDE, target.shape)
    xyz = (np.stack([head.X, head.Y, z], axis=-1) - fo) @ np.linalg.inv(fa).T
    u, y, depth = (xyz @ sa.T + so).transpose(2, 0, 1)
    column = np.rint(u).astype(int).clip(0, head.SIZE - 1)
    row = np.rint(y).astype(int).clip(0, head.SIZE - 1)
    inside = helix()[row, column] & valid[row, column]
    root = np.interp(head.Y, overlay.EAR_ROOT_ROWS, overlay.EAR_ROOT_WIDTHS)
    expected = (
        target & (head.Y >= 162) & (head.Y <= 263) & (overlay.MID - head.X >= root)
    )
    gap = map_coordinates(d, [y, u], order=1) - depth
    found = expected & visible & inside
    masks = {
        "missing": expected & ~visible,
        "outside": expected & visible & ~inside,
        "hidden": found & (gap > 1),
        "inside": found & (gap <= 1),
    }
    panel = rgb.copy()
    profile = side[2].copy()
    for key, selection in masks.items():
        panel[selection] = COLORS[key]
        if key != "missing":
            profile[row[selection], column[selection]] = COLORS[key]

    def counts(area):
        return {key: int((selection & area).sum()) for key, selection in masks.items()}

    stats = {
        name: counts((head.Y >= a) & (head.Y < b)) for name, (a, b) in REGIONS.items()
    }
    stats["total"] = counts(expected)
    stats["coverage"] = float(masks["inside"].sum() / expected.sum())
    return stats, panel, profile


def render(blob, views, front, side):
    mesh = head.material.assemble(
        head.geometry.parse_binary_model(blob, readonly=True), use_materials=True
    )
    stats, panel, profile = reprojection(*mesh[:2], views, front, side)
    front_gray = head.material.render(mesh, views, head.FRONT)[0]
    side_gray = head.material.render(mesh, views, head.SIDE)[0]
    tiles = [image[145:280, 45:125] for image in (front[2], front_gray, panel)]
    tiles.extend(image[145:280, 110:240] for image in (profile, side_gray))
    return stats, np.hstack(tiles)


def restore_inner_depth(points, side, views, bounds):
    """측면 전체 셀의 깊이를 고정 눈금으로 환산하고 이륜 가장자리에서는 복원량을 줄인다."""
    valid, field, _ = side
    low, high = np.percentile(field[valid], [1, 100])
    if high <= low:
        raise ValueError("측면 깊이 범위를 확인하세요.")
    calibrated = (field - low) / (high - low) * np.ptp(bounds) + bounds[0]
    origin, axes = head.review.camera(head.SIDE, views)
    col, row, _ = (points @ axes.T + origin).T
    depth = map_coordinates(calibrated, [row, col], order=1)
    m = helix()
    dist = map_coordinates(
        distance_transform_edt(m) - distance_transform_edt(~m), [row, col], order=1
    )
    weight = ease((dist + 2) / 9) * 0.85
    result = points.copy()
    result[:, 0] += np.sign(result[:, 0]) * weight * (depth - abs(result[:, 0]))
    return result


def generate(root, revision, restore=False):
    reviews = root / head.REVIEWS
    base = reviews / BASE
    folder = reviews / revision
    side_folder = reviews / head.SIDE_REV
    side = head.read_stage(side_folder, [head.SIDE])
    front = head.read_stage(base, list(head.ORDER))
    _, views = head.load_source(root)
    folder.mkdir()
    shutil.copyfile(base / head.CACHE, folder / head.CACHE)
    np.savez_compressed(folder / ANCHORS, **anchors(front[0]))
    p, f = contour.mesh(base)
    with np.load(folder / ANCHORS) as lines:
        mapped = remap(p, views, lines, 0.8 if restore else ROOT_STRENGTH)
        if restore:
            bounds = head.fixed_depth_bounds(
                side_folder, views, head.ear_gain(front[0])
            )
            mapped = restore_inner_depth(mapped, side, views, bounds[1])
        shortfall = (
            lines["frontOuter"]
            - overlay.MID
            + head.review.projected(mapped, f, views, head.FRONT, front[0].shape)[
                1
            ].argmax(1)
        )
    scale = head.review.camera(head.FRONT, views)[1][0, 0]
    amount = np.clip(np.median(shortfall[186:235]), 0, 1) / scale
    if restore:
        amount = min(amount, 0.4)
    stroke = contour.Stroke("이륜 외측", contour.X_AXIS, RIM_LEVEL, 8, amount)
    updated, groups = contour.move(mapped, f, stroke)
    model = head.geometry.StudioBinaryModel()
    head.modeling.append_mesh_geometry(
        model, head.NAME, updated * 0.001, f, [0.75, 0.65, 0.55, 1]
    )
    blob = model.serialize_binary_model()
    (folder / head.MODEL).write_bytes(blob)
    saved, _ = contour.mesh(folder)
    error = contour.verify(mapped, saved, groups, stroke)
    before, first = render((base / head.MODEL).read_bytes(), views, front, side)
    after, last = render(blob, views, front, side)
    comparison = Image.fromarray(np.vstack([first, last]))
    comparison.resize((1500, 810), Image.Resampling.NEAREST).save(folder / TRACE)
    report = {
        "restoreInner": restore,
        "source": BASE,
        "sourceHash": head.cache.digest(base / head.MODEL),
        "anchorHash": head.cache.digest(folder / ANCHORS),
        "before": before,
        "after": after,
        "levelErrorMm": error,
        "samples": sum(map(len, groups)),
    }
    (folder / METRICS).write_text(json.dumps(report, indent=2))
    if after["coverage"] <= before["coverage"]:
        raise ValueError("귀 영역 대응률이 개선되지 않았습니다.")
    print(report, flush=True)
    print(
        head.inspect(
            blob, views, {head.SIDE: side, head.FRONT: front}, folder, side_folder
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--restore-inner", action="store_true")
    args = parser.parse_args()
    if not overlay.REVISION.fullmatch(args.revision):
        parser.error("검수 번호를 확인하세요.")
    generate(
        head.contract.STUDIO_PROJECT_ROOT / head.PROJECT,
        args.revision,
        args.restore_inner,
    )
