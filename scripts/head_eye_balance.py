"""r27.224의 안구 중심을 기준으로 위아래 눈꺼풀을 두 축으로 조절한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.head_lid_seal import STRIP_SIZE, update
from scripts.head_upper_arch import (
    MODEL,
    SKIN_AND_LASHES,
    clearance,
    display_glb,
    face_motion_review,
    fit,
    geometry,
    replay_lashes,
    surface,
)

SOURCE_HASH = "0d33e1898bb41fa93d0348f8415182338f897062b6717f4b8804c5d1f4799664"


EXPANDED_HASH = "84db96cdbdb6820a971e77417c9cacf450a7dfbb0ce149d65943deb35f23272e"
LINER_HASH = "db0960d170026d5cfccfdb7ad5c7d00f00dfca678068db40072f063d524db09a"
LOWER_ARC_HASH = "2f972c2b93eb6353fd8f94ce941ba5824f496376c04c74b7c3e7b7fc82b83a74"
SPACING_HASH = "3fd7dd9e600fb35173466d5d992642148829eccc6e4d6bf702dfd3683dfff191"
SPACING_PIVOT = (34.3, 47.55)
BASE_PIVOT = (34.5, 49.4)
EXPANDED_PIVOT = (33.5, 48.75)


def basis(p, pivot=BASE_PIVOT):
    x, y, z = p.T * 1000
    h = abs(x)
    dy = y - 829.8
    dz = z - pivot[1]
    s = fit.smooth
    w = s((h - 10) / 10) * s((61 - h) / 10) * s((27 - abs(dy)) / 15) * s((dz + 2) / 10)
    u = s((dy + 3) / 7)
    nodes = np.array([21, 30, 38, 46, 53])
    g = np.exp(-(((h[:, None] - nodes) / 6) ** 2))
    return w[:, None] * np.hstack([g * u[:, None], g * (1 - u[:, None])]), dy, dz


def deform(p, c, pivot=BASE_PIVOT):
    """앞 20개는 상하·좌우 회전, 나머지 4개는 내안각 위아래 두 지점의 전진량(mm)이다."""
    a, y, z = basis(p, pivot)
    t = a @ c[:10] / 20
    q = p.copy()
    q[:, 1] += 0.001 * (y * (np.cos(t) - 1) + z * np.sin(t))
    q[:, 2] += 0.001 * (z * (np.cos(t) - 1) - y * np.sin(t))
    t = a @ c[10:20] / 20
    u = abs(p[:, 0]) * 1000 - pivot[0]
    v = q[:, 2] * 1000 - pivot[1]
    q[:, 0] += np.sign(p[:, 0]) * 0.001 * (u * (np.cos(t) - 1) + v * np.sin(t))
    q[:, 2] += 0.001 * (v * (np.cos(t) - 1) - u * np.sin(t))
    if len(c) == 24:
        h = abs(p[:, 0]) * 1000
        s = fit.smooth
        w = s((h - 6) / 10) * s((38 - h) / 12) * s((z + 1) / 11) * s((21 - abs(y)) / 11)
        u = s((y + 5) / 7)
        v = s((h - 19) / 8)
        q[:, 2] += (
            0.001
            * w
            * (
                (1 - v) * (u * c[20] + (1 - u) * c[21])
                + v * (u * c[22] + (1 - u) * c[23])
            )
        )
    return q


def move(j, p, c, pivot=BASE_PIVOT):
    if j == 0:
        return deform(p, c, pivot)
    if j < 3:
        return p
    roots = (p[::STRIP_SIZE] + p[STRIP_SIZE - 1 :: STRIP_SIZE]) / 2 - [
        0,
        0,
        replay_lashes.ROOT_GAP_MM / 1000,
    ]
    return p + np.repeat(deform(roots, c, pivot) - roots, STRIP_SIZE, axis=0)


def build(data, coefficients, *, inward_mm=0):
    """폐안 모프는 각 눈의 중립 변위를 상쇄해 기존 접촉선을 유지한다."""
    digest = hashlib.sha256(data).hexdigest()
    if digest in (SPACING_HASH, LOWER_ARC_HASH) and not inward_mm:
        pivot = SPACING_PIVOT
    elif digest in (EXPANDED_HASH, LINER_HASH) and not inward_mm:
        pivot = EXPANDED_PIVOT
    elif digest == SOURCE_HASH:
        pivot = BASE_PIVOT
    else:
        raise ValueError("원본 두상과 안구 이동량을 확인하세요.")
    c = np.asarray(coefficients, float)
    if (
        c.shape not in ((20,), (24,))
        or not np.all(np.abs(c[:20]) <= 1)
        or not np.all((c[20:] >= 0) & (c[20:] <= 3))
    ):
        raise ValueError(
            "범위 내 조형 회전 계수 20개와 선택적 깊이 계수 4개가 필요합니다."
        )
    model = geometry.parse_binary_model(data)
    for i in SKIN_AND_LASHES:
        part = surface.read_part(model, i)
        _, prim, p, f, _ = part
        q = move(i, p, c, pivot)
        fit.region_transfer.verify(p, q, f, [])
        surface.write_part(model, part, q, f)
        for j, target in enumerate(prim[display_glb.TARGETS]):
            delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
            posed = q + delta
            if i != 0:
                posed = p + delta
            elif j < 2:
                side = p[:, 0] > 0 if j == 0 else p[:, 0] < 0
                posed[side] = p[side] + delta[side]
            fit.region_transfer.verify(p + delta, posed, f, [])
            update(model, target, q, f, posed)
    if inward_mm:
        from scripts.head_socket_depth import move_pivots

        if not 0 < inward_mm <= 0.25:
            raise ValueError("안구 중심 이동량은 0~0.25mm입니다.")
        for index in (1, 2):
            item = surface.read_part(model, index)
            points = item[2].copy()
            points[:, 0] -= np.sign(points[0, 0]) * inward_mm * 0.001
            surface.write_part(model, item, points, item[3])
        move_pivots(model, 0, inward_mm=inward_mm)
    blob = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(blob, readonly=True)
    clearance(saved)
    face_motion_review.lash_indices(face_motion_review.pose(saved, np.zeros(8))[0])
    return blob


BALANCED = np.array(
    [
        -0.38581612388305997,
        -0.007543678401625526,
        0.0741429597275358,
        0.09570335722190278,
        -0.23707682050909204,
        -0.6232,
        -0.027919932979058593,
        0.2031065127132834,
        0.07483995617338528,
        -0.5887132790376433,
        -0.05028131652269131,
        -0.4866699999999999,
        -0.5465299999999998,
        -0.2132,
        -0.6221556820673727,
        0.2829459447159419,
        0.0,
        -0.6232,
        0.41000000000000003,
        0.5465299999999998,
    ]
)

CORNER_FIT = np.array(
    [
        -0.46931612388306,
        -0.07404367840162551,
        0.12158273586816143,
        0.16220335722190277,
        -0.17057682050909206,
        -0.5567,
        0.0385800670209414,
        0.1366065127132834,
        0.14133995617338527,
        -0.6552132790376433,
        -0.1167813165226913,
        -0.5531699999999998,
        -0.48002999999999985,
        -0.2797,
        -0.5556556820673727,
        0.33110992942526996,
        0.06649999999999999,
        -0.6655275774802674,
        0.47650000000000003,
        0.6130299999999999,
        0.16952421102539264,
        0.1575,
        0.1575,
        0.1575,
    ]
)

EXPANDED_FIT = np.array(
    [
        -0.08648660525758257,
        -0.12816357786457525,
        -0.12516042690170281,
        0.152531467998307,
        0.13471921653257374,
        0.16980813792027882,
        0.19218012839632667,
        0.1843143341205803,
        0.0,
        -0.18239737122499206,
        -0.02517298826820264,
        0.08657340821504222,
        0.0,
        -0.26599999999999996,
        0.0,
        -0.10497993560849939,
        0.13299999999999995,
        -0.26599999999999996,
        -0.13299999999999998,
        0.13299999999999998,
        0.557290809293624,
        0.4092852470921471,
        0.0,
        0.043253437500000005,
    ]
)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--corners", action="store_true")
    modes.add_argument("--expanded", action="store_true")
    args = parser.parse_args()
    data = (args.source / MODEL).read_bytes()
    if args.expanded != (hashlib.sha256(data).hexdigest() == EXPANDED_HASH):
        parser.error("r27.227과 --expanded를 함께 사용하세요.")
    blob = build(
        data,
        EXPANDED_FIT if args.expanded else CORNER_FIT if args.corners else BALANCED,
        inward_mm=0.2 if args.corners else 0,
    )
    args.out.mkdir()
    (args.out / MODEL).write_bytes(blob)
