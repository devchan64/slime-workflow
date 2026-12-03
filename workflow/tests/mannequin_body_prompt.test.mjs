import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mannequinBodyCommon,mannequinBodyOptions,composeMannequinBodyPrompt} from '../../gui/mannequinBodyPrompt.mjs';

test('관절 신체 문구는 공통과 선택한 옵션을 한 번씩 결합한다',()=>{
  for(const option of Object.values(mannequinBodyOptions)){
    assert.equal(composeMannequinBodyPrompt(`  ${option}\n`), `${mannequinBodyCommon} ${option}`);
  }
  assert.equal(composeMannequinBodyPrompt('  '),mannequinBodyCommon);
  assert.match(mannequinBodyOptions.neutral,/Preserve/);
  assert.match(mannequinBodyOptions.female,/feminine/);
  assert.match(mannequinBodyOptions.male,/masculine/);
});
