"""정점 대응이 유지된 두상의 귀에서 리비전별 변위와 꺾임을 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts import head_ear_surface_review as review

VERSIONS = (
    235,
    236,
    237,
    238,
    239,
    240,
    241,
    242,
    243,
    244,
    245,
    246,
    248,
    250,
    251,
    252,
    *range(253, 266),
)
DISPLAY = (235, 240, 242, 245, 248, 251, 264, 265)
REPORT = "ear-history.json"
CHART = "ear-history.png"
MODEL = review.ear.helix.MODEL
FOLDER = "comparison-r27.{}"
CAMERA = 174


def load(root, n):
    model = review.ear.helix.geometry.parse_binary_model(
        (root / FOLDER.format(n) / MODEL).read_bytes(), readonly=True
    )
    p, f = review.ear.helix.surface.read_part(model, 0)[2:4]
    return p, f, model


def run(root, out):
    mat = review.material
    views = mat.blink.ear.inputs(root, root / FOLDER.format(CAMERA))[0]
    trial = mat.blink.ear.review.trial
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        refs = archive[trial.RGB]
    p, f, _ = load(root, VERSIONS[0])
    x, y, z = p.T * 1000
    mask = (x < -66) & (y > 780) & (y < 850) & (z < 0) & (z > -50)
    local = f[mask[f].all(1)]
    records = []
    prev = p
    w, h = 180, 220
    windows = [(0, 31), (1, 47), (2, 109), (3, 215), (4, 268)]
    chart = Image.new("RGB", (w * (1 + len(DISPLAY)), h * len(windows) + 28), "#142333")
    draw = ImageDraw.Draw(chart)
    draw.text((8, 5), "r27.1", fill="white")
    for row, (slot, left) in enumerate(windows):
        chart.paste(
            Image.fromarray(refs[slot, 154:276, left : left + 100]).resize((w, h)),
            (0, 28 + row * h),
        )
    for n in VERSIONS:
        q, g, model = load(root, n)
        if not np.array_equal(f, g):
            raise ValueError(f"r27.{n} 정점 연결 불일치")
        delta = np.linalg.norm((q - prev) * 1000, axis=1)
        shift = np.linalg.norm((q - p) * 1000, axis=1)
        peak = int(np.argmax(delta * mask))
        record = {
            "version": n,
            "maxMm": float(delta[peak]),
            "pointMm": (q[peak] * 1000).tolist(),
            "fromStartMm": float(shift[mask].max()),
            "changed": int((delta[mask] > 0).sum()),
            **review.angles(q, local),
        }
        records.append(record)
        print(
            n,
            round(record["maxMm"], 2),
            np.round(record["pointMm"], 1) if record["changed"] else "-",
            round(record["p95"], 2),
            record["over45"],
            flush=True,
        )
        prev = q
        if n in DISPLAY:
            col = DISPLAY.index(n) + 1
            draw.text((col * w + 8, 5), f"r27.{n}", fill="white")
            mesh = mat.assemble(model)
            for row, (slot, left) in enumerate(windows):
                gray = mat.render(mesh, views, slot, window=(left, 154, 3))[0][
                    :366, :300
                ]
                chart.paste(
                    Image.fromarray(gray).resize((w, h)), (col * w, 28 + row * h)
                )
    chart.save(out / CHART)
    (out / REPORT).write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root, args.out)


def restore(root):
    """현재 두상에서 r27.240~252 사이 편집된 정점만 되돌린다. 후속 변경과 겹치면 중단한다."""
    from hashlib import sha256

    hashes = {
        240: "60c3abf9d5cd03676617079362baf54972acdbd6db6c42e51fd2af833e335dee",
        252: "cfe28431834a314d024c2103a92d3f8db3c3a474f42c93bc088045a0cc2453cc",
        264: "e9a9e3ea79d00f6fc5bfe6f6f42bbbd68bcdfc5d1acb4a5e7cdaa74027863815",
    }
    helix = review.ear.helix
    parts = []
    for n, digest in hashes.items():
        blob = (root / FOLDER.format(n) / MODEL).read_bytes()
        if sha256(blob).hexdigest() != digest:
            raise ValueError(f"r27.{n} 원본이 다릅니다.")
        model = helix.geometry.parse_binary_model(blob)
        parts.append(helix.surface.read_part(model, 0))
    old, end, current = parts
    if any(not np.array_equal(part[3], current[3]) for part in parts[:2]):
        raise ValueError("정점 연결이 다릅니다.")
    edited = np.any(old[2] != end[2], axis=1)
    if not np.array_equal(current[2][edited], end[2][edited]):
        raise ValueError("복원 대상에 후속 조형이 있습니다.")
    restored = current[2].copy()
    restored[edited] = old[2][edited]
    return helix.encode(model, current, restored, 0)


HELIX_SOURCES = {
    206: "ae166a9ffec48c403e3602c817e929295caccd8e5b05eeced7443fa193082868",
    266: "6f779c9f546623a1bf911dc4e0c3365f2dcb065b685fd4092c40256eb1302fb1",
}


def upper_helix(root, strength=1.0, smoothing=0.12):
    """두상의 다른 부위에서 면이 달라졌으므로 이륜과 인접한 면의 대응만 요구한다."""
    from hashlib import sha256
    from scripts.head_helix_roll import diffuse, helix

    if not 0 < strength <= 1:
        raise ValueError("복원 강도는 0 초과 1 이하입니다.")
    parts = []
    for version, digest in HELIX_SOURCES.items():
        data = (root / FOLDER.format(version) / MODEL).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"r27.{version} 원본을 확인하세요.")
        model = helix.geometry.parse_binary_model(data)
        parts.append(helix.surface.read_part(model, 0))
    donor, current = parts
    p, f = current[2:4]
    x, y, z = p.T * 1000
    local = (abs(x) > 75) & (y > 780) & (y < 850) & (z < 0) & (z > -50)
    g = donor[3]
    if not np.array_equal(f[local[f].any(1)], g[local[g].any(1)]):
        raise ValueError("이륜의 면 대응을 확인하세요.")
    t = local * np.clip((y - 784) / 30, 0, 1) * np.clip((abs(x) - 75) / 4, 0, 1)
    weight = t * t * (3 - 2 * t)
    target = diffuse(donor[2], g, weight, smoothing) if smoothing else donor[2]
    q = p + (target - p) * (strength * weight[:, None])
    return helix.encode(model, current, q, 0)
