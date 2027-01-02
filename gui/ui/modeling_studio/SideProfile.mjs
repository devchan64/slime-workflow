import calibration from '../../../workflow/domains/modeling_studio/side_profile.json' with { type: 'json' };
import { Vector3 } from 'three';

// 가람 main 전신 측면의 정수리~발바닥 702px와 GLB 월드 높이를 대응시킨다.
// 전체 행의 실루엣 중앙값으로 모델의 Z=0 위치를 구했다.
export const { bodyFit, headFit, guide, heights, crop, ranges, defaults: profileDefaults } = calibration;
const [pivotX, pivotY] = calibration.pivot;

// MCP 검수 링크에 명시된 시점만 열고 다른 검수본으로 설정을 넘기지 않는다.
export function readProfileLink(search, reviewId) {
  const query = new URLSearchParams(search);
  if (!reviewId || query.get(calibration.query) !== reviewId) return null;
  const settings = { ...profileDefaults };
  for (const [key, [low, high]] of Object.entries(ranges)) {
    if (!query.has(key)) continue;
    const value = Number(query.get(key));
    if (!Number.isInteger(value) || value < low || value > high) return null;
    settings[key] = value;
  }
  return settings;
}
export const profileAxis = [-1, 0, 0];
export const profileTarget = [0, 1.55, 0.01];
const transformAttribute = 'transform';
const exactSideCosine = 0.99999;
const facingDeadZone = 0.02;

// 회전 중심 높이에 원화를 고정하고, 정면을 통과할 때 직전 방향을 유지해 좌우 깜빡임을 막는다.
export function projectProfile(layer, camera, width, height, target = new Vector3()) {
  if (!layer) return;
  const axis = camera.getWorldDirection(new Vector3());
  const aligned = Math.abs(axis.x) > exactSideCosine;
  layer.dataset.referenceOnly = String(!aligned);
  if (Math.abs(axis.x) > facingDeadZone) layer.dataset.facing = String(Math.sign(axis.x));
  const facing = Number(layer.dataset.facing) || 1;
  const anchor = new Vector3(0, target.y, 0).project(camera);
  const scale = bodyFit.metresPerPixel * camera.zoom * height / (camera.top - camera.bottom);
  const anchorRow = bodyFit.top + (bodyFit.height - target.y) / bodyFit.metresPerPixel;
  const left = (1 + anchor.x) * width / 2 - facing * scale * bodyFit.originX;
  const top = (1 - anchor.y) * height / 2 - scale * anchorRow;
  layer.setAttribute(transformAttribute, `translate(${left} ${top}) scale(${facing * scale} ${scale})`);
}

export function headTransform(settings) {
  const x = headFit.left + settings.horizontal / (1000 * bodyFit.metresPerPixel);
  const y = headFit.top - settings.vertical / (1000 * bodyFit.metresPerPixel);
  const scale = settings.scale / 100;
  return `translate(${x} ${y}) scale(${headFit.scale}) translate(${pivotX} ${pivotY}) scale(${scale}) translate(${-pivotX} ${-pivotY})`;
}
