"""입술 표정, 눈 감기, 시선과 턱 회전을 한 클립에서 검수한다."""

import argparse
import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation, Slerp

from scripts import head_oral_preview as oral
from scripts.head_blink_preview import WEIGHTS
from scripts.head_gaze_preview import ROTATION
from workflow.domains.modeling_studio import display_glb, geometry
from workflow.domains.modeling_studio import face_motion_review as motion
from workflow.domains.modeling_studio import facial_expression as ex
from workflow.domains.modeling_studio import ocular_rig as rig

CLIP = "ExpressionCheck"
CHART = "expressions.png"
REPORT = "expressions.json"
HEAD = "Head"
EXISTING_ORAL_OPTION = "--existing-oral"
WORKERS_OPTION = "--workers"
MESH = motion.MESH
BLINK_NAMES = motion.replay_lids.BLINK_NAMES


def validate_track(model, name, expected):
    """좌우 채널이 뒤바뀌거나 누락된 입력에는 표정 키를 쓰지 않는다."""
    if name not in model.names:
        raise ValueError(f"표정 대상 메시를 찾을 수 없습니다. {name}")
    node = model.nodes[model.names[name]]
    if MESH not in node:
        raise ValueError(f"표정 대상 노드에 메시가 없습니다. {name}")
    mesh = model.meshes[node[MESH]]
    names = mesh.get(ex.EXTRAS, {}).get(ex.modeling.MORPH_NAMES)
    if names != expected or len(mesh.get(WEIGHTS, [])) != len(expected):
        raise ValueError(f"표정 채널 개수와 순서를 확인하세요. {name}")


def build(source, *, existing_oral=False):
    if existing_oral:
        original = geometry.parse_binary_model(source, readonly=True)
        oral.check_vertex_counts(original)
        if oral.mouth.JAW not in original.names:
            raise ValueError("구강이 연결된 하악 본을 확인하세요.")
        validate_track(original, HEAD, BLINK_NAMES)
        for name in rig.LASH_NAMES:
            validate_track(original, name, BLINK_NAMES)
        data = ex.generate(source, [0, 0.7685, 0.087], 0.0216)
    else:
        data = ex.generate(oral.build(source), [0, 0.7685, 0.087], 0.020)
    model = geometry.parse_binary_model(data)
    keys = np.array(
        list(motion.POSES.values()) + [next(iter(motion.POSES.values()))], float
    )
    times = model.append_accessor_values(
        np.arange(len(keys)) * 0.55,
        geometry.GLB_SCALAR_FORMAT,
        include_value_bounds=True,
    )
    channels = []
    samplers = []

    def track(name, path, values, kind):
        output = model.append_accessor_values(values, kind)
        channels.append(
            {
                "sampler": len(samplers),
                "target": {"node": model.names[name], "path": path},
            }
        )
        samplers.append({"input": times, "output": output})

    track(HEAD, WEIGHTS, keys[:, [4, 5, 1, 2, 3]], geometry.GLB_SCALAR_FORMAT)
    if existing_oral:
        for name in rig.LASH_NAMES:
            track(name, WEIGHTS, keys[:, [4, 5]], geometry.GLB_SCALAR_FORMAT)
    track(
        oral.mouth.JAW,
        ROTATION,
        Rotation.from_euler("x", keys[:, 0:1], degrees=True).as_quat(),
        geometry.GLB_QUATERNION_FORMAT,
    )
    for eye in rig.BONES:
        track(
            eye,
            ROTATION,
            Rotation.from_euler(
                "xy", keys[:, [7, 6]] * [-1, 1], degrees=True
            ).as_quat(),
            geometry.GLB_QUATERNION_FORMAT,
        )
    model.document[rig.ANIMATIONS].append(
        {"name": CLIP, "channels": channels, "samplers": samplers}
    )
    return model.serialize_binary_model()


def sample(model, frame):
    """저장한 선형 표정 키와 회전 키를 프레임 단위로 보간해 스킨 적용 뒤 좌표를 반환한다."""
    clip = model.document[rig.ANIMATIONS][-1]
    if clip["name"] != CLIP:
        raise ValueError("복합 표정 클립을 확인하세요.")
    tr, rot = model.default_local_transforms()
    weights_by_node = {}
    for channel in clip["channels"]:
        target = channel["target"]
        sampler = clip["samplers"][channel["sampler"]]
        values = model.read_accessor_values(sampler["output"])
        if target["path"] == WEIGHTS:
            mesh = model.meshes[model.nodes[target["node"]][MESH]]
            count = len(mesh[WEIGHTS])
            keys = values.reshape(-1, count)
            i = int(frame)
            weights_by_node[target["node"]] = keys[i] + (
                keys[min(i + 1, len(keys) - 1)] - keys[i]
            ) * (frame - i)
        else:
            rot[target["node"]] = Slerp(
                np.arange(len(values)), Rotation.from_quat(values)
            )(frame).as_matrix()
    world = model.calculate_world_transforms(tr, rot)
    parts = []
    for node, prim, points, faces in model.collect_mesh_parts():
        if node in weights_by_node:
            for w, target in zip(
                weights_by_node[node], prim[display_glb.TARGETS], strict=True
            ):
                points = points + w * model.read_accessor_values(
                    target[geometry.VERTEX_POSITION_FIELD]
                )
        matrices = model.calculate_vertex_matrices(node, prim, world)
        moved = (matrices[:, :3, :3] @ points[:, :, None])[:, :, 0] + matrices[:, :3, 3]
        parts.append((moved, faces))
    return parts


def run(
    root, source, candidate, out, restore_skin=False, existing_oral=False, workers=1
):
    views, _, _ = oral.ear.inputs(root, source)
    source_data = (candidate / oral.ear.stage.MODEL).read_bytes()
    if restore_skin:
        from scripts.head_surface_restore import restore

        source_data = restore(source_data)
    data = build(source_data, existing_oral=existing_oral)
    review(data, views, out, workers=workers, enforce_ear_lock=existing_oral)


MAX_WORKERS = 4
EAR_LIMIT_M = 0.075
EAR_DRIFT_MM = "earDriftMm"
EAR_TOLERANCE_MM = 0.0001
FULL_HEAD = "fullHead"


def ear_drift(neutral, posed):
    """정면 적층 두상의 양쪽 귀를 중립 프레임의 같은 정점으로 추적한다."""
    if neutral.shape != posed.shape:
        raise ValueError("중립과 표정의 두상 정점이 다릅니다.")
    x = neutral[:, 0]
    if not (np.any(x < -EAR_LIMIT_M) and np.any(x > EAR_LIMIT_M)):
        raise ValueError("좌우 귀 검수 영역이 없습니다.")
    mask = np.abs(x) > EAR_LIMIT_M
    distances = np.linalg.norm(posed[mask] - neutral[mask], axis=1)
    if not np.isfinite(distances).all():
        raise ValueError("귀 좌표가 유효하지 않습니다.")
    return float(distances.max() * 1000)


def check_motion(rows):
    for row in rows:
        drift = row.get(EAR_DRIFT_MM)
        if type(drift) not in (float, int) or not 0 <= drift <= EAR_TOLERANCE_MM:
            raise ValueError(f"귀 고정 검사 실패 (프레임 {row['frame']}, {drift}mm)")
        if row.get(FULL_HEAD) is not True:
            raise ValueError("전체 두상 자기 교차 검사 기록이 필요합니다.")


def inspect_batch(data, views, indices):
    """작업자별로 모델을 한 번 읽고 검사 수치와 표정 비교용 영역만 전달한다."""
    model = geometry.parse_binary_model(data, readonly=True)
    neutral = sample(model, 0)
    results = []
    for i in indices:
        parts = neutral if i == 0 else sample(model, i / 2)
        p, f = parts[0]
        drift = ear_drift(neutral[0][0], p)
        hits = motion.topology.self_intersections(p, f)["count"]
        pairs = motion.contacts.inspect(parts, set(range(len(parts))), cross_only=True)
        row = {
            "frame": i / 2,
            "self": hits,
            "contacts": pairs,
            EAR_DRIFT_MM: drift,
            FULL_HEAD: True,
        }
        crops = []
        if i % 2 == 0:
            for slot, x in enumerate((97, 145)):
                img = oral.ear.fresh.render(parts, views, slot)
                crops.append(img[136:326, x : x + 220].copy())
        results.append((i, row, crops))
    return results


def batches(workers):
    if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
        raise ValueError("표정 검사 작업자 수는 1~4로 지정하세요.")
    total = len(motion.POSES) * 2 + 1
    return [
        range(total * i // workers, total * (i + 1) // workers) for i in range(workers)
    ]


def inspect_frames(data, views, workers):
    groups = batches(workers)
    if workers == 1:
        return inspect_batch(data, views, groups[0])
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        jobs = [pool.submit(inspect_batch, data, views, group) for group in groups]
        return [result for job in jobs for result in job.result()]


def review(data, views, out, *, workers=1, enforce_ear_lock=False):
    report = []
    sheet = Image.new("L", (880, 760))
    for i, row, crops in inspect_frames(data, views, workers):
        report.append(row)
        print(str(row)[:200], flush=True)
        for j, crop in enumerate(crops):
            sheet.paste(
                Image.fromarray(crop), (220 * (i // 2 % 4), 380 * (i // 8) + 190 * j)
            )
    out.mkdir(exist_ok=False)
    sheet.save(out / CHART)
    (out / REPORT).write_text(json.dumps(report, indent=2))
    if enforce_ear_lock:
        check_motion(report)
    if any(row["self"] or row["contacts"] for row in report):
        raise ValueError("표정 전환의 교차를 확인하세요.")
    (out / oral.ear.stage.MODEL).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "candidate", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--restore-skin", action="store_true")
    parser.add_argument(EXISTING_ORAL_OPTION, action="store_true")
    parser.add_argument(WORKERS_OPTION, type=int, default=1)
    run(**vars(parser.parse_args()))
