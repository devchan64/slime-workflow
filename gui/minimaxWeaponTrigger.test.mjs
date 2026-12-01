import test from 'node:test';
import assert from 'node:assert/strict';
import {weaponTriggerPrompt} from './minimaxWeaponTrigger.mjs';
test('only the first-line weapon trigger may contain bunny', () => {
  assert.deepEqual(weaponTriggerPrompt('Scene',true),{prompt:'BUNNY\n\nScene',invalid:false});
  assert.equal(weaponTriggerPrompt('BUNNY\n\nScene',true).invalid,false);
  for (const p of ['BUNNY. Scene','Scene bunny','BUNNY\nscene BUNNY','버니가 등장','bunnyman']) assert.equal(weaponTriggerPrompt(p,true).invalid,true);
  assert.equal(weaponTriggerPrompt('BUNNY\nScene',false).invalid,true);
});
