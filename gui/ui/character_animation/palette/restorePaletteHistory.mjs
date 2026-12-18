import { buildPaletteLookup } from "./processSpritePalette.mjs";

// 보이는 색은 축소 전 시트에서, 지우개로 복원할 숨은 색은 원본에서 가져온다.
export function restorePaletteHistory(sheet, before) {
  const {
    frameWidthPixels: w,
    frameHeightPixels: h,
    colorHexValues,
    frameIndexList,
    paletteUsageCounts,
  } = sheet;
  const columns = before.width / w;
  if (!Number.isInteger(columns) || (before.height / h) * columns !== frameIndexList.length)
    throw Error("원본과 축소 전 시트의 크기가 다릅니다.");
  const exact = new Map(colorHexValues.map((hex, i) => [parseInt(hex, 16), i + 1]));
  const { selectPaletteIndex } = buildPaletteLookup(colorHexValues);
  paletteUsageCounts.fill(0);
  sheet.savedMasks = frameIndexList.map((indices, f) => {
    const mask = new Uint8Array(indices.length);
    const start = Math.floor(f / columns) * h * before.width + (f % columns) * w;
    for (let i = 0; i < indices.length; i++) {
      const j = (start + Math.floor(i / w) * before.width + (i % w)) * 4;
      if (before.data[j + 3] < 128) mask[i] = 1;
      else {
        const r = before.data[j],
          g = before.data[j + 1],
          b = before.data[j + 2];
        indices[i] = exact.get((r << 16) | (g << 8) | b) ?? selectPaletteIndex(r, g, b);
      }
      paletteUsageCounts[indices[i]]++;
    }
    return mask;
  });
  return sheet;
}
