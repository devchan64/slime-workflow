// 투명 영역에 직접 닿은 밝은 저채도 픽셀만 선택한다. 한 번에 한 겹만 검사한다.
export function selectBackgroundFringe({
  width, height, cellWidth, cellHeight, visible, protectedAt, colorAt,
  brightness = 190, maxChroma = 32,
}) {
  const selected = new Uint8Array(width * height);
  for (let i = 0; i < selected.length; i++) {
    if (!visible(i) || protectedAt(i)) continue;
    const x = (i % width) % cellWidth;
    const y = Math.floor(i / width) % cellHeight;
    const edge = (x > 0 && !visible(i - 1)) || (x + 1 < cellWidth && !visible(i + 1))
      || (y > 0 && !visible(i - width)) || (y + 1 < cellHeight && !visible(i + width));
    if (!edge) continue;
    const [r, g, b] = colorAt(i);
    const low = Math.min(r, g, b);
    if (low >= brightness && Math.max(r, g, b) - low <= maxChroma) selected[i] = 1;
  }
  return selected;
}
