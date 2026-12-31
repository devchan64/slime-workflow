"""저장된 GLB의 실제 키를 읽고 스키닝한 좌표로 바인드 자세와 비교한다."""

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from . import anatomical_slices, contacts, topology
from .contract import HUMANOID_BONE_NAMES
from .geometry import NODE_POSITION_FIELD, NODE_ROTATION_FIELD

STEP = "STEP"
LINEAR = "LINEAR"
MAX_FRAMES = 32
EXTENSION = 1.5
COMPRESSION = 0.5


def sample_clip(model, request):
    index = request.get("clip", 0)
    animations = model.document.get("animations", [])
    if type(index) is not int or not 0 <= index < len(animations):
        raise ValueError("검사할 애니메이션 번호를 확인하세요.")
    clip = animations[index]
    tracks = []
    for channel in clip["channels"]:
        sampler = clip["samplers"][channel["sampler"]]
        target = channel["target"]
        mode = sampler.get("interpolation", LINEAR)
        if target["path"] not in (
            NODE_POSITION_FIELD,
            NODE_ROTATION_FIELD,
        ) or mode not in (STEP, LINEAR):
            raise ValueError("STEP 또는 LINEAR 이동·회전 클립만 지원합니다.")
        times = model.read_accessor_values(sampler["input"]).ravel().astype(float)
        values = model.read_accessor_values(sampler["output"])
        if (
            not len(times)
            or len(times) != len(values)
            or np.any(np.diff(times) <= 0)
            or not np.isfinite(times).all()
        ):
            raise ValueError("키 시간과 출력 수를 확인하세요.")
        tracks.append((target, mode, times, values))
    if not tracks:
        raise ValueError("빈 클립입니다.")
    timeline = np.unique(np.concatenate([track[2] for track in tracks]))
    start = request.get("start", 0)
    stop = request.get("end", min(len(timeline), start + MAX_FRAMES))
    if (
        type(start) is not int
        or type(stop) is not int
        or not 0 <= start < stop <= len(timeline)
        or stop - start > MAX_FRAMES
    ):
        raise ValueError("키 구간은 끝 번호 제외, 최대 32개입니다.")
    samples = timeline[start:stop]
    pos, rot = (
        np.repeat(x[None], len(samples), axis=0)
        for x in model.default_local_transforms()
    )
    for target, mode, times, values in tracks:
        node = target["node"]
        is_rotation = target["path"] == NODE_ROTATION_FIELD
        t = samples.clip(times[0], times[-1])
        if mode == STEP or len(times) == 1:
            value = values[np.searchsorted(times, t, side="right") - 1]
            if is_rotation:
                value = Rotation.from_quat(value).as_matrix()
        elif is_rotation:
            value = Slerp(times, Rotation.from_quat(values))(t).as_matrix()
        else:
            value = np.column_stack([np.interp(t, times, x) for x in values.T])
        (rot if is_rotation else pos)[:, node] = value
    return len(timeline), samples, pos, rot


def posed_parts(model, world):
    parts = []
    for node, primitive, v, f in model.collect_mesh_parts():
        matrices = model.calculate_vertex_matrices(node, primitive, world)
        positions = (matrices[:, :3, :3] @ v[..., None])[..., 0] + matrices[:, :3, 3]
        parts.append((positions, f.astype(int)))
    return parts


def lengths(points, faces):
    vertices = points[faces]
    return np.linalg.norm(vertices - np.roll(vertices, 1, axis=1), axis=2)


def deformation(rest, current, faces):
    old = lengths(rest, faces)
    ratio = lengths(current, faces) / np.maximum(old, 1e-12)
    if np.max(abs(ratio - 1)) < 1e-5:
        # 연결되지 않은 두 껍질이 각자 강체 이동하면 변 길이만으로는 관통을 놓친다.
        x = rest - rest.mean(0)
        y = current - current.mean(0)
        u, _, vt = np.linalg.svd(x.T @ y)
        if np.max(abs(x @ (u @ vt) - y)) < 1e-7:
            return None
    return {
        "minRatio": float(ratio.min()),
        "maxRatio": float(ratio.max()),
        "strainedFaces": int(
            ((ratio < COMPRESSION) | (ratio > EXTENSION)).any(1).sum()
        ),
    }


def review(model, request):
    total, times, pos, rot = sample_clip(model, request)
    rest = posed_parts(model, model.calculate_world_transforms())
    profiles = request.get(anatomical_slices.FIELD, [])
    if not isinstance(profiles, list) or len(profiles) > 4:
        raise ValueError("동작 단면은 최대 4개 축까지 지원합니다.")
    reference = [anatomical_slices.motion_profile(model, rest, model.calculate_world_transforms(), spec)
                 for spec in profiles]
    all_parts = set(range(len(rest)))
    baseline = contacts.inspect(rest, all_parts)
    original = {tuple(r["parts"]) for r in baseline if r["kind"] != contacts.CONTACT}
    frames = []
    default = model.default_local_transforms()[1]
    joints = [
        (name, model.names[name]) for name in HUMANOID_BONE_NAMES if name in model.names
    ]
    cache = {}
    for offset, time in enumerate(times):
        signature = (pos[offset].tobytes(), rot[offset].tobytes())
        if signature in cache:
            frames.append(
                dict(
                    cache[signature],
                    key=request.get("start", 0) + offset,
                    time=float(time),
                )
            )
            continue
        world = model.calculate_world_transforms(pos[offset], rot[offset])
        parts = posed_parts(model, world)
        current = contacts.inspect(parts, all_parts)
        pairs = {tuple(r["parts"]) for r in current if r["kind"] != contacts.CONTACT}
        touched = {tuple(r["parts"]) for r in current}
        angles = {}
        for name, node in joints:
            angle = np.rad2deg(
                Rotation.from_matrix(default[node].T @ rot[offset, node]).magnitude()
            )
            if angle > 0.001:
                angles[name] = round(float(angle), 3)
        changes = {}
        for idx, (points, faces) in enumerate(parts):
            report = deformation(rest[idx][0], points, faces)
            if report:
                report["selfIntersections"] = topology.self_intersections(
                    points, faces
                )["count"]
                changes[str(idx)] = report
        frames.append(
            {
                "key": request.get("start", 0) + offset,
                "time": float(time),
                "angles": angles,
                "contacts": current,
                "newPenetrations": [
                    row for row in current if tuple(row["parts"]) in pairs - original
                ],
                "lostContacts": sorted(original - touched),
                "deformation": changes,
            }
        )
        if profiles:
            frames[-1][anatomical_slices.FIELD] = [
                anatomical_slices.motion_changes(base, anatomical_slices.motion_profile(model, parts, world, spec))
                for base, spec in zip(reference, profiles, strict=True)
            ]
        cache[signature] = frames[-1]
    flagged = [
        frame["key"]
        for frame in frames
        if frame["newPenetrations"]
        or frame["lostContacts"]
        or any(
            item["selfIntersections"] or item["strainedFaces"]
            for item in frame["deformation"].values()
        )
    ]
    return {
        "maxAngles": {
            name: max(frame["angles"].get(name, 0) for frame in frames)
            for name, _ in joints
        },
        "totalKeys": total,
        "baseline": baseline,
        "frames": frames,
        "flaggedKeys": flagged,
        "completeClip": len(times) == total,
        "uniquePoses": len(cache),
    }
