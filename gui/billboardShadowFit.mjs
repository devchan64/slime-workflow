import { billboardShadowShapes } from "./billboardNumberInput.mjs";

// 지면 열·행을 화면 X축으로 투영한 전체 폭이다. 미지정 원본만 둥근 모서리를 보정한다.
export function projectedBillboardWidth(columns, rows, shape) {
  const referenceTileWidth = 160;
  if (shape === billboardShadowShapes.ellipse) return referenceTileWidth * Math.hypot(columns, rows) / 2;
  const cornerRadiusTiles = shape === billboardShadowShapes.rectangle ? 0 : Math.min(columns, rows) * 0.35 / 2;
  return referenceTileWidth * ((columns + rows) / 2 - cornerRadiusTiles * (2 - Math.sqrt(2)));
}

// workflow/common/billboard_shadow_fit.py와 같은 알파 경계 및 투영 기준.
export function fitBillboardShadow(image, values, version) {
  const canvas = document.createElement("canvas");
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  const context = canvas.getContext("2d");
  context.drawImage(image, 0, 0);
  const {data} = context.getImageData(0, 0, canvas.width, canvas.height);
  const counts = new Uint32Array(canvas.width);
  let left = canvas.width, right = -1, top = canvas.height, bottom = -1, total = 0, peak = 0;
  for (let y = 0; y < canvas.height; y++) {
    for (let x = 0; x < canvas.width; x++) {
      if (data[(y * canvas.width + x) * 4 + 3] <= 32) continue;
      total++;
      peak = Math.max(peak, ++counts[x]);
      left = Math.min(left, x);
      right = Math.max(right, x);
      top = Math.min(top, y);
      bottom = Math.max(bottom, y);
    }
  }
  if (!total) throw new Error("불투명한 이미지 영역이 없습니다.");
  const width = right - left + 1;
  const transparency = 1 - total / (width * (bottom - top + 1));
  const spread = total / (peak * width);
  const target = 0.95 + Math.min(0.25, transparency * spread * 0.5);
  const columns = Number(values.groundFootprintColumns), rows = Number(values.groundFootprintRows);
  const projectedWidth = projectedBillboardWidth(columns, rows, values.shadowShape);
  const scale = width * Number(values.displayHeight) / canvas.height * target / projectedWidth;
  const legacy = version !== 2;
  const limit = (value, min) => Number(Math.max(min, Math.min(4, value)).toFixed(legacy ? 2 : 6));
  return {shadowScaleX: limit(legacy ? scale * columns : scale, legacy ? 0.1 : 0.001),
    shadowScaleY: limit(legacy ? scale * rows : scale, legacy ? 0.05 : 0.001)};
}
