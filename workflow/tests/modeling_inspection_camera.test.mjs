import test from 'node:test';
import assert from 'node:assert/strict';
import { inspectionViews, rotateInspectionCamera } from '../../gui/ui/modeling_studio/InspectionCamera.mjs';

test('전신과 부위 검수에 서로 다른 42방향을 제공한다', () => {
  const axes = inspectionViews.flatMap(({ directions }) => directions.map(({ axis }) => axis));
  assert.equal(new Set(axes.map((axis) => axis.map((v) => Math.round(v * 1e5)).join())).size, 42);
  assert.ok(axes.every((axis) => Math.abs(Math.hypot(...axis) - 1) < 1e-8));
  assert.deepEqual(axes[0], [0, 0, 1]);
  assert.ok(axes[2][0] > .99 && axes[6][0] < -.99);
  assert.ok(axes.at(-1)[1] < -.99);
});

test('시점 전환은 부위 확대의 중심과 배율을 보존한다', () => {
  const target = [0.44, .85, -.02];
  const next = inspectionViews[2].directions[5].axis;
  const calls = [];
  const renderer = {
    readStudioCamera: () => [[0, 0, 1], target, 7],
    setStudioCamera: (...args) => calls.push(args),
  };
  rotateInspectionCamera(null, next);
  rotateInspectionCamera(renderer, next);
  assert.deepEqual(calls, [[next, target, 7]]);
});
