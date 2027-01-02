"""r27.1 측면 고정 두상 실험. 현재는 정면까지 검수한다."""

import argparse
import base64
import json

import numpy as np
from PIL import Image
from scipy.ndimage import (
    distance_transform_edt,
    gaussian_filter,
    gaussian_filter1d,
    map_coordinates,
)

from scripts import head_ear_depth_cache as cache
from scripts import head_material_review as material
from workflow.domains.modeling_studio import (
    contract,
    geometry,
    modeling,
    service,
    topology,
)

trial = cache.trial
review = cache.ear.review
SIDE, FRONT = 2, 0
ORDER = (SIDE, FRONT)
STEP = 2.4
CUT = 156 * STEP
SIZE = 414
MIN_IOU = 0.96
MODEL = "model.glb"
REPORT = "stages.json"
SHEET = "stages.png"
NAME = "SideFirstHead"
YAW = "yaw"


def half_width(mask, depth, *, open_row=int(CUT)):
    """절단 행을 연장해 거리 변환과 필터가 목 아래를 외곽으로 읽지 않게 한다."""
    if open_row is None:
        return _estimate_width(mask, depth)
    if not 0 <= open_row < len(mask) or not mask[open_row].any():
        raise ValueError("연결할 목 단면이 없습니다.")
    rows = np.minimum(np.arange(len(mask)), open_row)
    extended = mask[rows]
    low, high = np.percentile(depth[:open_row + 1][mask[:open_row + 1]], [1, 100])
    width = _estimate_width(extended, depth[rows], limits=(low, high))
    width[open_row + 1:] = 0
    return width


def _estimate_width(mask, depth, *, limits=None):
    """측면 한 장에서만 좌우 반폭의 초깃값을 구한다. AI 깊이는 상대량이다."""
    dist = distance_transform_edt(mask)
    low, high = limits or np.percentile(depth[mask], [1, 100])
    if not high > low:
        raise ValueError("측면 깊이 범위를 확인하세요.")
    normalized = np.clip((depth - low) / (high - low), 0, 1)
    shape = np.sqrt(np.clip(gaussian_filter(dist, 10) / 120, 0, 1))
    width = 126 * (0.52 * shape + 0.48 * normalized) * np.sqrt(1 - np.exp(-dist / 12))
    base = gaussian_filter(np.where(mask, width, 0.0), 1.8)
    return base + ear_weight(X, Y) * (gaussian_filter(normalized, 0.7) * 132 - base)


def ear_weight(x, y):
    t = np.clip((1.6 - np.hypot((x - 161) / 40, (y - 212) / 58)) / 0.6, 0, 1)
    return t * t * (3 - 2 * t)


def check_boundary(points, faces):
    edges = np.sort(
        np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1
    )
    unique, count = np.unique(edges, axis=0, return_counts=True)
    boundary = unique[count == 1]
    ring, degree = np.unique(boundary, return_counts=True)
    if (
        not len(ring)
        or count.max() > 2
        or np.any(degree != 2)
        or np.ptp(points[ring, 1]) > 1e-5
        or abs(points[ring[0], 1] - points[:, 1].min()) > 1e-5
    ):
        raise ValueError("목 아래 열린 경계를 확인하세요.")
    neighbors = {i: [] for i in ring}
    for a, b in boundary:
        neighbors[a].append(b)
        neighbors[b].append(a)
    pending = [ring[0]]
    while pending:
        pending.extend(neighbors.pop(pending.pop(), []))
    if neighbors:
        raise ValueError("목 아래 경계가 여러 개입니다.")
    return len(ring)


def build(width, mask, views, front=None):
    from skimage.measure import marching_cubes

    cols = np.arange(0, 170, STEP)
    rows = np.arange(0, SIZE, STEP)
    yy, zz = np.meshgrid(rows, rows, indexing="ij")
    # 3D 필터의 경계 표본도 절단면의 값을 유지한다.
    sample_rows = np.minimum(np.arange(len(mask)), int(CUT))
    mask, width = mask[sample_rows], width[sample_rows]
    signed = distance_transform_edt(mask) - distance_transform_edt(~mask)
    volume = np.empty((len(cols), len(rows), len(rows)), np.float32)
    for i, x in enumerate(cols):
        coords = [yy, zz]
        side = map_coordinates(signed, coords, order=1, cval=-20)
        span = map_coordinates(width, coords, order=1)
        volume[i] = np.minimum(side, span - x)
        if front is not None:
            limit = front[sample_rows[rows.astype(int)], round(x), None]
            volume[i] = np.minimum(volume[i], limit - zz)
    volume = gaussian_filter(volume, 0.75)
    pts, faces, _, _ = marching_cubes(volume, 0, allow_degenerate=False)
    pts = pts.astype(float) * STEP
    heights = pts[faces, 1]
    keep = (heights.max(1) <= CUT + 1e-6) & (heights.min(1) < CUT - 1e-6)
    used, indices = np.unique(faces[keep], return_inverse=True)
    pts = pts[used]
    faces = indices.reshape(-1, 3)
    # 격자 평활화로 사라지는 이륜과 이개강의 높이를 측면 좌표에서 복원한다.
    y, z = pts[:, 1:].T
    blend = ear_weight(z, y) * (0.96 if front is not None else 1)
    pts[:, 0] += blend * (map_coordinates(width, [y, z], order=1) - pts[:, 0])
    if front is not None:
        # 정면 캐시의 긴 목을 따라 열린 링을 유지한 채 하단만 연장한다.
        pts[:, 1] += 4.8 * np.clip((pts[:, 1] - 341) / (CUT - 341), 0, 1) ** 2
    seam = pts[:, 0] == 0
    other = pts[~seam] * [-1, 1, 1]
    mirror = np.arange(len(pts))
    mirror[~seam] = len(pts) + np.arange(len(other))
    pts = np.vstack([pts, other])
    faces = np.vstack([faces, mirror[faces[:, ::-1]]])
    origin, axes = review.camera(SIDE, views)
    pts[:, 1] = (pts[:, 1] - origin[1]) / axes[1, 1]
    pts[:, 2] = (pts[:, 2] - origin[0]) / axes[0, 2]
    pts[:, 0] /= axes[0, 2]
    a, b, c = pts[faces].transpose(1, 0, 2)
    if np.sum(a * np.cross(b, c)) < 0:
        faces = faces[:, ::-1].copy()
    model = geometry.StudioBinaryModel()
    modeling.append_mesh_geometry(
        model, NAME, pts * 0.001, faces, [0.75, 0.65, 0.55, 1]
    )
    return model.serialize_binary_model()


def validate(scores):
    if not scores or not all(np.isfinite(x) and MIN_IOU <= x <= 1 for x in scores):
        raise ValueError(f"선행 원화 실루엣 검증 실패 {scores}")


REGISTRATION = "registration.npz"
OVERLAY_REV = "r27.3"
PROJECT = "표준-마네킨-두상-측면우선"
CACHE = "mapped.npz"
CONTOURS = "contours.png"
REFERENCE = "reference.png"
GUIDES = {
    FRONT: (
        [0, 20, 190, 244, 287, 344, 387, 413],
        [0, 20, 191, 243, 288, 347, 388, 413],
    ),
}
EAR_ROWS = ([0, 20, 162, 263, 387, 413], [0, 20, 171, 268, 388, 413])
MASK = "mask"
RGB = "rgb"
DEPTH = "depth"
COORDS = "coords"
HASH = "sha256"
Y, X = np.indices((SIZE, SIZE), dtype=float)


def mapped(slot, mask, depth, rgb, folder):
    """r27.1 수동 기준점으로 측면 좌표에서 해당 원화로 역매핑한다."""
    if slot not in ORDER:
        raise ValueError("측면과 정면만 정합할 수 있습니다.")
    sy = Y.copy()
    sx = X.copy()
    if slot != SIDE:
        sy = np.interp(Y, *GUIDES[slot])
        if slot == FRONT:
            t = np.clip((abs(X - 206.5) - 76) / 38, 0, 1)
            sy += t * t * (3 - 2 * t) * (np.interp(Y, *EAR_ROWS) - sy)
        mid = (mask.argmax(1) + SIZE - 1 - mask[:, ::-1].argmax(1)) / 2
        sx += np.interp(sy, np.arange(SIZE), gaussian_filter1d(mid, 4)) - 206.5
    coords = np.stack([sy, sx])
    yy, yx = np.gradient(sy)
    xy, xx = np.gradient(sx)
    jac = yy * xx - yx * xy
    if jac.min() <= 0:
        raise ValueError("정합 좌표가 접혔습니다.")

    def pull(a):
        return map_coordinates(a, coords, order=1, mode="nearest")

    weight = pull(mask.astype(float))
    valid = weight >= 0.5
    field = np.where(
        valid, pull(np.where(mask, depth, 0.0)) / np.maximum(weight, 1e-9), 0
    )
    color = np.stack([pull(c) for c in rgb.transpose(2, 0, 1)], axis=-1)
    path = folder / CACHE
    np.savez_compressed(
        path,
        coords=coords,
        mask=valid,
        rgb=color,
        depth=field,
        slot=slot,
        minJacobian=jac.min(),
    )
    with np.load(path) as saved:
        return saved[MASK], saved[DEPTH], saved[RGB]


def ear_error(field, mask, depth, visible, percentiles, bounds=None):
    """두상 전체에서 정규화하고 같은 레벨의 선끼리 이륜 주변 양방향 거리를 잰다."""
    layers = []
    for a, keep in ((field, mask), (depth, visible)):
        lo, hi = (
            bounds
            if layers and bounds is not None
            else np.percentile(a[keep], percentiles)
        )
        layers.append(np.where(keep, (a - lo) / (hi - lo), 0)[145:281, 108:216])
    region = np.s_[17:119, 19:85]
    errors = []
    for level in np.arange(0.035, 1.25, 0.035):
        curves = []
        for layer in layers:
            above = layer >= level
            curves.append(
                (above != np.roll(above, 1, 0)) | (above != np.roll(above, 1, 1))
            )
        for src, dst in (curves, curves[::-1]):
            dist = (
                distance_transform_edt(~dst) if dst.any() else np.full(dst.shape, 24.0)
            )
            errors.extend(np.minimum(dist[region][src[region]], 24))
    if not errors:
        raise ValueError("귀 등고선이 없습니다.")
    return float(np.mean(errors))


def contour_chart(field, mask, depth, visible, bounds=None):
    side = cache.warp.side
    layers = []
    for a, keep in ((field, mask), (depth, visible)):
        lo, hi = (
            bounds if layers and bounds is not None else np.percentile(a[keep], [2, 98])
        )
        layers.append(
            side.traces(np.where(keep, (a - lo) / (hi - lo), 0), keep, 0.035) > 0
        )
    image = Image.new("RGB", (SIZE * 3, SIZE))
    for i in (1, 2, 3):
        canvas = np.full((*layers[0].shape, 3), side.DARK, np.uint8)
        if i & 1:
            canvas[layers[0]] = side.GOLD
        if i & 2:
            canvas[layers[1]] = side.CYAN
        if i == 3:
            canvas[layers[0] & layers[1]] = 255
        image.paste(Image.fromarray(canvas).resize((SIZE, SIZE)), ((i - 1) * SIZE, 0))
    return image


def ear_gain(mask):
    """정면 캐시의 귀 최대 반폭과 측면 기본형의 기준 반폭으로 배율을 고정한다."""
    return float(gaussian_filter1d(mask.sum(1) * 0.5, 1.5)[162:264].max() / 132)


def fixed_depth_bounds(folder, views, gain):
    mesh = material.assemble(
        geometry.parse_binary_model((folder / MODEL).read_bytes(), readonly=True),
        use_materials=True,
    )
    depth, visible = review.projected(*mesh[:2], views, SIDE, (SIZE, SIZE))
    return [np.percentile(depth[visible], q) * gain for q in EAR_RANGES]


EAR_RANGES = ((2, 98), (1, 100))


def inspect(blob, views, records, folder, side_folder=None):
    mesh = material.assemble(
        geometry.parse_binary_model(blob, readonly=True), use_materials=True
    )
    p, f = mesh[:2]
    from scipy.spatial import cKDTree

    if (
        cKDTree(p).query(p * [-1, 1, 1])[0].max() > 1e-5
        or topology.self_intersections(p * 0.001, f)["count"]
    ):
        raise ValueError("좌우 대칭 또는 자기 교차 오류")
    sheet = Image.new("RGB", (SIZE * 3, SIZE * len(records)))
    scores = []
    ear_scores = []
    bounds = (
        fixed_depth_bounds(side_folder, views, ear_gain(records[FRONT][0]))
        if side_folder
        else [None, None]
    )
    for row, (slot, (mask, field, color)) in enumerate(records.items()):
        depth, visible = review.projected(p, f, views, slot, mask.shape)
        scores.append(float((visible & mask).sum() / (visible | mask).sum()))
        if slot == SIDE:
            raw_scores = [
                ear_error(field, mask, depth, visible, q) for q in ((2, 98), (1, 100))
            ]
            ear_scores = [
                ear_error(field, mask, depth, visible, q, bound)
                for q, bound in zip(EAR_RANGES, bounds, strict=True)
            ]
        gray = material.render(mesh, views, slot)[0]
        overlay = color.copy()
        overlay[visible & ~mask] = [245, 47, 74]
        overlay[mask & ~visible] = [28, 180, 246]
        for i, tile in enumerate((color, gray, overlay)):
            sheet.paste(Image.fromarray(tile), (i * SIZE, row * SIZE))
        contour_chart(
            field, mask, depth, visible, bounds[0] if slot == SIDE else None
        ).save(folder / f"{slot}-{CONTOURS}")
    sheet.save(folder / SHEET)
    report = {
        "earDistancePx": ear_scores,
        "independentEarDistancePx": raw_scores,
        "earBounds": [b.tolist() for b in bounds if b is not None],
        "neckEdges": check_boundary(p, f),
        "slots": list(records),
        "iou": scores,
        "triangles": len(f),
        "cacheHash": cache.digest(folder / CACHE),
        "modelHash": cache.digest(folder / MODEL),
    }

    validate(scores)
    if len(records) > 1:
        previous = json.loads((side_folder / REPORT).read_text())
        if np.any(np.array(ear_scores) > np.array(previous["earDistancePx"]) + 1):
            raise ValueError("측면 귀 등고선이 기본형보다 1px 넘게 달라졌습니다.")
    report["chartHashes"] = {
        name: cache.digest(folder / name)
        for name in [SHEET, *[f"{k}-{CONTOURS}" for k in records]]
    }
    if FRONT in records:
        report["registrationHash"] = cache.digest(
            side_folder.parent / OVERLAY_REV / REGISTRATION
        )
        report["sideHash"] = cache.digest(side_folder / MODEL)
    (folder / REPORT).write_text(json.dumps(report, indent=2))
    return report


def load_source(source):
    inputs = source / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    for slot in ORDER:
        views[slot][YAW] = {SIDE: 90, FRONT: 0}[slot]
    path = inputs / trial.DEPTH / trial.head_sheet.ARCHIVE
    with np.load(path) as a:
        if str(a[HASH]) != cache.ear.fresh.head.REFERENCE_HASH or str(
            a[HASH]
        ) != cache.digest(inputs / REFERENCE):
            raise ValueError("r27.1 전체 셀 깊이와 원화의 해시를 확인하세요.")
    return path, views


def prepare(path, slot, folder):
    if slot not in ORDER:
        raise ValueError("측면과 정면만 사용합니다.")
    folder.mkdir(exist_ok=False)
    with np.load(path) as archive:
        return mapped(
            slot, archive[MASK][slot], archive[DEPTH][slot], archive[RGB][slot], folder
        )


def side_stage(source, out):
    path, views = load_source(source)
    side = prepare(path, SIDE, out)
    blob = build(half_width(*side[:2]), side[0], views)
    (out / MODEL).write_bytes(blob)
    return inspect(blob, views, {SIDE: side}, out)


def create_project(side_folder):
    root = contract.STUDIO_PROJECT_ROOT / PROJECT
    if root.exists():
        raise FileExistsError(root)
    report = json.loads((side_folder / REPORT).read_text())
    validate(report["iou"])
    if report["slots"] != [SIDE] or report["modelHash"] != cache.digest(
        side_folder / MODEL
    ):
        raise ValueError("검증한 측면 모델이 필요합니다.")
    blob = (side_folder / MODEL).read_bytes()
    service.execute_studio_command(
        contract.CREATE_STUDIO_PROJECT,
        {"project": PROJECT, "model": base64.b64encode(blob).decode()},
    )
    if service.read_baseline_model(root, 1) != blob:
        raise ValueError("스튜디오 측면 모델과 검수 파일이 다릅니다.")
    return root


HELIX = [
    (127, 196),
    (130, 181),
    (139, 169),
    (152, 163),
    (165, 162),
    (179, 167),
    (188, 177),
    (192, 189),
    (185, 207),
    (191, 234),
    (194, 251),
    (187, 262),
    (177, 264),
    (160, 258),
    (142, 243),
    (132, 227),
]


def fit_front(width, mask):
    """시험용 정면 폭 추정. 측면 귀 검사를 통과하기 전에는 후면을 만들지 않는다."""
    half = gaussian_filter1d(mask.sum(1) * 0.5, 1.5)
    y = np.arange(SIZE)
    keep = (y < 161) | (y > 264)
    skull = np.interp(y, y[keep], half[keep])
    ratio = gaussian_filter1d(
        skull
        / np.maximum(
            1, np.where((y > 300) | (y < 140), width.max(1), width[:, 205:].max(1))
        ),
        3,
    )

    from PIL import ImageDraw

    boundary = Image.new("L", (SIZE, SIZE))
    ImageDraw.Draw(boundary).polygon(HELIX, fill=1)
    weight = gaussian_filter(
        (distance_transform_edt(np.asarray(boundary) == 0) < 14).astype(float), 4
    )
    ratio += np.clip((Y[:, 0] - 65) / 28, 0, 1) * (gaussian_filter1d(ratio, 6) - ratio)
    base = width * ratio[:, None]
    shaped = base + weight * (ear_gain(mask) * width - base)
    ceiling = gaussian_filter1d(half, 2.5)[:, None] + 2.8
    return shaped - np.logaddexp(0, (shaped - ceiling) / 2) * 2


def read_stage(folder, slots):
    report = json.loads((folder / REPORT).read_text())
    if (
        report["slots"] != list(slots)
        or report["modelHash"] != cache.digest(folder / MODEL)
        or report["cacheHash"] != cache.digest(folder / CACHE)
    ):
        raise ValueError("선행 검수 단계 또는 캐시가 다릅니다.")
    validate(report["iou"])
    if not report.get("neckEdges"):
        raise ValueError("닫힌 목은 사용할 수 없습니다.")
    with np.load(folder / CACHE) as saved:
        return saved[MASK], saved[DEPTH], saved[RGB]


def front_limit(mask, front, source, views):
    edge = SIZE - 1 - mask[:, ::-1].argmax(1)
    field = front[1]
    depth = gaussian_filter((field + field[:, ::-1]) * 0.5, 2)[:, 207:387]
    lateral = np.arange(180)
    weight = np.exp(-((lateral / 12) ** 2))
    smooth = gaussian_filter1d(edge.astype(float), 12)
    center = gaussian_filter1d(depth[:, 0], 12)
    limit = smooth[:, None] + 340 * (depth - center[:, None]) - 0.001 * lateral**2
    limit += weight * (edge - limit[:, 0])[:, None]
    origin, axes = review.camera(SIDE, views)
    folder = source / REVIEWS / OVERLAY_REV
    with np.load(folder / REGISTRATION) as alignment:
        corrected = alignment["front"] + alignment["offset"]
        valid = alignment["valid"]
        sample = np.where(valid, corrected, 0)
        mapped = gaussian_filter(sample, 2) / np.maximum(
            0.001, gaussian_filter(valid.astype(float), 2)
        )
        calibrated = origin[0] + mapped[:, 207:387] * axes[0, 2]
        weight = np.clip((95 - lateral) / 22, 0, 1) * valid[:, 207:387]
        limit += 0.6 * weight * (calibrated - limit)
    fade = np.clip(np.maximum((140 - Y[:, :180]) / 45, (Y[:, :180] - 303) / 32), 0, 1)
    return np.where(
        depth < -0.65,
        SIZE,
        limit + fade**2 * 160 + np.maximum(lateral - 74, 0) ** 2 * 0.12,
    )


def front_stage(source, side_folder, out):
    path, views = load_source(source)
    side = read_stage(side_folder, [SIDE])
    front = prepare(path, FRONT, out)
    registration = source / REVIEWS / OVERLAY_REV
    if cache.digest(out / CACHE) != cache.digest(registration / CACHE):
        raise ValueError("깊이 정합에 사용한 정면 캐시와 일치하지 않습니다.")
    width = fit_front(half_width(*side[:2]), front[0])
    blob = build(
        width, side[0], views, front=front_limit(side[0], front, source, views)
    )
    (out / MODEL).write_bytes(blob)
    return inspect(blob, views, {SIDE: side, FRONT: front}, out, side_folder)


REVIEWS = "reviews"
SIDE_REV = "r27.2"
FRONT_LABEL = "측면 + 정면 · 깊이 정합"
ALL_CHARTS = "combined.png"
EAR_TRACE = "ear-correspondence.png"


SIDE_LABEL = "측면 우선 · 열린 목 · 귀 등고선"
CHART = "primaryContours"
COMPARISON = "comparison"
MODEL_KEY = "model"


def register_stage(root, revision):
    from workflow.domains.modeling_studio import work_review

    folder = root / REVIEWS / revision
    report = json.loads((folder / REPORT).read_text())
    slots = report["slots"]
    if slots != list(ORDER[: len(slots)]) or not slots:
        raise ValueError("검수 순서 오류")
    read_stage(folder, slots)
    chart = f"{SIDE}-{CONTOURS}"
    label = [SIDE_LABEL, FRONT_LABEL][len(slots) - 1]
    if len(slots) > 1:
        chart = ALL_CHARTS
        combined = Image.new("RGB", (SIZE * 3, SIZE * len(slots)))
        for row, slot in enumerate(slots):
            name = f"{slot}-{CONTOURS}"
            if cache.digest(folder / name) != report["chartHashes"][name]:
                raise ValueError("등고선 검수표가 달라졌습니다.")
            with Image.open(folder / name) as image:
                combined.paste(image, (0, row * SIZE))
        if not (folder / chart).exists():
            combined.save(folder / chart)

    def asset(name):
        path = folder / name
        return {"path": str(path.relative_to(root)), "sha256": cache.digest(path)}

    item = {
        "label": f"{revision} {label}",
        "meanIoU": float(np.mean(report["iou"])),
        MODEL_KEY: asset(MODEL),
        COMPARISON: asset(SHEET),
        CHART: asset(chart),
    }
    if (folder / EAR_TRACE).is_file():
        item[work_review.EAR_CORRESPONDENCE] = asset(EAR_TRACE)
    work_review.register(root, {revision: item})
    return work_review.load(root, revision)["sourceHash"]


def main():
    import re

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--front", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"r[0-9]{2}\.[1-9][0-9]*", args.revision):
        parser.error("검수 번호를 확인하세요.")
    root = contract.STUDIO_PROJECT_ROOT / PROJECT
    if args.register:
        print(register_stage(root, args.revision))
    elif args.front:
        print(
            front_stage(root, root / REVIEWS / SIDE_REV, root / REVIEWS / args.revision)
        )
    else:
        print(side_stage(root, root / REVIEWS / args.revision))


if __name__ == "__main__":
    main()
