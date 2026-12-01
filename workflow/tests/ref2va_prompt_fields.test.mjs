import test from 'node:test';
import assert from 'node:assert/strict';
import {combineRef2vaPrompt,splitRef2vaPrompt} from '../../gui/ref2vaPromptFields.mjs';
import {ref2vaFinalPrompt} from '../../gui/ref2vaMotionTrigger.mjs';

test('공식 순서로 작성하고 필드를 복원한다',()=>{
 const fields={subject_definitions:'<Video 1> is the source.',summary:'[video editing] Edit <Video 1>.',retention_analysis:'<Video 1>: partially_preserved - motion.',detailed_description:'[Shot 1] The character moves.',overall_soundscape:'Footsteps.',non_diegetic_music:'N/A'};
 const prompt=combineRef2vaPrompt(fields);
 assert.deepEqual(splitRef2vaPrompt(prompt),{...fields,raw:false});
 assert.equal(ref2vaFinalPrompt(prompt,true).split('bunny_crisp_motion').length,2);
});

test('자유 형식 이력은 보존하고 선택 필드는 자동으로 만들지 않는다',()=>{
 const legacy='[Image 1] matches the character.\nEdit the video.';
 const fields=splitRef2vaPrompt(legacy);
 assert.equal(combineRef2vaPrompt(fields),legacy);
 assert.equal(combineRef2vaPrompt({...fields,non_diegetic_music:'N/A'}),'detailed_description:\n'+legacy+'\n\nnon_diegetic_music:\nN/A');
 assert.equal(combineRef2vaPrompt({detailed_description:'Move.'}),'detailed_description:\nMove.');
});
