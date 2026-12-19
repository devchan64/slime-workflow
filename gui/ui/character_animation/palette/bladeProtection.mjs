// 흰 배경의 얇은 검날은 복원·양자화 뒤 배경과 같은 색이 될 수 있어 원본에서 찾는다.
export const bladeMaskSettings = Object.freeze({ threshold: 215, bladeThreshold: 239, lowerEdge: 205 });

export function findBladeProtection(rgba, width, cellWidth, cellHeight) {
  const { threshold, bladeThreshold, lowerEdge } = bladeMaskSettings;
  if (rgba.length % 4) throw Error("검날 보호에는 RGBA 원본이 필요합니다.");
  const mask = new Uint8Array(rgba.length / 4);
  const height = mask.length / width;
  if (![width, cellWidth, cellHeight].every(n => Number.isInteger(n) && n > 0) ||
      width % cellWidth || height % cellHeight) throw Error("검날 보호 셀 크기 오류");
  const scale = cellHeight / 768;
  const maxThickness = Math.max(6, Math.ceil(35 * scale));
  const minLength = Math.max(6, Math.round(64 * scale));
  const gap = Math.max(1, Math.round(5 * scale));
  // 인접 열에서 같은 높이로 이어지는 얇은 단면만 채택한다. 셀 경계를 넘겨 연결하지 않는다.
  for (let top = 0; top < height; top += cellHeight) {
    for (let left = 0; left < width; left += cellWidth) {
      let previous = [];
      for (let x = left; x < left + cellWidth; x++) {
        const current = [];
        let start = -1, dark = -1, last = -1;
        for (let y = top; y <= top + cellHeight; y++) {
          const offset = (y * width + x) * 4;
          const opaque = y < top + cellHeight && rgba[offset + 3] >= 128;
          const value = opaque ? Math.min(rgba[offset], rgba[offset + 1], rgba[offset + 2]) : 255;
          if (value < bladeThreshold) {
            if (start < 0) start = y;
            if (value < lowerEdge) dark = y;
            if (value < threshold || dark < 0) last = y;
            continue;
          }
          if (start < 0 || (opaque && y - last <= gap)) continue;
          if (dark > start && dark - start < maxThickness && start > top && dark < top + cellHeight - 1) {
            const parent = previous.find(s => Math.abs(s.start - start) <= 7 && Math.abs(s.dark - dark) <= 7);
            const span = { start, dark, x, parent, length: (parent?.length ?? 0) + 1 };
            current.push(span);
            if (span.length >= minLength) {
              for (let s = span; s && !s.marked; s = s.parent) {
                for (let row = s.start; row <= s.dark; row++) mask[row * width + s.x] = 1;
                s.marked = true;
              }
            }
          }
          start = dark = last = -1;
        }
        previous = current;
      }
    }
  }
  return mask;
}
