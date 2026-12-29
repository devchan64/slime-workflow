import {test} from 'node:test';
import assert from 'node:assert/strict';
import {generationResumeCommand} from '../../gui/generationResumeCommand.mjs';

test('서비스가 검토 지문을 받는 게이트웨이 명령으로 재개한다', () => {
  for (const service of ['kimodo','dwpose','minimax-h3-image','minimax-h3-i2v','minimax-h3-ref2va'])
    assert.equal(generationResumeCommand(service), 'resume-reviewed', service);
  for (const service of ['music-minimax', 'sfx-dasheng-audiogen', 'prompt-translation'])
    assert.equal(generationResumeCommand(service), 'resume', service);
  for(const service of ['music-unregistered','qwen-image-layered','see-through']) assert.equal(generationResumeCommand(service),null);
  assert.equal(generationResumeCommand('unknown'), null);
});
