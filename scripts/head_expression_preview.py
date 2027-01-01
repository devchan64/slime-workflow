"""입술 표정, 눈 감기, 시선과 턱 회전을 한 클립에서 검수한다."""

import argparse
import json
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


def build(source):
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
    for channel in clip["channels"]:
        target = channel["target"]
        sampler = clip["samplers"][channel["sampler"]]
        values = model.read_accessor_values(sampler["output"])
        if target["path"] == WEIGHTS:
            keys = values.reshape(-1, len(motion.HEAD_TARGETS))
            i = int(frame)
            weights = keys[i] + (keys[min(i + 1, len(keys) - 1)] - keys[i]) * (
                frame - i
            )
        else:
            rot[target["node"]] = Slerp(
                np.arange(len(values)), Rotation.from_quat(values)
            )(frame).as_matrix()
    world = model.calculate_world_transforms(tr, rot)
    parts = []
    for node, prim, points, faces in model.collect_mesh_parts():
        if node == model.names[HEAD]:
            for w, target in zip(weights, prim[display_glb.TARGETS], strict=True):
                points = points + w * model.read_accessor_values(
                    target[geometry.VERTEX_POSITION_FIELD]
                )
        matrices = model.calculate_vertex_matrices(node, prim, world)
        moved = (matrices[:, :3, :3] @ points[:, :, None])[:, :, 0] + matrices[:, :3, 3]
        parts.append((moved, faces))
    return parts


def run(root, source, candidate, out, restore_skin=False):
    views, _, _ = oral.ear.inputs(root, source)
    source_data = (candidate / oral.ear.stage.MODEL).read_bytes()
    if restore_skin:
        from scripts.head_surface_restore import restore

        source_data = restore(source_data)
    data = build(source_data)
    review(data, views, out)


def review(data, views, out):
    model = geometry.parse_binary_model(data, readonly=True)
    report = []
    sheet = Image.new("L", (880, 760))
    for i in range(len(motion.POSES) * 2 + 1):
        parts = sample(model, i / 2)
        p, f = parts[0]
        local = f[((p[f, 1] < 0.865) & (p[f, 2] > 0) & (abs(p[f, 0]) < 0.065)).any(1)]
        hits = motion.topology.self_intersections(p, local)["count"]
        pairs = motion.contacts.inspect(parts, set(range(len(parts))), cross_only=True)
        row = {"frame": i / 2, "self": hits, "contacts": pairs}
        report.append(row)
        print(str(row)[:200], flush=True)
        if i % 2 == 0:
            for j, slot in enumerate((0, 1)):
                img = oral.ear.fresh.render(parts, views, slot)
                x = 97 if not j else 145
                sheet.paste(
                    Image.fromarray(img[136:326, x : x + 220]),
                    (220 * (i // 2 % 4), 380 * (i // 8) + 190 * j),
                )
    out.mkdir(exist_ok=False)
    sheet.save(out / CHART)
    (out / REPORT).write_text(json.dumps(report, indent=2))
    if any(row["self"] or row["contacts"] for row in report):
        raise ValueError("표정 전환의 교차를 확인하세요.")
    (out / oral.ear.stage.MODEL).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "candidate", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--restore-skin", action="store_true")
    run(**vars(parser.parse_args()))
