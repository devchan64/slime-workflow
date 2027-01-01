import { renderBillboard } from './billboardRender.mjs';
import { offsetFields, scaleFields } from './billboardNumberInput.mjs';

export const contactReasons = Object.freeze({
  empty: 'empty', split: 'split', invisible: 'invisible', clipped: 'clipped',
});
export const surfaceKinds = Object.freeze({ town: 'town', field: 'field' });
export const contactAlphaThreshold = 32;
const origin = { x: 0, y: 0 };
const epsilon = 1e-7;

// 원본 픽셀 중심을 사용한다. 분리된 받침 사이의 투명한 평균점은 채택하지 않는다.
export function contactProfile(alpha, width, height) {
  let left = width, right = 0;
  const halves = [[], []];
  for (let x = 0; x < width; x++) {
    for (let y = height - 1; y >= 0; y--) {
      if (alpha[y * width + x] <= contactAlphaThreshold) continue;
      left = Math.min(left, x);
      right = Math.max(right, x + 1);
      halves[Number(x >= Math.floor(width / 2))].push({ x, y });
      break;
    }
  }
  const points = halves.map(columns => {
    if (!columns.length) return { reason: contactReasons.empty };
    const y = Math.max(...columns.map(p => p.y));
    const base = columns.filter(p => p.y === y);
    const x = base.reduce((sum, p) => sum + p.x, 0) / base.length + .5;
    if (alpha[y * width + Math.floor(x)] <= contactAlphaThreshold) return { reason: contactReasons.split };
    return { x, y: y + .5 };
  });
  return { width, height, left, right, points };
}

// 엔진의 볼록 다각형(지형에 잘린 조각 포함)에 대한 최근접점과 내부 여부.
function nearestEdge(point, polygon) {
  let positive = false, negative = false, nearest = null;
  for (const [index, a] of polygon.entries()) {
    const b = polygon[(index + 1) % polygon.length];
    const dx = b.x - a.x, dy = b.y - a.y;
    const lengthSquared = dx * dx + dy * dy;
    if (!lengthSquared) continue;
    const u = point.x - a.x, v = point.y - a.y;
    const cross = u * dy - v * dx;
    positive ||= cross > epsilon;
    negative ||= cross < -epsilon;
    const t = Math.max(0, Math.min(1, (u * dx + v * dy) / lengthSquared));
    const x = a.x + t * dx, y = a.y + t * dy;
    const gap = Math.hypot(point.x - x, point.y - y);
    if (!nearest || gap < nearest.gap) nearest = { x, y, gap };
  }
  if (!nearest) return null;
  return positive && negative ? nearest : { ...point, gap: 0 };
}

export function measureContact(point, layers) {
  let nearest = null, opacity = 0;
  for (const layer of layers) {
    const edge = nearestEdge(point, layer.points);
    if (!edge) continue;
    if (!nearest || edge.gap < nearest.gap) nearest = edge;
    if (edge.gap <= epsilon) opacity += (1 - opacity) * layer.alpha;
  }
  return { ...point, opacity, distance: nearest?.gap ?? null, nearest };
}

export function inspectContacts(renderer, properties, profile, settings = {}) {
  const { rotation = 0, terrain, points = profile.points } = settings;
  const options = { ...renderer.resolveMapRenderOptions(), rotation };
  if (terrain) {
    options.reviewPosition = terrain.position;
    options.shadowSurface = {
      columns: terrain.elevations[0].length, rows: terrain.elevations.length,
      elevations: terrain.elevations, renderKind: terrain.kind,
    };
  }
  const model = renderBillboard(renderer, properties, profile, origin, options);
  const scale = model.height / profile.height;
  const contacts = points.map(p => {
    if (p.reason) return p;
    const point = { x: model.left + (model.flipX ? profile.width - p.x : p.x) * scale, y: model.top + p.y * scale };
    const result = measureContact(point, model.layers);
    if (result.distance === null) {
      result.reason = terrain && properties.shadowOpacity !== 0 ? contactReasons.clipped : contactReasons.invisible;
    }
    return { ...result, pixelX: p.x, pixelY: p.y };
  });
  const left = model.flipX ? profile.width - profile.right : profile.left;
  const right = model.flipX ? profile.width - profile.left : profile.right;
  const leftOverflow = model.shadow ? Math.max(0, model.left + left * scale - model.shadow.left) : 0;
  const rightOverflow = model.shadow ? Math.max(0, model.shadow.right - model.left - right * scale) : 0;
  return { model, contacts, leftOverflow, rightOverflow };
}

// 사용자가 확인한 지점만 최적화한다. 다른 받침이 떨어지거나 돌출이 커지면 제외한다.
export function proposeContactFit(renderer, values, profile, settings) {
  if (!settings.points?.length || settings.terrain || settings.rotation || values.shadowSizeVersion !== 2) return null;
  const initial = inspectContacts(renderer, values, profile, settings);
  if (!initial.model.shadow || initial.contacts.some(p => p.distance == null)) return null;
  const fields = [...offsetFields, ...scaleFields];
  const original = Object.fromEntries(fields.map(key => [key, values[key] ?? (scaleFields.includes(key) ? 1 : 0)]));
  function cost(review, patch) {
    const movement = fields.reduce((sum, key) => sum + Math.abs(original[key] - patch[key]), 0);
    return review.contacts.reduce((sum, p) => sum + p.distance + 4 * Math.max(0, .1 - p.opacity), 0)
      + review.leftOverflow + review.rightOverflow + movement;
  }
  let best = { patch: original, score: cost(initial, original) };
  for (const step of [.2, .1, .05, .02, .01]) {
    for (const key of fields) {
      const base = best.patch;
      for (const sign of [-1, 1]) {
        const value = Number((base[key] + sign * step).toFixed(2));
        if (value > 4 || value < (scaleFields.includes(key) ? .001 : -4)) continue;
        const patch = { ...base, [key]: value };
        const review = inspectContacts(renderer, { ...values, ...patch }, profile, settings);
        if (!review.model.shadow || review.leftOverflow > initial.leftOverflow + epsilon ||
            review.rightOverflow > initial.rightOverflow + epsilon ||
            review.contacts.some((p, i) => p.distance > initial.contacts[i].distance + epsilon ||
              p.opacity + epsilon < Math.min(.1, initial.contacts[i].opacity))) continue;
        const score = cost(review, patch);
        if (score < best.score - epsilon) best = { patch, score };
      }
    }
  }
  return best.patch === original ? null : best.patch;
}
