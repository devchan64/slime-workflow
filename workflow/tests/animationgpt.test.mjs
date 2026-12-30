import test from 'node:test';
import assert from 'node:assert/strict';
import {chains,projectMotion,motionRequest} from '../../gui/animationGptMotion.mjs';
import {managementCommandIds,managementServiceIds} from '../../gui/managementIds.mjs';

test('22관절 전체를 연결하고 같은 각도에서 지면과 이동량을 고정한다',()=>{
  assert.equal(new Set(chains.flatMap(([,ids])=>ids)).size,22);
  const joints=[[[0,0,0],[0,1,1]],[[1,0,0],[1,1,1]]];
  const [start,end]=projectMotion(joints,0);
  assert.equal(start[0][1],end[0][1]);
  assert.ok(start[0][0]<end[0][0]);
  assert.ok(start[0][1]>start[1][1]);
  assert.ok(projectMotion(joints,90)[0][0][0]<projectMotion(joints,90)[0][1][0]);
});

test('웹 입력은 CLI와 같은 필드와 자료형을 사용한다',()=>{
  assert.equal(managementServiceIds.animationGpt,'animationgpt');
  assert.equal(managementCommandIds.motionExport,'motion-export');
  assert.equal(managementCommandIds.motionPreview,'motion-preview');
  assert.deepEqual(motionRequest({prompt:' Step. ',history_tag:' r1 ',seed:'0',yaw_degrees:'-90',scale:'0.8',include_face:false}),
    {prompt:'Step.',history_tag:'r1',seed:0,yaw_degrees:-90,scale:.8,include_face:false});
});
