import { readPoseOptions } from "../../gui/dwposeInputOptions.mjs";
import test from 'node:test';
import assert from 'node:assert/strict';
import {toolHistoryLink} from '../../gui/toolHistoryLink.mjs';
test('생성기별 이력 바로가기는 생성 입력의 종류와 세션을 보존한다',()=>{
  for(const profile of ['character','expression','prop','vegetation','billboard','seamless','building','mannequin']){
    const url=new URL(toolHistoryLink(`minimax-h3-${profile}-generator`,'session-a'),'http://localhost');
    assert.equal(url.pathname,'/management/frame/minimax-h3-image-history/');
    assert.equal(url.searchParams.get('form'),profile);
    assert.equal(url.searchParams.get('session'),'session-a');
  }
  for(const service of ['minimax-h3-i2v','minimax-h3-ref2va']){
    const url=new URL(toolHistoryLink(`${service}-generator`),'http://localhost');
    assert.equal(url.searchParams.get('service'),service);
  }
  for(const service of ['sfx-dasheng-audiogen','music-heartmula']){
    const url=new URL(toolHistoryLink(service),'http://localhost');
    assert.equal(url.pathname,'/management/frame/audio-history/');
    assert.equal(url.searchParams.get('service'),service);
  }
  const generalImage=new URL(toolHistoryLink('minimax-h3-image-generator','session-a'),'http://localhost');
  assert.equal(generalImage.pathname,'/management/frame/minimax-h3-image-history/');
  assert.equal(generalImage.searchParams.get('form'),null);
  assert.equal(generalImage.searchParams.get('session'),'session-a');
  assert.equal(toolHistoryLink('building-editor'),'');
  assert.match(toolHistoryLink('prompt-translation'),/view=history/);
  assert.equal(toolHistoryLink('dwpose-generator'),'/management/frame/dwpose-history/');
  assert.equal(toolHistoryLink('kimodo-generator'),'/management/frame/kimodo-history/');
});

test('사용 종료한 레이어 분리 도구는 이력 링크를 제공하지 않는다',()=>{for(const service of ['see-through','qwen-image-layered']) assert.equal(toolHistoryLink(service+'-generator','session-a'),'')});

test('포즈 입력의 false와 누락되거나 잘못된 헤더를 구분한다', () => {
  const headers = new Headers({'X-Pose-Hands': 'false', 'X-Pose-Face': 'true'});
  assert.deepEqual(readPoseOptions(headers), {pose_include_hands: false, pose_include_face: true});
  headers.set('X-Pose-Hands', '1');
  assert.throws(() => readPoseOptions(headers), /포즈 옵션/);
  headers.delete('X-Pose-Hands');
  assert.throws(() => readPoseOptions(headers), /포즈 옵션/);
});

test('음악과 번역 이력은 세션 특수문자를 인코딩하고 미등록 도구는 제외한다', () => {
  assert.equal(toolHistoryLink('music-minimax', 'a&b'), '/management/frame/audio-history/?service=music-minimax&session=a%26b');
  assert.equal(toolHistoryLink('prompt-translation', 'a&b'), '/management/frame/prompt-translation/?view=history&session=a%26b');
  assert.equal(toolHistoryLink('constructor'), '');
});
