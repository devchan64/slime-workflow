"""Export a fixed-grid game sprite sheet from a light, neutral background."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def remove_background(tile, border):
    pixels = np.array(tile.convert("RGBA"))
    rgb = pixels[:, :, :3].astype(np.int16)
    darkest = rgb.min(axis=2)
    chroma = rgb.max(axis=2) - darkest
    # A soft key keeps antialiased silhouette pixels. Only remove connected
    # background so that pale clothing enclosed by the outline stays intact.
    coverage = np.maximum((228 - darkest) / 32, (chroma - 12) / 20)
    coverage = np.clip(coverage, 0, 1)
    if border:
        coverage[:border] = coverage[-border:] = 0
        coverage[:, :border] = coverage[:, -border:] = 0
    eligible = (coverage < 1) | (pixels[:, :, 3] == 0)
    seed = np.zeros_like(eligible)
    seed[[0, -1], :] = eligible[[0, -1], :]
    seed[:, [0, -1]] = eligible[:, [0, -1]]
    background = ndimage.binary_propagation(seed, mask=eligible)
    alpha = pixels[:, :, 3]
    alpha[background] = np.rint(alpha[background] * coverage[background])
    pixels[alpha == 0] = 0
    return Image.fromarray(pixels)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cell", nargs=2, type=int, required=True, metavar=("WIDTH", "HEIGHT"))
    parser.add_argument("--frames", type=int, required=True)
    parser.add_argument("--border", type=int, default=0, help="Existing grid line width inside each cell")
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("원본과 출력 경로를 구분하세요.")
    with Image.open(args.source) as sheet:
        w, h = args.cell
        if min(w, h) <= 0 or sheet.width % w or sheet.height % h:
            parser.error("셀 크기는 시트를 정확히 나눌 수 있어야 합니다.")
        columns = sheet.width // w
        if not 0 < args.frames <= columns * (sheet.height // h):
            parser.error("프레임 수가 시트 범위를 벗어났습니다.")
        if not 0 <= 2 * args.border < min(w, h):
            parser.error("셀 내부의 경계선 폭을 확인하세요.")
        result = Image.new("RGBA", sheet.size)
        for index in range(args.frames):
            x, y = index % columns * w, index // columns * h
            tile = sheet.crop((x, y, x + w, y + h))
            result.paste(remove_background(tile, args.border), (x, y))
        result.save(args.output, format="PNG")


if __name__ == "__main__":
    main()
