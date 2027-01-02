"""정적 두상의 원래 구형 안구에 독립 회전 본을 추가하고 검수용 시선 동작을 저장한다."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from scripts import head_mapped_ear as ear
from workflow.domains.modeling_studio import (
    appearance,
    geometry,
    surface,
)
from workflow.domains.modeling_studio import ocular_rig as rig

CLIP = "GazeCheck"
ROTATION = "rotation"
PREVIEW = "gaze.png"
# 양안 정면, 좌우, 상하, 한쪽씩 회전 후 정면 복귀. 단위는 도다.
POSES = np.array(
    [
        [(0, 0), (0, 0)],
        [(-15, 0)] * 2,
        [(15, 0)] * 2,
        [(0, 10)] * 2,
        [(0, -10)] * 2,
        [(-10, 0), (0, 0)],
        [(0, 0), (10, 0)],
        [(0, 0)] * 2,
    ]
)


def animate(source, iris_radius, center=None):
    if center is None:
        data = rig.bind_existing_globes(source, iris_radius)
    else:
        model = geometry.parse_binary_model(source, readonly=True)
        head = surface.read_part(model, 0)
        pivots = [center, center * [-1, 1, 1]]
        radius = (
            min(
                rig.mannequin_socket.rotation_clearance(
                    head[2], head[3], pivot[None], pivot
                )
                for pivot in pivots
            )
            - rig.MARGIN
        )
        if radius >= center[0]:
            raise ValueError("안구가 중심선을 넘습니다.")
        data = rig.build(source, center, radius, iris_radius, preserve_socket=True)
    model = geometry.parse_binary_model(data)
    times = model.append_accessor_values(
        np.arange(len(POSES)) * 0.65,
        geometry.GLB_SCALAR_FORMAT,
        include_value_bounds=True,
    )
    samplers = []
    channels = []
    for index, name in enumerate(rig.BONES):
        quat = Rotation.from_euler(
            "YX", POSES[:, index] * [1, -1], degrees=True
        ).as_quat()
        output = model.append_accessor_values(quat, geometry.GLB_QUATERNION_FORMAT)
        samplers.append({"input": times, "output": output})
        channels.append(
            {"sampler": index, "target": {"node": model.names[name], "path": ROTATION}}
        )
    model.document[rig.ANIMATIONS] = [
        {"name": CLIP, "channels": channels, "samplers": samplers}
    ]
    return model.serialize_binary_model()


def preview(data, aligned):
    model = geometry.parse_binary_model(data, readonly=True)
    clip = model.document[rig.ANIMATIONS][0]
    origin, axes = ear.review.camera(ear.review.FRONT, aligned)
    head = surface.read_part(model, 0)[2:4]
    depth, mask = ear.render(*head, aligned, ear.review.FRONT)
    gray = ear.fresh.render([head], aligned, ear.review.FRONT)
    parts = list(model.collect_mesh_parts())
    background = np.repeat(gray[:, :, None], 3, axis=2)
    head_colors = parts[0][1][rig.ATTRIBUTES].get(appearance.VERTEX_COLOR_FIELD)
    if head_colors is not None:
        colors = model.read_accessor_values(head_colors)[:, :3]
        ids, weights = ear.review.visible_triangle_samples(
            head[0] * 1000 @ axes.T + origin, head[1]
        )
        valid = ids[:414] >= 0
        corners = head[1][ids[:414][valid]]
        tint = (colors[corners] * weights[:414][valid, :, None]).sum(1)
        background[valid] = background[valid] * np.clip(tint, 0, 1) ** (1 / 2.2)
    sheet = Image.new("RGB", (720, 400))
    for frame in range(len(POSES)):
        tr, rot = model.default_local_transforms()
        for channel in clip["channels"]:
            keys = model.read_accessor_values(
                clip["samplers"][channel["sampler"]]["output"]
            )
            rot[channel["target"]["node"]] = Rotation.from_quat(keys[frame]).as_matrix()
        world = model.calculate_world_transforms(tr, rot)
        image = background.copy()
        frame_depth = np.where(mask, depth, -np.inf)
        for node, prim, points, faces in parts[1:]:
            matrices = model.calculate_vertex_matrices(node, prim, world)
            moved = (matrices[:, :3, :3] @ points[:, :, None])[:, :, 0] + matrices[
                :, :3, 3
            ]
            positions = moved * 1000 @ axes.T + origin
            ids, weights = ear.review.visible_triangle_samples(positions, faces)
            ys, xs = np.where(ids[:414] >= 0)
            corners = faces[ids[ys, xs]]
            w = weights[ys, xs]
            z = (positions[corners, 2] * w).sum(1)
            show = z > frame_depth[ys, xs]
            frame_depth[ys[show], xs[show]] = z[show]
            colors, _ = appearance.load_surface_attributes(model, prim, points)
            colors = colors[:, :3]
            rgb = (colors[corners] * w[:, :, None]).sum(1)
            image[ys[show], xs[show]] = 255 * np.clip(rgb[show], 0, 1) ** (1 / 2.2)
        sheet.paste(
            Image.fromarray(image[166:216, 117:297]).resize((360, 100)),
            (frame % 2 * 360, frame // 2 * 100),
        )
    return sheet


def run(root, source, candidate, out, iris_mm, center_mm=None):
    views, _, _ = ear.inputs(root, source)
    data = animate(
        (candidate / ear.stage.MODEL).read_bytes(),
        iris_mm * 0.001,
        None if center_mm is None else np.asarray(center_mm) * 0.001,
    )
    sheet = preview(data, ear.cut.aligned_views(views))
    out.mkdir(exist_ok=False)
    sheet.save(out / PREVIEW)
    (out / ear.stage.MODEL).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "candidate", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--iris-mm", type=float, default=10)
    parser.add_argument("--center-mm", nargs=3, type=float)
    run(**vars(parser.parse_args()))
