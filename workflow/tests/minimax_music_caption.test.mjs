import test from 'node:test';
import assert from 'node:assert/strict';
import {formatCaption,parseCaption,insertSection,sectionTags,tagError} from '../../gui/minimaxMusicCaption.mjs';

test('세 영역과 줄바꿈을 그대로 복원하고 자유 입력은 분리하지 않는다',()=>{
  const parts={global:'A',vocal:'B',arrangement:'C\nD'};
  assert.equal(formatCaption(parts),'Global Metadata:\nA\n\nVocal Details:\nB\n\nArrangement:\nC\nD');
  assert.deepEqual(parseCaption(formatCaption(parts)),parts);
  assert.equal(parseCaption('Global Metadata: A. Vocal Details: B.'),null);
  assert.equal(parseCaption('free text'),null);
});
test('태그는 주변 텍스트를 보존하고 다음 줄에 커서를 둔다',()=>{
  assert.equal(sectionTags.length,9);
  for(const tag of sectionTags){
    for(const [text,position] of [['AB',1],['A\nB',1],['A\nB',2]]){
      const result=insertSection(text,position,tag);
      assert.equal(result.text,'A\n['+tag+']\nB');
      assert.equal(result.text[result.cursor],'B');
      assert.equal(tagError(result.text),'');
    }
  }
  const first=insertSection('',0,'Verse');
  assert.equal(insertSection(first.text,first.cursor,'Verse').text,'[Verse]\n[Verse]\n');
});
test('태그와 가사가 같은 줄이면 행 번호를 안내한다',()=>{
  assert.match(tagError('[Intro]\n[verse] text'),/^2행/);
  assert.match(tagError('[Chorus][Bridge]'),/^1행/);
  assert.equal(tagError(''),'');
});
