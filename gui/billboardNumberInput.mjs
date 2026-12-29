export const billboardField = Object.freeze({
  anchorX: "anchorX",
  anchorY: "anchorY",
  displayHeight: "displayHeight",
  billboardPlacementAnchor: "billboardPlacementAnchor",
  groundFootprintColumns: "groundFootprintColumns",
  groundFootprintRows: "groundFootprintRows",
  shadowShape: "shadowShape",
  shadowOffsetColumn: "shadowOffsetColumn",
  shadowOffsetRow: "shadowOffsetRow",
  shadowScaleX: "shadowScaleX",
  shadowScaleY: "shadowScaleY",
  shadowGradientStart: "shadowGradientStart",
  shadowLengthRatio: "shadowLengthRatio",
  shadowOpacity: "shadowOpacity",
  billboardBlocksMovement: "billboardBlocksMovement",
});

export const billboardShadowShapes = Object.freeze({ellipse: "circle", rectangle: "rectangle"});
export const billboardShapeLabels = Object.freeze({
  [billboardShadowShapes.ellipse]: "타원형",
  [billboardShadowShapes.rectangle]: "사각형",
});

export const footprintFields = Object.freeze([billboardField.groundFootprintColumns, billboardField.groundFootprintRows]);
export const offsetFields = Object.freeze([billboardField.shadowOffsetColumn, billboardField.shadowOffsetRow]);
export const scaleFields = Object.freeze([billboardField.shadowScaleX, billboardField.shadowScaleY]);
export const anchorFields = Object.freeze([billboardField.anchorX, billboardField.anchorY]);
export const gradientFields = Object.freeze([billboardField.shadowGradientStart, billboardField.shadowLengthRatio, billboardField.shadowOpacity]);

const tileAnchorModes = new Set(["tile-intersection", "tile-bottom-center"]);
const BILLBOARD_PREFIX = "billboard";

export function isTileAnchorMode(mode) {
  return tileAnchorModes.has(mode);
}

export function isNumericBillboardField(key) {
  return key !== billboardField.shadowShape && !key.startsWith(BILLBOARD_PREFIX);
}

export function shadowScaleMinimum(key, version) {
  if (version === 2) return 0.001;
  return key === billboardField.shadowScaleY ? 0.05 : 0.1;
}

export function billboardNumberInput(key, {tileAnchor, shadowVersion} = {}) {
  if (key === billboardField.shadowGradientStart) return {min: 0, max: 1.5, step: "any"};
  if (key === billboardField.shadowLengthRatio || key === billboardField.shadowOpacity) return {min: 0, max: 1, step: "any"};
  if (footprintFields.includes(key)) {
    return {min: 1, max: 8, step: 1};
  }
  if (key === billboardField.displayHeight) return {min: 0.005, max: 1024, step: "any"};
  if (offsetFields.includes(key)) {
    return {min: -4, max: 4, step: "any"};
  }
  if (anchorFields.includes(key)) {
    return {min: tileAnchor ? -16 : 0, max: tileAnchor ? 16 : 1, step: "any"};
  }
  if (scaleFields.includes(key)) {
    return {min: shadowScaleMinimum(key, shadowVersion), max: 4, step: "any"};
  }
  return {step: "any"};
}

// 미등록 속성도 기존 숫자 변환을 거친다. 미리보기에서는 빈 칸을 0으로 표시하지 않는다.
export function billboardEditValue(key, raw, {preview = false} = {}) {
  if (key === billboardField.shadowShape || key === billboardField.billboardBlocksMovement || key === billboardField.billboardPlacementAnchor) return raw;
  if (preview && raw === '') return NaN;
  return Number(raw);
}
