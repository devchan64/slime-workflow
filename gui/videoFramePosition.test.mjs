import {test} from 'node:test';
import assert from 'node:assert/strict';
import {videoFramePosition} from './videoFramePosition.mjs';

test('frame position uses zero-based frames and clamps the end',()=>{
  assert.equal(videoFramePosition(0,124,24),0);
  assert.equal(videoFramePosition(58/24,124,24),58);
  assert.equal(videoFramePosition(124/24,124,24),123);
  assert.equal(videoFramePosition(1,undefined,24),null);
  assert.equal(videoFramePosition(1,124,0),null);
});
