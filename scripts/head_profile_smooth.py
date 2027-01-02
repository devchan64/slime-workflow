"""r27.1 측면 깊이에서 넓은 두상과 턱의 국소 패임을 완화한다."""

import hashlib
import json

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

from scripts import head_profile_fit as fit
from scripts.head_profile_fit import display_glb, ear, geometry
from scripts.head_surface_restore import skin_weights
from workflow.domains.modeling_studio import contour_shape

LEVEL_OPTION = "--level-request"
PATH_OPTION = "--path-request"
ZONES = {
    "skull": np.s_[55:143, 90:300],
    "temple": np.s_[143:185, 211:270],
    "cheek": np.s_[215:258, 215:300],
    "jaw": np.s_[275:336, 208:315],
}
SIGMA = 6


def correction(depth, mask):
    """두 평활 반경의 차로 완만한 이차 곡면의 수축을 상쇄한다."""
    src = np.where(mask, depth, 0.0)

    def blur(scale):
        return gaussian_filter(src, scale) / np.maximum(
            gaussian_filter(mask.astype(float), scale), 1e-8
        )

    return (2 * blur(SIGMA) - blur(SIGMA * np.sqrt(2)) - src) * fit.smooth(
        (distance_transform_edt(mask) - 10) / 12
    )


def metrics(depth, mask):
    delta = correction(depth, mask)
    return {
        name: np.percentile(abs(delta[zone]), [90, 99, 100]).tolist()
        for name, zone in ZONES.items()
    }


def restore(model, p, f, al):
    slot = ear.review.SIDE
    o, a = ear.review.camera(slot, al)
    mirrored = p.copy()
    mirrored[:, 0] = -abs(p[:, 0])
    u, v, r = (mirrored * 1000 @ a.T + o).T
    x, y, z = p.T * 1000
    s = fit.smooth
    weight = skin_weights(p) * s((r - 19) / 15) * s((y - 726) / 20)
    weight *= 1 - s((49 - abs(z + 19)) / 16) * s((53 - abs(y - 814)) / 17)
    for target in model.meshes[0]["primitives"][0][display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        weight[np.any(delta != 0, axis=1)] = 0
    q = p.copy()
    for _ in range(3):
        depth, m = ear.render(q, f, al, slot)
        _, visible = ear.render(q, f, al, 0)
        origin, axes = ear.review.camera(0, al)
        fx, fy, _ = (mirrored * 1000 @ axes.T + origin).T
        border = map_coordinates(distance_transform_edt(visible), [fy, fx], order=1)
        diff = correction(depth, m)
        diff *= s((distance_transform_edt(m) - 17) / 17)
        gain = map_coordinates(diff, [v, u], order=1)
        gap = map_coordinates(depth, [v, u], order=1) - abs(q[:, 0]) * 1000
        gain *= s((3 - abs(gap)) / 2) * s((border - 2) / 7)
        q[:, 0] += np.sign(x) * weight * np.clip(gain, -0.55, 0.65) * 0.00085

    return q.astype("f").astype(float)


JAW_OPTION = "--jaw"


def fit_jaw(p, f, al, ref, target):
    """여섯 기준선 정합 후 귀 아래와 턱 사이의 큰 흐름만 반영한다."""
    slot = ear.review.SIDE
    depth, visible = ear.render(p, f, al, slot)
    reg, valid, coords, stats = fit.warp.align(ref, target, depth, visible, facial=True)
    if stats["both"][fit.warp.EDGE_MAE][0] > fit.warp.MAX_EDGE_MAE_PX:
        raise ValueError("이륜 정합을 확인하세요.")
    s = fit.smooth
    m = valid & target
    y, x = np.indices(m.shape)
    zone = (
        s((x - 175) / 43)
        * s((320 - x) / 40)
        * s((y - 245) / 45)
        * s((350 - y) / 32)
        * s((distance_transform_edt(m) - 3) / 15)
    )
    diff = (ref - ref[260, 245]) * fit.DEPTH_SCALE - (reg - reg[260, 245])
    shift, _ = fit.warp.project_residual(
        gaussian_filter(zone * np.clip(np.nan_to_num(diff), -9, 9), 15), valid, coords
    )
    o, a = ear.review.camera(slot, al)
    pp = p.copy()
    pp[:, 0] = -abs(pp[:, 0])
    u, v, r = (pp * 1000 @ a.T + o).T
    gain = (
        map_coordinates(shift, [v, u], order=1)
        * s((r - 22) / 26)
        * s((v - 248) / 28)
        * s((v - 257 + u - 210) / 34)
    )
    o, a = ear.review.camera(0, al)
    fx, fy, _ = (pp * 1000 @ a.T + o).T
    border = map_coordinates(
        distance_transform_edt(ear.render(p, f, al, 0)[1]), [fy, fx], order=1
    )
    gain *= s((border - 1) / 24) * s((u - 200) / 40) * s((315 - u) / 35)
    q = p.copy()
    q[:, 0] += 0.0005 * np.sign(p[:, 0]) * gain
    return q.astype("f").astype(float)


def restore_lower_face(points):
    """r27.179에서 목 단면의 국소 돌출을 줄이고 턱밑까지 연속적으로 연결한다."""
    x, y, z = points.T * 1000
    s = fit.smooth
    q = lobule(points)
    width = abs(x)
    rho = np.hypot(x, z + 14)
    # 목 둘레를 일정하게 펴되 밑면 중심과 턱은 보호한다.
    w = s((746 - y) / 17) * s((43 - z) / 17) * s((rho - 20) / 16)
    target = 41.1 + 0.0008 * (y - 729) ** 2
    q[:, 0] += 0.001 * x * w * (target / np.maximum(rho, 18) - 1) * 0.93
    target_z = (
        -15.4
        + 1.95 * s((y - 710) / 21)
        + 41.5 * np.sqrt(np.maximum(0.04, 1 - (q[:, 0] * 1000 / 42.5) ** 2))
    )
    q[:, 2] += (
        0.001
        * ((target_z - z) * 0.78 + 0.39 * s((y - 713) / 12))
        * s((742 - y) / 14)
        * s((y - 704) / 10)
        * s((z - 2) / 14)
        * s((46 - z) / 13)
    )
    # 하악각 뒤쪽을 파지 않고 하악체 앞쪽의 넓은 면을 채운다.
    q[:, 0] += (
        0.001
        * np.sign(x)
        * 4.7
        * np.exp(-0.5 * (((z - 30) / 19) ** 2 + ((y - 751) / 13) ** 2))
        * s((width - 17) / 19)
        * s((z + 3) / 24)
        * s((y - 728) / 15)
    )
    return q.astype("f").astype(float)


def lobule(points):
    """연결된 귓불 아래쪽의 둥근 면과 얼굴 쪽으로 돌아가는 골을 함께 조형한다."""
    x, y, z = points.T * 1000
    width = abs(x)
    s = fit.smooth
    dome = np.exp(-0.5 * (((y - 790) / 5.8) ** 2 + ((z + 16) / 7.5) ** 2))
    root = np.exp(-0.5 * (((y - 789) / 6) ** 2 + ((z + 6) / 3.6) ** 2))
    q = points.copy()
    q[:, 0] += (
        0.001
        * np.sign(x)
        * (2.8 * dome * s((width - 64) / 12) - 1.5 * root * s((width - 53) / 12))
    )
    q[:, 2] += 0.0014 * dome * s((width - 57) / 12)
    q[:, 1] -= 0.0012 * dome * s((width - 62) / 10)
    return q.astype("f").astype(float)


def chin(points, strength):
    """r27.1 하악각과 턱끝 사이를 양쪽으로 넓히고 입술·귀·턱끝 중심은 고정한다."""
    x, y, z = points.T * 1000
    lateral = abs(x)
    s = fit.smooth
    angle = (
        1.9
        * np.exp(-0.5 * (((y - 768) / 8) ** 2 + ((z - 2) / 19) ** 2))
        * s((lateral - 36) / 15)
        * s((785 - y) / 9)
    )
    bridge = np.exp(
        -0.5
        * (((y - 753) / 14) ** 2 + ((lateral - 25) / 18) ** 2 + ((z - 65) / 21) ** 2)
    )
    bridge *= s((z - 32) / 18) * s((y - 723) / 14) * s((786 - y) / 20) * s(lateral / 19)
    bridge *= s(np.hypot(np.maximum(lateral - 20, 0), np.maximum(765 - y, 0)) / 16)
    q = points.copy()
    q[:, 0] += 0.001 * np.sign(x) * (angle + strength * bridge)
    return q.astype("f").astype(float)


CHIN_OPTION = "--chin-mm"
LOWER_OPTION = "--lower-face"


FAIR_OPTION = "--fair-jaw"


def fair_jaw(points, faces, aligned):
    """r27.181에서 턱밑에 집중된 굴곡을 줄인다. 가려진 구강과 목 옆 단면은 고정한다."""
    slot = ear.review.SIDE
    origin, axes = ear.review.camera(slot, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(mirror[:, 0])
    u, v, r = (mirror * 1000 @ axes.T + origin).T
    s = fit.smooth
    weight = (
        s((u - 206) / 26)
        * s((324 - u) / 20)
        * s((v - 256) / 24)
        * s((343 - v) / 17)
        * s((r - 14) / 14)
    )
    q = points.copy()
    for _ in range(3):
        depth, mask = ear.render(q, faces, aligned, slot)
        support = gaussian_filter(mask.astype(float), 4)
        average = gaussian_filter(np.where(mask, depth, 0.0), 4) / np.maximum(
            support, 1e-6
        )
        shift = (average - depth) * s((distance_transform_edt(mask) - 7) / 12)
        gap = map_coordinates(depth, [v, u], order=1) - abs(q[:, 0]) * 1000
        delta = map_coordinates(shift, [v, u], order=1) * weight * s((3 - abs(gap)) / 2)
        q[:, 0] += 0.00077 * np.sign(points[:, 0]) * np.clip(delta, -0.8, 0.8)
    return q.astype("f").astype(float)


# r27.1 전체 측면 원화의 414px 좌표계에서 표시된 이개 아래~턱밑 경계.
MANDIBLE_LINE = np.array(
    [
        [187, 274],
        [193, 287],
        [201, 299],
        [212, 309],
        [226, 316],
        [243, 321],
        [254, 327],
        [265, 335],
    ],
    float,
)
MANDIBLE_OPTION = "--mandible"


REFINE_OPTION = "--refine-mandible"


def mandible_field(shape, refine=False):
    """하악각을 돌아가는 경로의 볼 쪽과 목 쪽에 서로 다른 폭의 감쇠를 적용한다."""
    from scipy.interpolate import CubicSpline
    from scipy.spatial import cKDTree

    y, x = np.indices(shape)
    knots = np.r_[0, np.cumsum(np.linalg.norm(np.diff(MANDIBLE_LINE, axis=0), axis=1))]
    spline = CubicSpline(knots, MANDIBLE_LINE)
    arc = np.linspace(0, knots[-1], 1500)
    _, index = cKDTree(spline(arc)).query(np.stack([x, y], axis=-1))
    along = arc[index]
    tangent = spline(along, 1)
    center = spline(along)
    cross = (
        (x - center[:, :, 0]) * tangent[:, :, 1]
        - (y - center[:, :, 1]) * tangent[:, :, 0]
    ) / np.linalg.norm(tangent, axis=2)
    s = fit.smooth
    if refine:
        # 두 번째 단계는 귓불을 고정하고 하악각에서 턱밑까지만 보강한다.
        weight = (
            s((x - 190) / 34)
            * s((282 - x) / 22)
            * s((y - 238) / 46)
            * s((355 - y) / 14)
        )
        offset = (
            (s((cross + 11) / 22) - 0.42) * s((cross + 48) / 30) * s((81 - cross) / 56)
        )
        return gaussian_filter(weight * offset, 2)
    weight = s((y - 252) / 24) * s((x - 125) / 54) * s((115 - along) / 36)
    offset = (s((cross + 7) / 14) - 0.78) * s((cross + 65) / 40) * s((30 - cross) / 23)
    return gaussian_filter(weight * offset, 3)


def mandible(points, faces, aligned, reference, mask, *, refine=False):
    """전체 피부를 측면에 정합하고 하악 경계의 깊이 변화만 대칭 복사한다."""
    slot = ear.review.SIDE
    depth, visible = ear.render(points, faces, aligned, slot)
    _, valid, coords, stats = fit.warp.align(
        reference, mask, depth, visible, facial=True
    )
    if stats["both"][fit.warp.EDGE_MAE][0] > fit.warp.MAX_EDGE_MAE_PX:
        raise ValueError("이륜 정합을 확인하세요.")
    shift, _ = fit.warp.project_residual(
        mandible_field(mask.shape, refine), valid, coords
    )
    y, x = np.indices(mask.shape)
    s = fit.smooth
    if refine:
        local = (
            s((x - 190) / 23)
            * s((270 - x) / 25)
            * s((y - 264) / 19)
            * s((322 - y) / 15)
        )
        shift += np.clip(gaussian_filter(depth, 5) - depth, -1, 1) * local * 0.27
        shift = gaussian_filter(shift, 2)
    else:
        shift = gaussian_filter(shift, 3)
        average = gaussian_filter(np.where(visible, depth, 0.0), 7) / np.maximum(
            gaussian_filter(visible.astype(float), 7), 1e-6
        )
        shift += (
            np.clip(average - depth, -3, 3)
            * s((y - 274) / 16)
            * s((x - 155) / 30)
            * s((253 - x) / 33)
            * 0.32
        )
    origin, axes = ear.review.camera(slot, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(mirror[:, 0])
    u, v, r = (mirror * 1000 @ axes.T + origin).T
    if refine:
        weight = (
            s((r - 12) / 18)
            * s((u - 194) / 26)
            * s((322 - v + np.clip(u - 206, 0, 30)) / 14)
        )
        gain = 0.0023
    else:
        weight = (
            s((r - 18) / 22)
            * s((v - 249) / 16)
            * s((u - 120) / 36)
            * s((322 - v + np.clip(u - 206, 0, 28) * 0.8) / 24)
        )
        gain = 0.005
    result = points.copy()
    result[:, 0] += (
        gain * np.sign(points[:, 0]) * map_coordinates(shift, [v, u], order=1) * weight
    )
    return result


PHOTO_CHEEK_OPTION = "--reference-cheek"


def reference_cheek(points):
    """r27.1 원화의 양쪽 사선 외곽을 따라 눈꼬리 아래 광대를 대칭 보강한다."""
    s = fit.smooth
    k = 2.5

    x, y, z = points.T * 1000
    side = abs(x)
    weight = np.exp(
        -0.5 * (((side - 58) / 18) ** 2 + ((y - 821) / 11) ** 2 + ((z - 48) / 23) ** 2)
    )
    weight *= (
        s((side - 30) / 21)
        * s((71 - side) / 12)
        * s((z - 14) / 22)
        * s((y - 789) / 13)
        * s((844 - y) / 15)
    )
    weight *= s((side - 40) / 18 + (808 - y) / 15)
    return (
        points
        + 0.001 * k * weight[:, None] * np.c_[np.sign(x) * 0.8, x * 0, z * 0 + 0.6]
    )


BROAD_CHEEK_OPTION = "--broad-cheek"


def broad_cheek(points):
    """광대 돌출을 넓게 분산해 눈꼬리 밑의 급격한 밝기 변화를 줄인다."""
    s = fit.smooth
    k = 2

    x, y, z = points.T * 1000
    side = abs(x)
    weight = np.exp(
        -0.5 * (((side - 53) / 25) ** 2 + ((y - 820) / 15) ** 2 + ((z - 48) / 32) ** 2)
    )
    weight *= (
        s((side - 20) / 28)
        * s((74 - side) / 15)
        * s((z - 12) / 24)
        * s((y - 789) / 13)
        * s((844 - y) / 15)
    )
    weight *= s((side - 44) / 15 + (810 - y) / 19)
    return (
        points
        + 0.001 * k * weight[:, None] * np.c_[np.sign(x) * 0.8, x * 0, z * 0 + 0.6]
    )


def run(
    root,
    source,
    candidate,
    out,
    jaw=False,
    chin_mm=None,
    lower_face=False,
    fair_jaw_enabled=False,
    path_request=None,
    level_request=None,
    mandible_enabled=False,
    refine_mandible=False,
    reference_cheek_enabled=False,
    broad_cheek_enabled=False,
):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    raw_model = (candidate / ear.stage.MODEL).read_bytes()
    model = geometry.parse_binary_model(raw_model)
    part = fit.surface.read_part(model, 0)
    p, f = part[2:4]
    if (
        mandible_enabled
        or refine_mandible
        or level_request is not None
        or path_request is not None
        or fair_jaw_enabled
    ):
        if mandible_enabled or refine_mandible:
            slot = ear.review.SIDE
            with np.load(archive) as fields:
                q = mandible(
                    p,
                    f,
                    aligned,
                    fields[f"{ear.DEPTH_KEY}{slot}"],
                    fields[f"{ear.cut.MASK_KEY}{slot}"],
                    refine=refine_mandible,
                )
        elif path_request is not None or level_request is not None:
            request = json.loads((path_request or level_request).read_text())
            if hashlib.sha256(raw_model).hexdigest() != request[contour_shape.HASH]:
                raise ValueError("패스 기준 모델 해시가 다릅니다.")
            if level_request is not None:
                q, _ = contour_shape.level_skin((p, f), request[fit.surface.LEVEL])
            else:
                q, _ = contour_shape.preview_stroke(
                    (p, f), request[contour_shape.PREVIEW]
                )
        else:
            q = fair_jaw(p, f, aligned)
        from scripts.head_profile_plate import verify_neck

        verify_neck(
            *(ear.render(points, f, aligned, ear.review.SIDE) for points in (p, q))
        )
    elif broad_cheek_enabled:
        q = broad_cheek(p)
    elif reference_cheek_enabled:
        q = reference_cheek(p)
    elif lower_face:
        q = restore_lower_face(p)
    elif chin_mm is not None:
        q = chin(p, chin_mm)
    elif jaw:
        slot = ear.review.SIDE
        with np.load(archive) as fields:
            q = fit_jaw(
                p,
                f,
                aligned,
                fields[f"{ear.DEPTH_KEY}{slot}"],
                fields[f"{ear.cut.MASK_KEY}{slot}"],
            )
    else:
        q = restore(model, p, f, aligned)
    fit.region_transfer.verify(p, q, f, [])
    if fit.ear.topology.self_intersections(q, f)["count"]:
        raise ValueError("피부 자기 교차")
    trial = ear.review.trial
    with np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as raw:
        masks = raw[trial.MASK].astype(bool)
    scores = [fit.scores(points, f, views, masks) for points in (p, q)]
    # 하관은 기본 측면 조형과 같은 0.01%p 오차 한도를 적용하고 정면은 유지한다.
    tolerance = 0.0001 if lower_face else 0.0
    if (
        scores[1][0] < scores[0][0]
        or np.min(np.subtract(scores[1], scores[0])) < -tolerance
    ):
        raise ValueError("실루엣 퇴행")
    fit.surface.write_part(model, part, q, f)
    normals = fit.surface.calculate_vertex_normals(q, f)
    for target in part[1][display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        moved = fit.surface.calculate_vertex_normals(q + delta, f)
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            moved - normals, geometry.GLB_VECTOR_FORMAT
        )
    out.mkdir(exist_ok=False)
    (out / ear.stage.MODEL).write_bytes(model.serialize_binary_model())


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "candidate", "out"):
        parser.add_argument(name, type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(REFINE_OPTION, action="store_true")
    modes.add_argument(MANDIBLE_OPTION, dest="mandible_enabled", action="store_true")
    modes.add_argument(
        PHOTO_CHEEK_OPTION, dest="reference_cheek_enabled", action="store_true"
    )
    modes.add_argument(
        BROAD_CHEEK_OPTION, dest="broad_cheek_enabled", action="store_true"
    )
    modes.add_argument(LEVEL_OPTION, type=Path)
    modes.add_argument(PATH_OPTION, type=Path)
    modes.add_argument(CHIN_OPTION, type=float, choices=(3.0, 4.5, 5.5))
    modes.add_argument(FAIR_OPTION, dest="fair_jaw_enabled", action="store_true")
    modes.add_argument(LOWER_OPTION, action="store_true")
    modes.add_argument(JAW_OPTION, action="store_true")
    run(**vars(parser.parse_args()))
