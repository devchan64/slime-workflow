import { DoubleSide, Plane } from 'three';
import { eyeBones } from './GazeAnchor.mjs';

export const sectionModes = Object.freeze({ full: 0, positive: 1, negative: -1 });
export const sectionChoices = [
  [sectionModes.full, '전체'],
  [sectionModes.positive, '+X만'],
  [sectionModes.negative, '−X만'],
];
export const fullSection = Object.freeze({ side: sectionModes.full, mm: 0 });
export const sectionLimit = 150;
const mmPerMeter = 1000;

// 카메라 방향이 바뀌어도 남기는 쪽은 모델의 월드 X 좌표로 결정한다.
export function sectionPlane({ side, mm } = fullSection) {
  if (Math.abs(side) !== 1 || !Number.isFinite(mm)) return null;
  return new Plane().setComponents(side, 0, 0, -side * mm / mmPerMeter);
}

export function sectionEyes(parts) {
  return parts.filter(({ name, center }) =>
    Object.values(eyeBones).includes(name) && Number.isFinite(center?.[0]) &&
    Math.abs(center[0]) <= sectionLimit / mmPerMeter,
  ).map(({ name, center }) => ({
    name, center, mm: center[0] * mmPerMeter, side: Math.sign(center[0]),
  })).filter(({ side }) => side !== 0);
}

// 복제된 검수 재질만 받는다. 평면 이동 중에는 셰이더를 다시 컴파일하지 않는다.
export function sectionMaterials(materials) {
  const entries = materials.map((material) => ({
    material, side: material.side, planes: material.clippingPlanes,
  }));
  let active = false;
  const plane = new Plane();
  const planes = [plane];
  return (section) => {
    const next = sectionPlane(section);
    if (next) plane.copy(next);
    if (active === Boolean(next)) return;
    active = Boolean(next);
    for (const entry of entries) {
      entry.material.side = active ? DoubleSide : entry.side;
      entry.material.clippingPlanes = active ? planes : entry.planes;
      entry.material.needsUpdate = true;
    }
  };
}

export function visibleHit(hits, section) {
  const plane = sectionPlane(section);
  return hits.find(({ object, point }) =>
    object.visible && (!plane || !object.material || plane.distanceToPoint(point) >= 0),
  );
}
