"""원화 목 하단의 둥근 절단선을 정면과 측면으로 복원한다."""

from hashlib import sha256

import numpy as np

from scripts.head_helix_roll import fit, helix

SOURCE_HASH = "cfe28431834a314d024c2103a92d3f8db3c3a474f42c93bc088045a0cc2453cc"


def round_base(points, rise_mm):
    """목의 아래쪽만 타원 단면의 중심에서 멀어질수록 들어 올린다."""
    if not 0 < rise_mm <= 7:
        raise ValueError("목 하단 상승량은 0 초과 7 mm 이하입니다.")
    x, y, z = points.T * 1000
    radius = (x / 41) ** 2 + ((z + 14) / 41) ** 2
    shift = rise_mm * radius**3 - 1.3
    result = points.copy()
    result[:, 0] *= 1 - 0.016 * fit.smooth((723 - y) / 13)
    result[:, 1] += 0.001 * shift * fit.smooth((726 - y) / 20)
    return result


def build(data, rise_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("목 하단 조형은 r27.252 전체 두상에서 시작합니다.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    result = round_base(points, rise_mm)
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)


def score(mask, reference):
    """목 아래 46행에서 한쪽만 존재하는 열도 잔차에 포함한다."""

    def edge(image):
        section = image[-46:]
        return np.where(section.any(axis=0), 46 - np.argmax(section[::-1], axis=0), 0)

    a, b = edge(mask), edge(reference)
    valid = (a > 0) | (b > 0)
    if not valid.any():
        raise ValueError("목 하단을 찾을 수 없습니다.")
    return float(np.abs(a - b)[valid].mean())


def compare(root, views, before, after, out=None):
    """원화와 같은 카메라에서 8방향 목 하단의 픽셀 편차와 중첩을 기록한다."""
    from PIL import Image

    from scripts import head_material_review as material

    trial = material.blink.ear.review.trial
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        refs = archive[trial.MASK].astype(bool)
    meshes = [
        material.assemble(
            material.blink.geometry.parse_binary_model(blob, readonly=True)
        )
        for blob in (before, after)
    ]
    rows = []
    errors = []
    for slot in range(material.blink.SLOTS):
        masks = [material.render(mesh, views, slot)[0][:, :, 0] > 0 for mesh in meshes]
        ref = refs[slot]
        errors.append([score(m, ref) for m in masks])
        if out is not None:
            rows.append(
                np.hstack([np.stack([ref, m, m], axis=-1)[-65:, 90:310] for m in masks])
            )
    if out is not None:
        image = Image.fromarray(np.vstack(rows).astype(np.uint8) * 255)
        image.resize(
            (image.width * 2, image.height * 2), Image.Resampling.NEAREST
        ).save(out)
    return {
        "beforePx": np.array(errors)[:, 0].tolist(),
        "afterPx": np.array(errors)[:, 1].tolist(),
        "meanPx": np.mean(errors, axis=0).tolist(),
    }
