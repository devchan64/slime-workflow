import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {managementCommandIds, managementServiceIds} from '../../gui/managementIds.mjs';
import {untilAborted} from '../../gui/managementCommand.js';

test('이미지 재개 검토는 중복 경고를 표시하고 확인용 지문만 전송한다',async()=>{
  const controlsSourceText=readFileSync(new URL('../../gui/GeneratorJobControls.jsx',import.meta.url),'utf8');
  const prepareResumeSource=controlsSourceText.slice(controlsSourceText.indexOf('  async function prepareResume()'),
    controlsSourceText.indexOf('  async function confirm()'));
  const previewJobRecord={service:managementServiceIds.minimaxH3Image,id:'fixture',status:'failed',
    duplicate_warning:'동일 입력 작업 존재',expected_resume_fingerprint:'a'.repeat(64)};
  let displayedReviewRecord;
  const previewExecutionContext=vm.createContext({
    service:previewJobRecord.service,id:previewJobRecord.id,state:previewJobRecord.status,
    resumeSummary:null,AbortController,previewRequest:{},setTimeout,clearTimeout,managementCommandIds,managementServiceIds,untilAborted,
    managementCommand:async()=>previewJobRecord,setReview:value=>{displayedReviewRecord=value;},
  });
  await vm.runInContext(prepareResumeSource+'\nprepareResume()',previewExecutionContext);
  assert.equal(displayedReviewRecord.duplicateImageWarning,previewJobRecord.duplicate_warning);
  assert.deepEqual({...displayedReviewRecord.payload},{id:previewJobRecord.id,
    expected_resume_fingerprint:previewJobRecord.expected_resume_fingerprint});
  assert.match(controlsSourceText,/<p role="alert">\{review\.duplicateImageWarning\}<\/p>/);
});
