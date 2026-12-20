import {test} from 'node:test';
import assert from 'node:assert/strict';
import {measureMotionBounds,fitWalkingMotion} from '../../gui/spriteMotionFit.mjs';

test('실루엣은 희미한 외곽을 제외하고 밑창의 아래쪽 경계를 사용한다',()=>{
  const currentFrameRows=[{width:1,height:4,anchorY:2.5}];
  assert.deepEqual(measureMotionBounds(currentFrameRows,()=>[0,0,0,90,0,0,0,91,0,0,0,255,0,0,0,0]),[{height:2,foot:0.5}]);
  assert.throws(()=>measureMotionBounds(currentFrameRows,()=>[]),/비어/);
});

test('평균 높이와 발 위치를 맞추고 프레임 간 앵커 차이를 유지한다',()=>{
  const currentWalkingRows=[{anchorY:99,height:110},{anchorY:101,height:110}];
  const currentIdleBounds=[{height:100,foot:2}];
  const currentWalkingBounds=[{height:98,foot:3},{height:102,foot:5}];
  const currentFitPlan=fitWalkingMotion(currentIdleBounds,currentWalkingBounds,98,90,84,currentWalkingRows);
  assert.equal(currentFitPlan.height,98);
  assert.equal(currentFitPlan.headY,3);
  assert.deepEqual(currentFitPlan.rows.map(currentFrameRow=>currentFrameRow.anchorY),[101,103]);
  assert.equal(currentWalkingRows[0].anchorY,99);
  assert.throws(()=>fitWalkingMotion(currentIdleBounds,currentWalkingBounds,120,90,84,currentWalkingRows),/크롭/);
});
