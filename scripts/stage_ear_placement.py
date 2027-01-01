"""귀 위치 검수 전용. 절개본과 양쪽 귀의 인덱스와 변환을 별도로 유지한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from scripts import ear_rejoin
from scripts import review_ear_rejoin as review
from workflow.domains.modeling_studio import (
    appearance,
    display_glb,
    ear_cut,
    geometry,
    surface,
)
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work
from workflow.domains.modeling_studio.ear_seam import SIDES, TOLERANCE

DONOR = "rear-fold-r27.139"
DIGEST = "e6ce36c7a9e9e3152173802a8d374af58249b790121ad478349ead30c85322b8"
FOLDER = "ear-placement"
ROOT = "GazeRoot"
NAME = "name"
MATERIAL = "material"
EULER = "xyz"
INDICES_TYPE = 5125
SHIFT = "--offset-mm"
ANGLES = "--angles-deg"
PIVOT_GRID = 128


def rim(points, faces):
    edges, counts, wrong = surface.edge_table(faces)
    ids, degree = np.unique(edges[counts == 1], return_counts=True)
    if wrong or np.any(counts > 2) or not len(ids) or np.any(degree != 2):
        raise ValueError("열린 경계의 연결을 확인하세요.")
    return points[ids]


def placement(sign, pivot, offset, angles):
    """양의 X 귀 기준 mm와 각도를 반대쪽에 대칭 적용한다."""
    mirror = np.array([sign, 1, 1])
    rotation = Rotation.from_euler(EULER, angles, degrees=True)
    reflected = mirror[:, None] * rotation.as_matrix() * mirror
    return {
        "translation": (pivot + np.asarray(offset) * mirror * 0.001).tolist(),
        "rotation": Rotation.from_matrix(reflected).as_quat().tolist(),
    }


def split(opened, donor, offset, angles):
    if (
        hashlib.sha256(opened).hexdigest() != ear_rejoin.CUT_HASH
        or hashlib.sha256(donor).hexdigest() != DIGEST
    ):
        raise ValueError("r27.136과 r27.139를 확인하세요.")
    model = geometry.parse_binary_model(opened)
    source = geometry.parse_binary_model(donor, readonly=True)
    _, primitive, points, faces, _ = surface.read_part(source, 0)
    _, _, head, skin, _ = surface.read_part(model, 0)
    if not np.array_equal(points[faces[: len(skin)]], head[skin]):
        raise ValueError("두상의 면 또는 좌표가 일치하지 않습니다.")
    ears = faces[len(skin) :]
    if np.any(np.ptp(np.sign(points[ears, 0]), axis=1) != 0):
        raise ValueError("좌우 귀의 면이 분리되지 않았습니다.")
    parent = next(i for i, node in enumerate(model.nodes) if node.get(NAME) == ROOT)
    if not np.array_equal(model.calculate_world_transforms()[parent], np.eye(4)):
        raise ValueError("두상 기준 변환을 확인하세요.")
    boundary = rim(head, skin)
    attributes = primitive[display_glb.ATTRIBUTES]
    for sign, name in SIDES.items():
        ids, local = np.unique(
            ears[points[ears[:, 0], 0] * sign > 0], return_inverse=True
        )
        local = local.reshape(-1, 3)
        edge = rim(points[ids], local)
        expected = boundary[boundary[:, 0] * sign > 0]
        distance, match = cKDTree(expected).query(edge)
        if (
            len(edge) != len(expected)
            or len(np.unique(match)) != len(edge)
            or distance.max() > TOLERANCE
        ):
            raise ValueError("귀 뿌리와 절개선의 대응이 일치하지 않습니다.")
        pivot = np.round(edge.mean(0) * PIVOT_GRID) / PIVOT_GRID
        attrs = {
            geometry.VERTEX_POSITION_FIELD: model.append_accessor_values(
                points[ids] - pivot,
                geometry.GLB_VECTOR_FORMAT,
                include_value_bounds=True,
            )
        }
        for field in (geometry.VERTEX_NORMAL_FIELD, appearance.VERTEX_COLOR_FIELD):
            accessor = attributes[field]
            values = source.read_accessor_values(accessor)[ids]
            attrs[field] = model.append_accessor_values(
                values, source.document[display_glb.ACCESSORS][accessor]["type"]
            )
        indices = model.append_accessor_values(
            local, geometry.GLB_SCALAR_FORMAT, INDICES_TYPE
        )
        model.meshes.append(
            {
                "name": name,
                "primitives": [
                    {
                        "attributes": attrs,
                        "indices": indices,
                        "material": primitive[MATERIAL],
                    }
                ],
            }
        )
        model.append_model_node(
            name,
            parent,
            mesh=len(model.meshes) - 1,
            **placement(sign, pivot, offset, angles),
        )
    return display_glb.compact_model(model)


def run(root, revision, offset, angles):
    if not trial.REVISION.fullmatch(revision):
        raise ValueError("검수 번호를 확인하세요.")
    entries = work.entries(root)
    opened = work.read_asset(root, entries[review.OPENED], work.MODEL)
    donor = work.read_asset(root, entries[DONOR], work.MODEL)
    blob = split(opened, donor, offset, angles)
    model = geometry.parse_binary_model(blob, readonly=True)
    parts = list(model.collect_mesh_parts())
    head = surface.read_part(model, 0)
    boundary = rim(*head[2:4])
    records = {}
    for index, sign in zip((len(parts) - 2, len(parts) - 1), SIDES, strict=True):
        node, _, points, faces, _ = surface.read_part(model, index)
        edge = rim(points, faces)
        distance = cKDTree(boundary).query(edge)[0]
        records[model.nodes[node][NAME]] = {
            "vertices": len(points),
            "faces": len(faces),
            "rim": len(edge),
            "nearestMaxMm": float(distance.max() * 1000),
        }
    scores, png = trial.compare(blob, root / trial.INPUTS)
    folder = root / (trial.GROUP + revision) / FOLDER
    entry = {
        "label": f"귀 독립 배치 · 미접합 · {revision}",
        "meanIoU": float(np.mean(scores)),
        work.MODEL: trial.store_file(root, folder / ear_cut.MODEL_FILE, blob),
        work.COMPARISON: trial.store_file(root, folder / ear_cut.COMPARISON_FILE, png),
    }
    report = {
        "ears": records,
        "offsetMm": offset,
        "anglesDeg": angles,
        "iou": scores,
        "head": ear_rejoin.CUT_HASH,
        "donor": DIGEST,
        "merged": False,
    }
    trial.store_file(
        root,
        folder / trial.REPORT,
        json.dumps(report, allow_nan=False, sort_keys=True).encode(),
    )
    work.register(root, {f"{FOLDER}-{revision}": entry})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("revision")
    parser.add_argument(SHIFT, nargs=3, type=float, default=[0.0, 0.0, 0.0])
    parser.add_argument(ANGLES, nargs=3, type=float, default=[0.0, 0.0, 0.0])
    args = parser.parse_args()
    print(run(args.root.resolve(), args.revision, args.offset_mm, args.angles_deg))
