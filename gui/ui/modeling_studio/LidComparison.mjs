export const sourceReview = 'replay-eyeSpacing-r27.86';
export const stage = 'lidBalance';
export const strengths = [0.25, 0.5, 0.75, 1];
const centers = [150, 264, 214, 333, 80, 194];
const slots = [0, 0, 1, 1, 7, 7];
export const labels = ['정면 왼쪽', '정면 오른쪽', '사선 1 왼쪽', '사선 1 오른쪽', '사선 7 왼쪽', '사선 7 오른쪽'];
export const percent = value => (value * 100).toFixed(3) + '%';
const ratio = value => Number.isFinite(value) && value >= 0 && value <= 1;
export const average = values => values.reduce((sum, value) => sum + value, 0) / values.length;

export function verifiedRows(result, requireComparison = false) {
  if (result?.stage !== stage || result.registered !== false ||
      !Array.isArray(result.candidates) || result.candidates.length !== strengths.length ||
      !result.candidates.every((row, index) =>
        row?.eyeStrength === strengths[index] && row.stages?.[0]?.reviewId === sourceReview &&
        row.blinkCheck?.poses === 13 && typeof row.silhouettePassed === 'boolean' &&
        ratio(row.meanIoU) && Array.isArray(row.iou) && row.iou.length === 8 && row.iou.every(ratio) &&
        Array.isArray(row.openings) && row.openings.length === slots.length &&
        row.openings.every((eye, i) => eye?.slot === slots[i] && eye.centerX === centers[i] &&
          [eye.iou, eye.cornerIoU, eye.noLashesIoU].every(ratio)))) {
    throw new Error('눈꺼풀 비교 응답이 불완전합니다. 게이트웨이 버전과 검수 자료를 확인하세요.');
  }
  if (requireComparison) result.candidates.forEach(row => regressionDetails(row.comparison));
  return result.candidates;
}

export const comparisonReviewId = 'replay-lidFit-r27.87';
const baselineHash = '59a15a7a017c8eb0d368a461c0883dfe6b5efbee8520110a5d6e0adeaa264ed5';
const regions = Object.freeze({central: '미간 중앙', outer: '미간 바깥', skin: '눈두덩'});
const metrics = Object.freeze({
  iou: ['안구 노출', percent],
  cornerIoU: ['눈구석', percent],
  depthMm: ['깊이 오차', value => value.toFixed(5) + ' mm'],
  slopeMmPerPx: ['경사 오차', value => value.toFixed(5) + ' mm/px'],
});

export function regressionDetails(comparison) {
  if (comparison?.baselineHash !== baselineHash || !Array.isArray(comparison.regressions)) {
    throw new Error('r27.87 비교 기준과 검사 기록을 확인하세요.');
  }
  return comparison.regressions.map(({metric, crop, region, sample, before, after}) => {
    const position = comparison.measurements?.[region]?.[sample];
    const surface = Object.hasOwn(regions, region) && position;
    const location = surface
      ? regions[region] + ' · 시점 ' + position.slot + (position.side ? ' · X ' + position.side : '')
      : labels[crop];
    if (!location || !Object.hasOwn(metrics, metric) || !Number.isFinite(before) || !Number.isFinite(after)) {
      throw new Error('퇴행 검사 위치와 측정값을 확인하세요.');
    }
    const [name, format] = metrics[metric];
    return {location, name, before: format(before), after: format(after)};
  });
}
