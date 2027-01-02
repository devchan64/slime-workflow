"""등록된 두상에서 정면·측면 원화와 카메라를 고정해 실루엣을 5회 수정한다."""

import argparse
import json
import shutil

import numpy as np
from scipy.ndimage import gaussian_filter1d

from scripts import head_side_first as head

BASE = "r27.4"
STEPS = (
    "열린 목 하단 높이",
    "정면 두개골 폭",
    "정면 턱과 목 폭",
    "측면 이마·코·입술 외곽",
    "정면 이륜 외곽",
)
LOG = "passes.json"
ROWS = np.arange(head.SIZE)


def edges(mask):
    return mask.argmax(1), head.SIZE - 1 - mask[:, ::-1].argmax(1)


def sample(y, delta, valid, sigma):
    values = np.where(valid, delta, 0.0)
    return np.interp(y, ROWS, gaussian_filter1d(values, sigma))


def deform(points, faces, views, targets, index):
    """행별 잔차를 부드럽게 확산한다. 목 경계의 모든 점은 같은 높이를 유지한다."""
    p = points.copy()
    slot = head.SIDE if index in (0, 3) else head.FRONT
    target = targets[slot][0]
    origin, axes = head.review.camera(slot, views)
    u, y, _ = (p @ axes.T + origin).T
    _, visible = head.review.projected(p, faces, views, slot, target.shape)
    valid = target.any(1) & visible.any(1)
    left, right = edges(target)
    lo, hi = edges(visible)
    if index == 0:
        # 두 원화에서 목 너비가 절반 이상 남아 있는 마지막 공통 행을 택한다.
        end = min(np.flatnonzero(data[0].sum(1) > 60)[-1] for data in targets.values())
        p[:, 1] += (
            (end - y.max())
            / axes[1, 1]
            * np.clip((y - 345) / (y.max() - 345), 0, 1) ** 2
        )
    elif index == 3:
        delta = sample(y, right - hi, valid & (ROWS < 335), 2)
        p[:, 2] += delta * np.clip((u - 260) / 55, 0, 1) / axes[0, 2]
    else:
        residual = ((right - left) - (hi - lo)) * 0.5
        start, stop, sigma, cap = [
            (0, 0, 0, 0),
            (20, 160, 3, 4),
            (265, 376, 3, 3),
            (0, 0, 0, 0),
            (165, 259, 6, 2),
        ][index]
        shift = sample(y, residual, valid & (ROWS >= start) & (ROWS <= stop), sigma)
        radius = abs(u - origin[0])
        envelope = np.interp(y, ROWS, (hi - lo) * 0.5)
        weight = np.clip(radius / np.maximum(1, envelope), 0, 1) ** 2
        if index == 4:
            weight *= np.clip((radius - 123) / 10, 0, 1) ** 2
        p[:, 0] += np.sign(p[:, 0]) * np.clip(shift, -cap, cap) * weight / axes[0, 0]
    return p


def generate(root, first):
    reviews = root / head.REVIEWS
    base = reviews / BASE
    side = reviews / head.SIDE_REV
    targets = {
        head.SIDE: head.read_stage(side, [head.SIDE]),
        head.FRONT: head.read_stage(base, list(head.ORDER)),
    }
    _, views = head.load_source(root)
    previous = base
    results = []
    for index, label in enumerate(STEPS):
        folder = reviews / f"r27.{first + index}"
        folder.mkdir()
        shutil.copyfile(base / head.CACHE, folder / head.CACHE)
        model = head.geometry.parse_binary_model(
            (previous / head.MODEL).read_bytes(), readonly=True
        )
        points, faces = head.material.assemble(model, use_materials=True)[:2]
        updated = deform(points, faces, views, targets, index)
        output = head.geometry.StudioBinaryModel()
        head.modeling.append_mesh_geometry(
            output, head.NAME, updated * 0.001, faces, [0.75, 0.65, 0.55, 1]
        )
        blob = output.serialize_binary_model()
        (folder / head.MODEL).write_bytes(blob)
        entry = {"revision": folder.name, "source": previous.name, "step": label}
        try:
            report = head.inspect(blob, views, targets, folder, side)
            before = json.loads((previous / head.REPORT).read_text())
            entry.update(
                iou=report["iou"],
                ear=report["earDistancePx"],
                accepted=bool(
                    np.all(np.array(report["iou"]) >= before["iou"])
                    and sum(report["iou"]) > sum(before["iou"])
                ),
            )
        except ValueError as exc:
            entry.update(accepted=False, error=str(exc))
        results.append(entry)
        if entry["accepted"]:
            previous = folder
        (folder / LOG).write_text(json.dumps(results, ensure_ascii=False, indent=2))
        print(entry, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=int)
    generate(
        head.contract.STUDIO_PROJECT_ROOT / head.PROJECT, parser.parse_args().first
    )
