export const zoomSteps = Object.freeze([0.125, 0.25, 0.5, 1, 2, 4, 8, 16]);
export const zoomAction = Object.freeze({ in: "in", out: "out" });

// 화면 맞춤은 0으로 저장한다. 확대·축소는 실제 표시 배율을 기준으로 하며 한계에서는 변경하지 않는다.
export function nextPaletteZoom(value, scale) {
  if (value === zoomAction.in) return zoomSteps.find((step) => step > scale);
  if (value === zoomAction.out) return zoomSteps.findLast((step) => step < scale);
  return Number(value);
}
