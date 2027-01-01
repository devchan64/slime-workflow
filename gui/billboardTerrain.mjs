import { reviewWallJoins } from './billboardWall.mjs';
import { inspectContacts } from './billboardContact.mjs';

export const gapTolerance = 0.01;
const rotations = [0, 1, 2, 3];

// 엔진이 타일별로 자른 레이어의 알파 가중 면적을 같은 회전의 평지와 비교한다.
function weightedArea(model) {
  return model.layers.reduce((sum, { alpha, points }) => {
    const twiceArea = points.reduce((total, a, index) => {
      const b = points[(index + 1) % points.length];
      return total + a.x * b.y - b.x * a.y;
    }, 0);
    return sum + Math.abs(twiceArea) * alpha / 2;
  }, 0);
}

export function placementTerrain(surface, placement) {
  const { column, row } = placement;
  return { kind: surface.kind, elevations: surface.elevations, position: { column, row } };
}

function compareDirection(flat, actual, rotation) {
  const area = weightedArea(flat.model);
  const retainedPercent = area ? Math.round(10000 * weightedArea(actual.model) / area) / 100 : null;
  const distances = actual.contacts.map(p => p.distance ?? null);
  const lostPoints = [];
  distances.forEach((distance, i) => {
    const baseline = flat.contacts[i].distance;
    if (baseline != null && baseline <= gapTolerance && (distance == null || distance > gapTolerance))
      lostPoints.push(i + 1);
  });
  return { rotation, retainedPercent, distances, lostPoints };
}

export function reviewPlacements(renderer, properties, profile, points, surfaces) {
  const inspect = (rotation, terrain) => inspectContacts(renderer, properties, profile, { points, rotation, terrain });
  const flat = rotations.map(rotation => inspect(rotation));
  const placements = [];
  for (const [map, surface] of Object.entries(surfaces)) {
    for (const placement of surface.placements) {
      const terrain = placementTerrain(surface, placement);
      // 같은 맵 크기에서 고도차만 제거해도 사라지는 점은 경계 손실이다.
      let level;
      const directions = rotations.map(r => {
        const result = compareDirection(flat[r], inspect(r, terrain), r);
        let boundaryPoints = [];
        if (result.lostPoints.length) {
          level ??= { ...terrain, elevations: terrain.elevations.map(row => row.map(() => 0)) };
          const bounded = inspect(r, level);
          boundaryPoints = result.lostPoints.filter(n => {
            const distance = bounded.contacts[n - 1].distance;
            return distance == null || distance > gapTolerance;
          });
        }
        const elevationPoints = result.lostPoints.filter(n => !boundaryPoints.includes(n));
        return { ...result, boundaryPoints, elevationPoints };
      });
      placements.push({ map, ...placement, directions });
    }
  }
  const lostCount = placements.filter(p => p.directions.some(d => d.lostPoints.length)).length;
  const gapCount = placements.filter(p => p.directions.some(d => d.distances.some(v => v > gapTolerance))).length;
  const unmeasuredCount = placements.filter(p => p.directions.some(d =>
    d.retainedPercent == null || d.distances.includes(null))).length;
  const report = { placements, lostCount, gapCount, unmeasuredCount };
  if (renderer.courtyardWall && profile.textureKey === renderer.courtyardWall)
    report.wallReview = reviewWallJoins(renderer, properties, profile, surfaces);
  return report;
}
