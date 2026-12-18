export function billboardNumberInput(key, {tileAnchor, shadowVersion} = {}) {
  if (key === "shadowGradientStart") return {min: 0, max: 1.5, step: "any"};
  if (key === "shadowLengthRatio" || key === "shadowOpacity") return {min: 0, max: 1, step: "any"};
  if (key === "groundFootprintColumns" || key === "groundFootprintRows") {
    return {min: 1, max: 8, step: 1};
  }
  if (key === "displayHeight") return {min: 0.005, max: 1024, step: "any"};
  if (key === "shadowOffsetColumn" || key === "shadowOffsetRow") {
    return {min: -4, max: 4, step: "any"};
  }
  if (key === "anchorX" || key === "anchorY") {
    return {min: tileAnchor ? -16 : 0, max: tileAnchor ? 16 : 1, step: "any"};
  }
  if (key === "shadowScaleX" || key === "shadowScaleY") {
    const legacyMinimum = key === "shadowScaleY" ? 0.05 : 0.1;
    return {min: shadowVersion === 2 ? 0.001 : legacyMinimum, max: 4, step: "any"};
  }
  return {step: "any"};
}
