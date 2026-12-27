import test from 'node:test';
import assert from 'node:assert/strict';
import {buildingReceiptStatus} from '../../gui/buildingProposalProtocol.mjs';

test('건물 제안의 접수 누락, 저장 미확정, 원장 반영 대기를 구분한다',()=>{
  const reviewedBuildingReceipt = {request_id:'r',texture:'house',state:'completed',saved:true};
  function describeBuildingReceipt(receivedStatusFields) {
    return buildingReceiptStatus({...reviewedBuildingReceipt,...receivedStatusFields},'r','house');
  }
  assert.equal(describeBuildingReceipt({state:'not_found'}),null);
  for(const uncertainStatusFields of [{state:'unknown'},{saved:'false'},{saved:false},{saved:1}]) {
    assert.equal(describeBuildingReceipt(uncertainStatusFields),'접수 확인 필요');
  }
  assert.equal(describeBuildingReceipt({ledger_status_at_save:'pending'}),
    '건물 앵커 저장 기록 · house · 저장 당시 원장 반영 대기');
  assert.throws(()=>describeBuildingReceipt({texture:'tree'}),/접수 대상/);
});
