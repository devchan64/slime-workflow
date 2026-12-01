import test from 'node:test';
import assert from 'node:assert/strict';
import {combineMinimaxPrompt,splitMinimaxPrompt} from '../../gui/minimaxPromptFields.mjs';

test('입력 항목을 공식 필드로 결합하고 다시 복원한다',()=>{
  const fields={scene:'[Shot 1] One slash.',sound:'Footsteps.',music:'N/A',trigger:true};
  const prompt=combineMinimaxPrompt(fields);
  assert.equal(prompt,'BUNNY\n\nintegrated_multimodal_description: [Shot 1] One slash.\n\noverall_soundscape: Footsteps.\n\nnon_diegetic_music: N/A');
  assert.deepEqual(splitMinimaxPrompt(prompt),{...fields,raw:false});
});

test('기존 자유 형식과 트리거를 보존하고 선택 항목은 생략한다',()=>{
  const prompt='BUNNY\n\nA swordsman slashes once.';
  const restored=splitMinimaxPrompt(prompt);
  assert.equal(combineMinimaxPrompt(restored),prompt);
  assert.equal(combineMinimaxPrompt({...restored,music:'N/A'}),'BUNNY\n\nintegrated_multimodal_description: A swordsman slashes once.\n\nnon_diegetic_music: N/A');
});

test('프레임 안내는 모드와 마지막 프레임 시각에 맞고 복원 후 중복되지 않는다',async()=>{
  const {addMinimaxFrameAlignment:add}=await import('../../gui/minimaxPromptFields.mjs');
  const text='BUNNY\n\nintegrated_multimodal_description: [Shot 1] One slash.';
  const fl=add(text,'first_last',124);
  assert.match(fl,/^BUNNY\n\nHow.*Picture 1.*0\.00.*Picture 2.*5\.13/);
  assert.equal(add(combineMinimaxPrompt(splitMinimaxPrompt(fl)),'first_last',124),fl);
  assert.match(add(text,'first',124),/first frame at 0\.00/);
  assert.match(add(text,'last',124),/final frame at 5\.13/);
  assert.equal(add(text,'text',124),text);
  assert.match(add(fl,'first_last',141),/5\.83 seconds/);
});
