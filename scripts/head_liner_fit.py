"""r27.1 원화의 윗속눈썹을 별도로 추적해 r27.228의 독립 메시와 비교한다."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from scripts.ear_primary_stage import MODEL
from scripts.head_blink_lashes import (
    LASH_PARTS,
    STRIP_SIZE,
    display_glb,
    geometry,
    surface,
    verify_strip,
)
from scripts.head_lid_seal import update
from scripts.head_reference_eyes import ear, eye

SOURCE_HASH = "d47b6fbc5d1050793f873a0f2374250af446c944d25ceecfde8b98e1d49639c2"
FIT = np.array(
    [
        -0.41802805550162014,
        -0.7397003606514826,
        0.14674559648345742,
        -0.07521169611672222,
        -0.18614911253922595,
        0.2665308196447928,
        0.44952398949194733,
        -0.0978560021003003,
        -0.7441058573589578,
        -0.20224767928842596,
        0.7504072548391252,
        -0.1852922830979783,
        -0.05214518022629849,
        -0.14211356835117442,
        0.015861116628609808,
        -0.051327900658115995,
        -0.48594074148425587,
        -0.47895504771522923,
    ]
)
REPORT = "liner.json"
SHEET = "liner.png"
# eye.CROPS 내부 원화 px. 눈썹·주름·홍채와 피부 음영은 제외한다.
OUTLINES = (
    [
        (14, 21),
        (21, 15),
        (30, 11),
        (40, 9),
        (50, 9),
        (59, 11),
        (65, 14),
        (71, 20),
        (75, 30),
        (69, 22),
        (63, 18),
        (55, 15),
        (45, 14),
        (36, 16),
        (28, 20),
        (22, 25),
        (18, 24),
    ],
    [
        (21, 31),
        (25, 20),
        (30, 15),
        (39, 10),
        (49, 9),
        (58, 9),
        (67, 11),
        (76, 15),
        (83, 21),
        (81, 23),
        (76, 25),
        (70, 20),
        (62, 16),
        (51, 14),
        (41, 15),
        (33, 18),
        (27, 22),
    ],
    [
        (14, 20),
        (23, 14),
        (36, 9),
        (48, 7),
        (58, 7),
        (67, 9),
        (73, 13),
        (77, 18),
        (79, 27),
        (73, 19),
        (67, 15),
        (58, 13),
        (47, 13),
        (36, 16),
        (22, 23),
        (17, 22),
    ],
    [
        (11, 29),
        (16, 19),
        (22, 13),
        (29, 10),
        (36, 8),
        (42, 9),
        (47, 11),
        (50, 15),
        (52, 15),
        (50, 20),
        (46, 22),
        (44, 18),
        (40, 15),
        (35, 14),
        (29, 14),
        (23, 17),
        (17, 21),
    ],
    [
        (30, 18),
        (33, 18),
        (38, 13),
        (44, 11),
        (50, 11),
        (57, 13),
        (63, 17),
        (68, 23),
        (72, 32),
        (65, 23),
        (58, 19),
        (51, 16),
        (45, 17),
        (40, 20),
        (38, 25),
        (34, 24),
    ],
    [
        (12, 33),
        (13, 23),
        (18, 15),
        (24, 11),
        (32, 8),
        (41, 7),
        (53, 9),
        (65, 13),
        (79, 20),
        (77, 22),
        (71, 25),
        (64, 20),
        (53, 16),
        (43, 14),
        (33, 14),
        (25, 16),
        (19, 20),
        (15, 27),
    ],
)


def target(index):
    mask = np.zeros((eye.HEIGHT * eye.ZOOM, eye.WIDTH * eye.ZOOM), np.uint8)
    cv2.fillPoly(mask, [np.asarray(OUTLINES[index], np.int32) * eye.ZOOM], 1)
    return mask.astype(bool)


def reshape(points, coefficients):
    """뿌리에서 끝으로 갈수록 이동량을 늘린다. 양쪽에 같은 국소 좌표를 쓴다."""
    q = points.copy().reshape(-1, STRIP_SIZE, 3)
    u = np.linspace(0, 1, len(q))
    v = np.linspace(0, 1, STRIP_SIZE // 2)
    v = np.r_[v, v[::-1]]
    knots = np.linspace(0, 1, 6)
    delta = np.stack(
        [np.interp(u, knots, row) for row in np.asarray(coefficients).reshape(3, 6)],
        axis=1,
    )
    delta[:, 0] *= np.sign(q[:, 0, 0])
    q += delta[:, None, :] * v[None, :, None] * 0.001
    return q.reshape(-1, 3)


def build(data, coefficients):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH or not np.all(
        np.abs(coefficients) <= 3
    ):
        raise ValueError("r27.228과 ±3mm 이내의 속눈썹 이동량이 필요합니다.")
    return _apply_strip(data, coefficients)


def _apply_strip(data, coefficients):
    model = geometry.parse_binary_model(data)
    for index in LASH_PARTS:
        part = surface.read_part(model, index)
        _, prim, p, f, _ = part
        (morph,) = prim[display_glb.TARGETS]
        closed = p + model.read_accessor_values(morph[geometry.VERTEX_POSITION_FIELD])
        q = reshape(p, coefficients)
        surface.write_part(model, part, q, f)
        update(model, morph, q, f, closed)
    blob = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(blob, readonly=True)
    for index in LASH_PARTS:
        _, prim, p, f, _ = surface.read_part(saved, index)
        (morph,) = prim[display_glb.TARGETS]
        verify_strip(
            p, saved.read_accessor_values(morph[geometry.VERTEX_POSITION_FIELD]), f
        )
    return blob


JOINT_FIT = np.array(
    [
        0.108,
        -0.20250568985783107,
        0.108,
        -0.19468449491901246,
        -0.108,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        -0.108,
        0.108,
        0.108,
        0.21600000000000003,
        0.21600000000000003,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        -0.047999999999999994,
        0.047999999999999994,
        -0.047999999999999994,
        -0.096,
        0.096,
        0.0,
        0.047999999999999994,
        0.096,
        0.047999999999999994,
        0.01174351231453187,
        -0.096,
        0.0,
        -0.096,
        -0.096,
        -0.047999999999999994,
        -0.096,
        -0.096,
    ]
)


HEIGHT_FIT = np.array(
    [
        -0.19519379247480656,
        -0.22912373757809348,
        0.13830803260821686,
        -0.1294305867851251,
        -0.11177443335808515,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        -0.03687531132077167,
        0.05053653567981485,
        -0.26780423991081476,
        -0.17545630819137123,
        -0.09924195908156927,
        0.0,
        0.0,
        0.0,
        0.0,
        0.0,
        0.03698407321967862,
        0.03698407321967862,
        0.06965536461754063,
        0.06965536461754063,
        0.0,
        -0.07896176391829726,
        0.029978157790381692,
        -0.13690820443368532,
        0.06515780455657087,
        0.008680762751592012,
        0.0,
        -0.009867487509092634,
        0.05143255269304296,
        -0.047304180539854704,
        0.07250111008204663,
        -0.1027865304047887,
        0.0,
        -0.16153557862381002,
        0.11766770960612637,
        -0.008415187627920475,
        -0.15923273191550782,
        -0.17301697446735823,
    ]
)


def adjust_height(data, offset_mm):
    """상단 회전량에 기준 반경 20mm의 호 길이를 더한다. 양수는 윗눈꺼풀을 높인다."""
    if not -0.4 <= offset_mm <= 0.4:
        raise ValueError("높이 보정은 ±0.4mm 이내로 지정하세요.")
    coefficients = HEIGHT_FIT.copy()
    coefficients[:5] += offset_mm
    return joint_build(data, coefficients)


def joint_build(data, coefficients):
    """r27.229에서 윗눈꺼풀·속눈썹 뿌리 회전 후 끝단 형상을 조절한다."""
    from scripts import head_eye_balance as balance

    c = np.asarray(coefficients, float)
    if (
        hashlib.sha256(data).hexdigest() != balance.LINER_HASH
        or c.shape != (42,)
        or not np.all(np.abs(c[24:]) <= 1)
    ):
        raise ValueError("r27.229 원본과 눈꺼풀 24개, 끝단 18개 계수가 필요합니다.")
    if np.any(c[24::6]):
        raise ValueError("내안각 첫 단면 끝의 추가 변위는 0이어야 합니다.")
    return _apply_strip(balance.build(data, c[:24]), c[24:])


def compare(blob, views):
    """전체 두상을 스킨 적용한 뒤 깊이 검사에서 보이는 윗속눈썹만 집계한다."""
    from workflow.domains.modeling_studio import face_motion_review

    model = geometry.parse_binary_model(blob, readonly=True)
    posed, _ = face_motion_review.pose(model, np.zeros(8))
    parts = [posed[i] for i in eye.PARTS]
    panels = []
    rows = []
    for index, (slot, x) in enumerate(eye.CROPS):
        labels = eye.visible_parts(parts, index, views)
        actual = np.isin(labels, LASH_PARTS)
        ref = target(index)
        shared = ref & actual
        image = np.zeros((*ref.shape, 3), np.uint8)
        image[shared] = [212, 222, 230]
        image[ref & ~actual] = [255, 155, 45]
        image[actual & ~ref] = [22, 198, 205]
        panels.append(image)
        rows.append(
            {
                "slot": slot,
                "centerX": x,
                "linerIoU": float(shared.sum() / (actual | ref).sum()),
                "openingIoU": eye.score(
                    np.isin(labels, eye.PARTS[1:3]), eye.reference(index)
                )["iou"],
            }
        )
    return rows, np.hstack(panels)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("camera", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--joint", action="store_true")
    mode.add_argument("--height", action="store_true")
    args = parser.parse_args()
    original = (args.source / MODEL).read_bytes()
    if args.height:
        candidate = adjust_height(original, 0)
    else:
        candidate = (
            joint_build(original, JOINT_FIT) if args.joint else build(original, FIT)
        )
    views = ear.inputs(args.root, args.camera)[0]
    before, a = compare(original, views)
    after, b = compare(candidate, views)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(candidate)
    (args.out / REPORT).write_text(
        json.dumps({"before": before, "after": after}, indent=2)
    )
    Image.fromarray(np.vstack((a, b))).save(args.out / SHEET)
