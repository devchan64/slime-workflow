import test from 'node:test';
import assert from 'node:assert/strict';
import {toolHistoryLink} from '../../gui/toolHistoryLink.mjs';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

test('Qwen 이력 열기, 입력폼 복귀와 저장 입력 복원은 같은 세션을 유지한다',()=>{
  const layeredSource=readFileSync(new URL('../../gui/LayeredPage.jsx',import.meta.url),'utf8');
  const layeredHelpers=layeredSource.slice(layeredSource.indexOf('const layeredToolId='),layeredSource.indexOf('function downloadLayerPng'));
  const inputHref=vm.runInNewContext(layeredHelpers+'\nlayeredInputHref',{URLSearchParams});
  const layeredToolId='qwen-image-layered-generator';
  const currentSessionId='session+숫자&문자';
  const restoreJobId='2026-12-15_09-30-00-1234abcd';
  const baseUrl='http://localhost';
  const historyUrl=new URL(toolHistoryLink(layeredToolId,currentSessionId),baseUrl);
  const inputUrl=new URL(inputHref(historyUrl.searchParams.get('session')),baseUrl);
  const restoreUrl=new URL(inputHref(historyUrl.searchParams.get('session'),restoreJobId),baseUrl);
  assert.equal(historyUrl.searchParams.get('view'),'history');
  assert.equal(inputUrl.searchParams.get('session'),currentSessionId);
  assert.equal(inputUrl.searchParams.has('view'),false);
  assert.equal(restoreUrl.searchParams.get('session'),currentSessionId);
  assert.equal(restoreUrl.searchParams.get('restore'),restoreJobId);
  assert.equal(inputHref(null),historyUrl.pathname);
});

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

test('See-through 생성 이력은 독립 페이지에서 같은 세션을 연다',()=>{
  const link=new URL(toolHistoryLink('see-through-generator','a+b'),'http://localhost');
  assert.equal(link.pathname,'/management/frame/see-through-generator/');
  assert.equal(link.searchParams.get('view'),'history');
  assert.equal(link.searchParams.get('session'),'a+b');
});
