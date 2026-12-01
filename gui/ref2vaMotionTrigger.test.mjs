import test from 'node:test';
import assert from 'node:assert/strict';
import {ref2vaFinalPrompt} from './ref2vaMotionTrigger.mjs';
test('optional trigger is added once to the final prompt', () => {
  assert.equal(ref2vaFinalPrompt(' Move. ', false), 'Move.');
  assert.equal(ref2vaFinalPrompt(' Move. ', true), 'Move.\n\nbunny_crisp_motion');
  assert.equal(ref2vaFinalPrompt('Move. bunny_crisp_motion', true), 'Move. bunny_crisp_motion');
  assert.equal(ref2vaFinalPrompt('', true), '');
});
