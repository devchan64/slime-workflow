"""연속 수평 단면의 같은 좌표를 비교한다. 형상 변경 없이 원시 계단을 보존한다."""

import argparse


import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts import head_section_fit as fit

STACK = "horizontal-stack.png"
LEVELS = (161, 195, 251, 263)
OFFSETS = (-3, 0, 1, 4)
COLORS = ("#365879", "#54cfff", "#ffb84d", "#ad664c")
PAPER = "#0b1523"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def jump(field, y):
    pair = field[y : y + 2]
    valid = np.all(pair > 0, axis=0)
    if not valid.any():
        raise ValueError("인접 단면에 공통 표본이 없습니다.")
    delta = np.where(valid, abs(pair[1] - pair[0]), 0)
    return int(delta.argmax()), float(delta.max())


def curves(draw, fields, y, origin, scale):
    # 한쪽만 보되 뒤통수에서 앞쪽으로 깊이가 증가하는 축을 고정한다.
    depth, width = fields
    for offset, color in zip(OFFSETS, COLORS, strict=True):
        row = y + offset
        for axis, series in enumerate((depth[row], width[row])):
            x = np.arange(len(series))
            u, z = (fit.MID - x, series) if axis == 0 else (series, x)
            screen = np.column_stack((origin[0] + scale * u, origin[1] + scale * z))
            mask = (series > 0) & (u >= 0) & (u <= 150) & (z >= 100) & (z <= 380)
            for chunk in np.split(screen[mask], np.where(np.diff(x[mask]) != 1)[0] + 1):
                if len(chunk) > 1:
                    draw.line(
                        list(map(tuple, chunk)),
                        fill=color,
                        width=3 if offset in (0, 1) else 1,
                    )


def render(folder, levels=LEVELS):
    with np.load(folder / fit.HULL) as data:
        fields = data["depth"], data["width"]
    image = Image.new("RGB", (440 * len(levels), 960), PAPER)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 22)
    small = ImageFont.truetype(FONT, 17)
    draw.text(
        (24, 14),
        "Horizontal sections   /   one side   /   anterior down    •    20 px grid",
        font=font,
    )
    for j, y in enumerate(levels):
        left = 440 * j + 24
        draw.text((left, 62), f"Y  {y} → {y + 1}", font=font)
        for i, (offset, color) in enumerate(zip(OFFSETS, COLORS, strict=True)):
            draw.text((left + i * 88, 98), f"Y {y + offset}", fill=color, font=small)
        for x in range(0, 151, 20):
            draw.line((left + 2.5 * x, 130, left + 2.5 * x, 830), fill="#23354a")
        for z in range(0, 281, 20):
            draw.line((left, 130 + 2.5 * z, left + 375, 130 + 2.5 * z), fill="#23354a")
        curves(draw, fields, y, (left, -120), 2.5)
        for i, (name, field) in enumerate(
            zip(("Front depth", "Side half-width"), fields, strict=True)
        ):
            index, value = jump(field, y)
            draw.text(
                (left, 852 + i * 32),
                f"{name}   max Δ {value:.2f} px   @ {index}",
                font=small,
            )
    return image


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    args = parser.parse_args()
    if not fit.p.overlay.REVISION.fullmatch(args.revision):
        parser.error("검수 번호 확인 필요")
    folder = (
        fit.p.head.contract.STUDIO_PROJECT_ROOT
        / fit.p.head.PROJECT
        / fit.p.head.REVIEWS
        / args.revision
    )
    image = render(folder)
    with (folder / STACK).open("xb") as handle:
        image.save(handle, format="PNG")
