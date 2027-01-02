"""정면과 측면의 독립 깊이 표면을 공통 좌표계에 배치하고 충돌을 가시화한다."""

import argparse
import json
import re

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion, gaussian_filter, gaussian_filter1d
from scipy.spatial.transform import Rotation

from scripts import head_side_first as head
from workflow.domains.modeling_studio import contacts, work_review

SIDE_NAME = "SideRed"
FRONT_NAME = "FrontBlue"
RED = [0.95, 0.025, 0.015, 1]
BLUE = [0.015, 0.14, 1, 1]
SIDE_FILE = "side-red.glb"
FRONT_FILE = "front-blue.glb"
BEFORE = "before.glb"
GRID = "nine.png"
RAW_GRID = "before-nine.png"
DIFF = "difference.png"
OFFSETS = "registration.npz"
SUMMARY = "overlay.json"
PITCHES = (45, 0, -45)
YAWS = (-45, 0, 45)
MID = 206.5
REGIONS = {
    "forehead": (65, 150, 0, 75),
    "eyes": (163, 219, 15, 80),
    "nose": (210, 265, 0, 23),
    "cheeks": (218, 268, 36, 98),
    "ear": (164, 262, 111, 148),
    "jaw": (275, 332, 28, 90),
}
REVISION = re.compile(r"r[0-9]{2}\.[1-9][0-9]*")
SIDE_REV = "r27.2"
LABEL = "정면 파랑 · 측면 빨강 · 9방향 교차 검수"
ADAPTIVE = "adaptive.png"
LEVELS = "levels.json"
GAP_LIMIT = 6
FACE_SCALE = 380
CONTACT_IMAGE = "contacts.png"


def front_surface(field, valid, views):
    """깊이가 끊긴 가림 경계 너머로 삼각형을 잇지 않는다."""
    origin, axes = head.review.camera(head.SIDE, views)
    points = np.stack(
        [(head.X - MID) / axes[0, 2], (head.Y - origin[1]) / axes[1, 1], field], axis=-1
    )
    idx = np.arange(field.size).reshape(field.shape)
    a, b, c, d = idx[:-1, :-1], idx[1:, :-1], idx[:-1, 1:], idx[1:, 1:]
    faces = np.concatenate(
        [np.stack(t, axis=-1).reshape(-1, 3) for t in ((a, b, c), (b, d, c))]
    )
    keep = valid.ravel()[faces].all(1) & (
        np.ptp(field.ravel()[faces], axis=1) < GAP_LIMIT
    )
    used, indices = np.unique(faces[keep], return_inverse=True)
    return points.reshape(-1, 3)[used], indices.reshape(-1, 3)


def serialize(*parts):
    model = head.geometry.StudioBinaryModel()
    for name, color, (p, f) in parts:
        head.modeling.append_mesh_geometry(model, name, p * 0.001, f, color)
    return model.serialize_binary_model()


def grid(blob, views):
    mesh = head.material.assemble(
        head.geometry.parse_binary_model(blob, readonly=True), use_materials=True
    )
    p, f, n, colors, labels = mesh
    origin, axes = head.review.camera(head.FRONT, views)
    pivot = np.linalg.solve(axes, np.array([MID, MID, 0]) - origin)
    size = head.SIZE
    sheet = Image.new("RGB", (3 * size, 3 * size))
    for i, pitch in enumerate(PITCHES):
        for j, yaw in enumerate(YAWS):
            rotation = Rotation.from_euler("yx", [yaw, pitch], degrees=True)
            rotated = (
                rotation.apply(p - pivot) * 0.87 + pivot,
                f,
                rotation.apply(n),
                colors,
                labels,
            )
            tile = head.material.render(rotated, views, head.FRONT)[1]
            panel = Image.fromarray(tile)
            ImageDraw.Draw(panel).text(
                (9, 9), f"yaw {yaw:+d}   pitch {pitch:+d}", fill="white"
            )
            sheet.paste(panel, (j * size, i * size))
    return sheet


def register_depth(z, side_depth, valid):
    """공통 가시 영역의 저주파 잔차만 이동한다. 윤곽과 가림 경계는 고정한다."""
    reliable = (
        binary_erosion(valid, iterations=3)
        & (np.hypot(*np.gradient(z)) < 3)
        & (np.hypot(*np.gradient(side_depth)) < 3)
    )
    residual = np.where(reliable, side_depth - z, 0)
    smooth = gaussian_filter(residual, 14) / np.maximum(
        0.2, gaussian_filter(reliable.astype(float), 14)
    )
    offset = np.clip((smooth + smooth[:, ::-1]) * 0.5, -10, 10)
    confidence = gaussian_filter((reliable & reliable[:, ::-1]).astype(float), 4)
    return offset * confidence, reliable


def draw_gap(delta, common):
    panel = np.zeros((*common.shape, 3), np.uint8)
    panel[common] = [65, 65, 65]
    intensity = np.clip(abs(delta) / 20, 0, 1)
    for region, color in ((delta > 0, [40, 140, 255]), (delta < 0, [255, 65, 40])):
        chosen = common & region
        panel[chosen] = 65 + (np.array(color) - 65) * intensity[chosen, None]
    panel[common & (abs(delta) < 0.6)] = 255
    return Image.fromarray(panel)


def measure(delta, common):
    result = {}
    for name, (top, bottom, left, right) in REGIONS.items():
        selected = (
            common
            & (head.Y >= top)
            & (head.Y < bottom)
            & (abs(head.X - MID) >= left)
            & (abs(head.X - MID) < right)
        )
        values = delta[selected]
        result[name] = {
            "samples": len(values),
            "meanAbsMm": float(abs(values).mean()) if len(values) else None,
            "signedMedianMm": float(np.median(values)) if len(values) else None,
        }
    return result


def crossings(side, front, folder, index, views):
    """정면 삼각형을 크기별로 나눠 큰 면이 모든 탐색 반경을 늘리지 않게 한다."""
    a = side[0][side[1]]
    b = front[0][front[1]]
    groups = np.floor(np.ptp(b, axis=1).max(1)).astype(int)
    hits = []
    eps = 1e-9
    for group in np.unique(groups):
        ids = np.flatnonzero(groups == group)
        for j, i in contacts.cross_candidates(b[ids], a, eps):
            i = i - len(ids)
            j = ids[j]
            k = contacts.intersects(a[i], b[j], eps)
            if len(k):
                hits.append(np.column_stack((i[k], j[k])))
    pairs = np.vstack(hits) if hits else np.empty((0, 2), int)
    np.save(folder / f"pairs-{index}.npy", pairs)
    marked = np.zeros((head.SIZE, head.SIZE, 3), np.uint8)
    marked[...] = [16, 22, 32]
    if len(pairs):
        positions = b[pairs[:, 1]].mean(axis=1)
        origin, axes = head.review.camera(head.SIDE, views)
        x = np.rint(positions[:, 0] * axes[0, 2] + MID).astype(int)
        y = np.rint(positions[:, 1] * axes[1, 1] + origin[1]).astype(int)
        marked[y, x] = [255, 218, 65]
    return len(pairs), marked


# r27.1 정면 원화에서 외이의 얼굴 쪽 경계를 읽은 행별 반폭이다.
EAR_ROOT_ROWS = (162, 174, 190, 210, 230, 250, 263)
EAR_ROOT_WIDTHS = (114, 113, 111, 108, 104, 100, 96)
MATCHES = "matches.npz"
EAR = "ear"


def common_structures(side_z, common, views):
    """측면에 투영한 위치가 이륜 안쪽이고 정면에서도 귀인 표본만 대응시킨다."""
    origin, axes = head.review.camera(head.SIDE, views)
    lateral = abs(head.X - MID)
    red = Image.new("L", (head.SIZE, head.SIZE))
    ImageDraw.Draw(red).polygon(head.HELIX, fill=1)
    columns = np.clip(
        np.rint(origin[0] + axes[0, 2] * side_z).astype(int), 0, head.SIZE - 1
    )
    side_ear = np.asarray(red)[head.Y.astype(int), columns].astype(bool)
    root = np.interp(head.Y, EAR_ROOT_ROWS, EAR_ROOT_WIDTHS)
    front_ear = (
        (head.Y >= EAR_ROOT_ROWS[0]) & (head.Y <= EAR_ROOT_ROWS[-1]) & (lateral >= root)
    )
    return (
        common & (front_ear == side_ear),
        common & front_ear & side_ear,
        common & front_ear,
    )


def fit_contour_offsets(front, side, common, views):
    """기준선 주변에서만 잔차를 샘플링하고 귀·얼굴을 분리해 저주파 이동량을 구한다."""
    matched, ear, expected = common_structures(side, common, views)
    lateral = abs(head.X - MID)
    samples = np.zeros_like(common)
    adjustment = np.zeros_like(front)
    for name, (top, bottom, left, right) in REGIONS.items():
        region = (
            matched
            & (head.Y >= top)
            & (head.Y < bottom)
            & (lateral >= left)
            & (lateral < right)
        )
        if name == EAR:
            region = ear
        for level in local_levels(side, region):
            samples |= region & (abs(side - level) < 0.6)
    for area, sigma, bound in ((ear, 4, 8), (matched & ~ear, 8, 5)):
        usable = samples & area
        if not usable.any():
            continue
        residual = np.where(usable, np.clip(side - front, -bound, bound), 0)
        weight = gaussian_filter(usable.astype(float), sigma)
        smooth = gaussian_filter(residual, sigma) / np.maximum(weight, 0.01)
        adjustment += smooth * gaussian_filter(area.astype(float), 1.5) * area
    adjustment = (adjustment + adjustment[:, ::-1]) * 0.5
    adjustment *= np.clip(lateral / 14, 0, 1) * matched * matched[:, ::-1]
    return adjustment, matched, ear, expected, samples


def build(root, folder, refine=False):
    path, views = head.load_source(root)
    side_folder = root / head.REVIEWS / SIDE_REV
    mask, _, _ = head.read_stage(side_folder, [head.SIDE])
    side = head.material.assemble(
        head.geometry.parse_binary_model(
            (side_folder / head.MODEL).read_bytes(), readonly=True
        ),
        use_materials=True,
    )[:2]
    valid, field, _ = head.prepare(path, head.FRONT, folder)
    valid = valid & valid[:, ::-1] & (head.Y <= head.CUT)
    field = (field + field[:, ::-1]) * 0.5
    origin, axes = head.review.camera(head.SIDE, views)
    center = field[:, 207]
    profile = head.SIZE - 1 - mask[:, ::-1].argmax(1)
    anchors = (head.Y[:, 0] >= 40) & (head.Y[:, 0] < 250) & valid[:, 207]
    scale, shift = np.polyfit(center[anchors], profile[anchors], 1)
    #  원화 외곽의 AI 배경 혼입과 단면 밖의 깊이는 관측에서 제외한다.
    valid &= (field > -0.74) & (field < -0.27)
    z = (field * scale + shift - origin[0]) / axes[0, 2]
    camera_origin, camera_axes = head.review.camera(head.FRONT, views)
    # 측면 셀의 높이와 배율을 사용해 정면 표면과 같은 격자로 투영한다.
    projected = side[0].copy()
    projected[:, 0] *= axes[0, 2] / camera_axes[0, 0]
    projected[:, 0] += (MID - camera_origin[0]) / camera_axes[0, 0]
    projected[:, 1] = (
        projected[:, 1] * axes[1, 1] + origin[1] - camera_origin[1]
    ) / camera_axes[1, 1]
    side_z, visible = head.review.projected(
        projected, side[1], views, head.FRONT, valid.shape
    )
    common = visible & valid
    # 측면 이륜 중심과 정면 양 귀의 깊이를 한 쌍의 기준점으로 사용한다.
    ears = valid & (abs(head.X - MID) > 120) & (head.Y > 180) & (head.Y < 235)
    ear_center = np.median(field[ears])
    target = (161 - origin[0]) / axes[0, 2]
    # 정중선의 행별 전후 위치를 고정하고 이륜이 있는 깊이까지 배율을 점진적으로 바꾼다.
    anchor = (profile - origin[0]) / axes[0, 2]
    ear_scale = (anchor[210] - target) / (center[210] - ear_center)
    lateral = abs(head.X - MID)
    ratio = np.clip((lateral - 75) / 42, 0, 1)
    gain = FACE_SCALE / axes[0, 2] + (
        ear_scale - FACE_SCALE / axes[0, 2]
    ) * ratio**2 * (3 - 2 * ratio)
    baseline = gaussian_filter1d(anchor, 6)
    average = gaussian_filter1d(center, 6)
    adjusted = baseline[:, None] + (field - average[:, None]) * gain
    spine = anchor[:, None] - baseline[:, None] - (center - average)[:, None] * gain
    adjusted += spine * np.exp(-((lateral / 15) ** 2))
    offset, reliable = register_depth(adjusted, side_z, common)
    offset *= 1 - np.exp(-((lateral / 16) ** 2))
    offset += adjusted - z
    if refine:
        z = z + offset
        offset, matched, ear, expected, samples = fit_contour_offsets(
            z, side_z, common, views
        )
        np.savez_compressed(
            folder / MATCHES,
            matched=matched,
            ear=ear,
            expected=expected,
            samples=samples,
        )
    np.savez_compressed(
        folder / OFFSETS,
        front=z,
        side=side_z,
        valid=valid,
        common=common,
        reliable=reliable,
        offset=offset,
    )
    red = (SIDE_NAME, RED, side)
    (folder / SIDE_FILE).write_bytes(serialize(red))
    report = {
        "scale": float(scale),
        "shift": float(shift),
        "sourceHash": head.cache.digest(side_folder / head.MODEL),
        "cacheHash": head.cache.digest(folder / head.CACHE),
        "stages": [],
    }
    sheet = Image.new("RGB", (head.SIZE * 2, head.SIZE))
    intersections = sheet.copy()
    for i, (depth, model, chart) in enumerate(
        ((z, BEFORE, RAW_GRID), (z + offset, head.MODEL, GRID))
    ):
        front = front_surface(depth, valid, views)
        blue = (FRONT_NAME, BLUE, front)
        if i:
            (folder / FRONT_FILE).write_bytes(serialize(blue))
        blob = serialize(red, blue)
        (folder / model).write_bytes(blob)
        grid(blob, views).save(folder / chart)
        delta = depth - side_z
        sheet.paste(draw_gap(delta, common), (i * head.SIZE, 0))
        count, marks = crossings(side, front, folder, i, views)
        marks[common & (marks[:, :, 0] == 16)] = [49, 56, 72]
        intersections.paste(Image.fromarray(marks), (i * head.SIZE, 0))
        report["stages"].append(
            {
                "contact": count,
                "regions": measure(delta, common),
                "meanAbsMm": float(abs(delta[common]).mean()),
                "modelHash": head.cache.digest(folder / model),
            }
        )
        if refine:
            report["stages"][-1]["correspondence"] = {
                "frontEar": int(expected.sum()),
                "matchingEar": int(ear.sum()),
                "earMeanAbsMm": float(abs(delta[ear]).mean()),
                "matchedMeanAbsMm": float(abs(delta[matched]).mean()),
            }
    sheet.save(folder / DIFF)
    intersections.save(folder / CONTACT_IMAGE)
    (folder / SUMMARY).write_text(json.dumps(report, indent=2))
    return report


def local_levels(reference, region):
    """측면 기준의 유효 깊이 분포에서 비균등 간격을 만들고 촘촘한 선을 합친다."""
    values = reference[region]
    if values.size < 32:
        return []
    levels = []
    for value in np.percentile(values, [3, 8, 15, 24, 36, 50, 64, 76, 85, 92, 97]):
        if not levels or value - levels[-1] >= 0.75:
            levels.append(float(value))
    return levels


def adaptive_chart(folder):
    from scipy.ndimage import binary_erosion

    with np.load(folder / OFFSETS) as archive:
        side = archive["side"]
        raw = archive["front"]
        corrected = raw + archive["offset"]
        common = archive["common"]
    matched = common
    ear = common
    if (folder / MATCHES).exists():
        with np.load(folder / MATCHES) as masks:
            matched = masks["matched"]
            ear = masks["ear"]
    levels = {}
    sheet = Image.new("RGB", (900, 3 * 250), (15, 22, 35))
    draw = ImageDraw.Draw(sheet)
    for index, (name, (top, bottom, left, right)) in enumerate(REGIONS.items()):
        region = np.s_[top:bottom, 207 + left : 207 + right]
        valid = (ear if name == EAR else matched)[region]
        heights = local_levels(side[region], valid)
        levels[name] = heights
        for col, moving in enumerate((raw, corrected)):
            panel = np.zeros((*valid.shape, 3), np.uint8)
            panel[valid] = [36, 45, 57]
            lines = []
            for field in (side, moving):
                part = field[region]
                line = np.zeros_like(valid)
                for height in heights:
                    above = part >= height
                    for axis in (0, 1):
                        adjacent = np.roll(part, 1, axis)
                        line |= (above != (adjacent >= height)) & (
                            abs(part - adjacent) < GAP_LIMIT
                        )
                lines.append(line & binary_erosion(valid))
            panel[lines[0]] = [255, 72, 64]
            panel[lines[1]] = [65, 155, 255]
            panel[lines[0] & lines[1]] = 255
            tile = Image.fromarray(panel)
            scale = min(210 / tile.width, 210 / tile.height)
            tile = tile.resize(
                (round(tile.width * scale), round(tile.height * scale)),
                Image.Resampling.NEAREST,
            )
            x = (index % 2) * 450 + col * 225
            y = (index // 2) * 250
            sheet.paste(tile, (x + (225 - tile.width) // 2, y + 24))
            draw.text(
                (x + 6, y + 5),
                f"{name}  {'after' if col else 'before'}  {len(heights)} levels",
                fill="white",
            )
    sheet.save(folder / ADAPTIVE)
    (folder / LEVELS).write_text(json.dumps(levels, indent=2))


def register(root, revision):
    folder = root / head.REVIEWS / revision
    report = json.loads((folder / SUMMARY).read_text())

    def file(name):
        path = folder / name
        return {"path": str(path.relative_to(root)), "sha256": head.cache.digest(path)}

    _, views = head.load_source(root)
    side = root / head.REVIEWS / SIDE_REV
    side_mask = head.read_stage(side, [head.SIDE])[0]
    if report["sourceHash"] != head.cache.digest(side / head.MODEL) or report[
        "cacheHash"
    ] != head.cache.digest(folder / head.CACHE):
        raise ValueError("입력 자료가 변경됐습니다.")
    with np.load(folder / head.CACHE) as saved:
        front_mask = saved[head.MASK]
    model = folder / head.MODEL
    if report["stages"][-1]["modelHash"] != head.cache.digest(model):
        raise ValueError("검수한 중첩 모델이 아닙니다.")
    mesh = head.material.assemble(
        head.geometry.parse_binary_model(model.read_bytes(), readonly=True),
        use_materials=True,
    )
    scores = []
    for slot, target in ((head.SIDE, side_mask), (head.FRONT, front_mask)):
        _, shown = head.review.projected(*mesh[:2], views, slot, target.shape)
        scores.append((shown & target).sum() / (shown | target).sum())
    item = {
        "label": f"{revision} {LABEL}",
        "meanIoU": float(np.mean(scores)),
        work_review.MODEL: file(head.MODEL),
        work_review.COMPARISON: file(GRID),
        work_review.OVERLAY_LEVELS: file(ADAPTIVE),
        work_review.OVERLAY_BEFORE: file(RAW_GRID),
        work_review.OVERLAY_GAPS: file(DIFF),
        work_review.OVERLAY_CONTACTS: file(CONTACT_IMAGE),
    }
    work_review.register(root, {revision: item})
    return work_review.load(root, revision)["sourceHash"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--refine", action="store_true")
    parser.add_argument("--register", action="store_true")
    args = parser.parse_args()
    if not REVISION.fullmatch(args.revision):
        parser.error("검수 번호를 확인하세요.")
    root = head.contract.STUDIO_PROJECT_ROOT / head.PROJECT
    if args.register:
        print(register(root, args.revision))
    else:
        folder = root / head.REVIEWS / args.revision
        print(build(root, folder, args.refine))
        adaptive_chart(folder)
