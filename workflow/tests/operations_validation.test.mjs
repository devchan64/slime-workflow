import test from 'node:test';
import assert from 'node:assert/strict';
import {validGpuTables, validOperationsPage} from '../../gui/operationsValidation.mjs';

test('GPU 대기열과 예약은 각각 한 번만 나오며 신원 조회 대상은 표의 행과 대응한다', () => {
  const queueTableRecord = {title:'GPU 대기열',summary:'',available:true,columns:['a','b','c','d','e'],rows:[[1,2,3,4,5]]};
  const unavailableReservationTable = {title:'GPU 예약',summary:'',available:false};
  assert.equal(validGpuTables([queueTableRecord,unavailableReservationTable]),true);
  assert.equal(validGpuTables([queueTableRecord,queueTableRecord]),false);
  assert.equal(validGpuTables([{...queueTableRecord,inspection_targets:[]},unavailableReservationTable]),false);
});

test('다음 페이지는 정규화된 검색어와 스냅샷 및 예상 위치가 모두 일치해야 한다', () => {
  const previousPageRecord = {query:'원본',snapshot:'a'.repeat(64),offset:0,next_offset:30};
  const nextPageRecord = {...previousPageRecord,status:'',offset:30,next_offset:null};
  const acceptsOperationsPage = pageFieldChanges => validOperationsPage({
    summary:'',rows:[],page:{...nextPageRecord,...pageFieldChanges},
  },'원본','','older',previousPageRecord);
  assert.equal(acceptsOperationsPage({}),true);
  for (const changedPageFields of [{offset:0},{next_offset:30},{snapshot:'b'.repeat(64)},{query:'변경'}]) {
    assert.equal(acceptsOperationsPage(changedPageFields),false);
  }
});

test('GPU 대기열은 원 서비스와 접수 번호의 미확인 상태를 따로 처리한다', async () => {
  const {queueRowActions} = await import('../../gui/operationsValidation.mjs');
  const actions = (source, id) => queueRowActions([1,'review-capture','job',source,id]);
  assert.equal(actions('미확인','id').canPrioritize,false);
  assert.equal(actions('review-capture','미확인').canInspectCapture,false);
  assert.equal(actions('other','id').canInspectCapture,false);
  assert.equal(actions('review-capture','id').canInspectCapture,true);
});

test('운영 접수 종류별 경로와 완료 판정에 필요한 식별자를 구분한다', async () => {
  const {operationReceiptPath, completedPriority, completedRecovery, operationEndpoint} =
    await import('../../gui/operationsActions.mjs');
  assert.equal(operationReceiptPath(' recovery_123 '), '/management/assistant/operations-recovery-receipt/recovery_123');
  assert.equal(operationReceiptPath('priority_123'), '/management/assistant/operations-priority-receipt/priority_123');
  assert.equal(operationEndpoint.inspection, '/management/assistant/operations-reservation-inspect');
  assert.equal(operationEndpoint.capture, '/management/assistant/operations-capture-status');
  const receipt = {state:'completed', service:'kimodo', job_id:'job', request_id:'request', ticket_revision:2};
  const request = {...receipt, id:'job'};
  assert.ok(completedPriority(receipt, request));
  assert.equal(completedPriority(receipt, {...request,ticket_revision:1}), false);
  assert.ok(completedRecovery(receipt, request));
  assert.equal(completedRecovery(receipt, {...request,job_id:'other'}), false);
});
