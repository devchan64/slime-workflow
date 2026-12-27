import {managementCommandIds} from '../../gui/managementIds.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {hasCompletedVideoPreview, usesAttemptThumbnail, validAttemptSummary, validGeneratorHistoryPage} from '../../gui/generatorHistoryPage.mjs';

test('이력 페이지의 경계, 다음 위치, 중복과 스냅샷을 확인한다',()=>{
  const snapshot='a'.repeat(64), row=id=>({id,recorded_status:'completed'});
  const page={records:[row('one'),row('two')],total:3,offset:0,next_offset:2,snapshot};
  assert.equal(validGeneratorHistoryPage(page,0,2),true);
  assert.equal(validGeneratorHistoryPage({...page,next_offset:3},0,2),false);
  assert.equal(validGeneratorHistoryPage({...page,next_offset:null},0,2),false);
  assert.equal(validGeneratorHistoryPage({...page,records:[row('one')],next_offset:1},0,2),false);
  assert.equal(validGeneratorHistoryPage({...page,records:[row('one'),row('one')]},0,2),false);
  assert.equal(validGeneratorHistoryPage({...page,total:1},0,2),false);
  assert.equal(validGeneratorHistoryPage(page,0,1),false);
  assert.equal(validGeneratorHistoryPage(page,0,2,'b'.repeat(64)),false);
  assert.equal(validGeneratorHistoryPage({records:[row('three')],total:3,offset:2,next_offset:null,snapshot},2,2,snapshot),true);
  assert.equal(validGeneratorHistoryPage({records:[],total:0,offset:0,next_offset:null,snapshot},0,2),true);
  assert.equal(validGeneratorHistoryPage({records:[],total:1,offset:0,next_offset:0,snapshot},0,2),false);
});

import {withJobStatus} from '../../gui/generatorHistoryPage.mjs';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {validateGenerationControlResponse} from '../../gui/generationControlResponse.mjs';

test('재개 접수된 카드만 대기 상태로 바꾸고 이후 실행과 완료를 반영한다',async()=>{
  const source=readFileSync(new URL('../../gui/GeneratorJobControls.jsx',import.meta.url),'utf8');
  const start=source.indexOf('  async function confirm()');
  const method=source.slice(start,source.indexOf('  return <section',start));
  const other={id:'other',recorded_status:'failed'};
  const original={records:[other,{id:'job',recorded_status:'failed'}],offset:10,total:12,snapshot:'a'.repeat(64)};
  let page=original,refreshes=0;
  const context=vm.createContext({managementCommandIds,service:'minimax-h3-i2v',id:'job',resumeCommand:'resume',
    review:{command:'resume',payload:{id:'job'}},setReview(){},setNotice(){},validateGenerationControlResponse,
    requestErrorMessage:error=>error.message,refresh(){refreshes++;},
    onResumeAccepted:status=>{page=withJobStatus(page,'job',status);},
    managementCommand:async()=>({id:'other',status:'queued'})});
  vm.runInContext(method,context);
  await assert.rejects(context.confirm(),/접수/);
  assert.equal(page,original);
  context.managementCommand=async()=>({id:'job',status:'queued'});
  await context.confirm();
  assert.equal(refreshes,2);
  assert.equal(page.records[1].recorded_status,'queued');
  for(const status of ['running','completed']){
    page=withJobStatus(page,'job',status);
    assert.equal(page.records[1].recorded_status,status);
    assert.equal(page.records[0],other);
    assert.equal(page.snapshot,original.snapshot);
    assert.equal(page.offset,10);
    assert.equal(withJobStatus(page,'job',status),page);
    assert.equal(withJobStatus(page,'missing','failed'),page);
  }
});

test('시도별 썸네일이 있어도 완료된 영상만 파일 크기를 표시한다', () => {
  const summary = {image_attempt: 'a'.repeat(32)};
  for (const service of ['dwpose', 'kimodo', 'minimax-h3-i2v', 'minimax-h3-ref2va']) {
    assert.equal(usesAttemptThumbnail(service), true);
    assert.equal(hasCompletedVideoPreview(service, 'running', summary), false);
    assert.equal(hasCompletedVideoPreview(service, 'completed', summary), service.startsWith('minimax-'));
  }
  assert.equal(validAttemptSummary({}), false);
  assert.equal(validAttemptSummary({image_attempt: null}), true);
  assert.equal(validAttemptSummary({image_attempt: 'bad'}), false);
  assert.equal(validAttemptSummary(summary), true);
});
