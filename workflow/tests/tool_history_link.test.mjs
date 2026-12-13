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
  assert.match(toolHistoryLink('qwen-image-layered-generator'),/view=history/);
  assert.equal(toolHistoryLink('dwpose-generator'),'/management/frame/dwpose-history/');
  assert.equal(toolHistoryLink('kimodo-generator'),'/management/frame/kimodo-history/');
});
