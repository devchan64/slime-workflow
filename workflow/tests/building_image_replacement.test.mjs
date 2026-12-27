import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import * as managementRequestIds from '../../gui/managementIds.mjs';
import {requestErrorMessage} from '../../gui/requestError.mjs';

const replacementEditorSource = readFileSync(new URL('../../gui/BuildingImageReplacement.jsx',import.meta.url),'utf8');
const replacementHandlerSource = replacementEditorSource.slice(
  replacementEditorSource.indexOf('  function clearReplacementReview'),
  replacementEditorSource.indexOf('  return <GeneratorSectionCard')
);

function createReplacementHarness(saveResponseValue) {
  const reviewedImageData = {
    texture:'house', generation:1, before:{sha256:'a'.repeat(64)}, after:{sha256:'b'.repeat(64)},
    reviewSha256:'c'.repeat(64), maps:[],
  };
  const recordedCommandCalls = [];
  const replacementEditorState = vm.createContext({
    ...managementRequestIds, AbortController, setTimeout, clearTimeout, requestErrorMessage,
    building:{texture:'house', imageSha256:reviewedImageData.before.sha256}, generation:1,
    disabledReason:'', activeReplacementRequest:{current:null}, replacementFileInput:{current:{files:[{size:1}]}},
    readLocalImageBase64:async()=>'image',
    setReplacementReview(value){ replacementEditorState.replacementReview=value; },
    setReplacementError(value){ replacementEditorState.error=value; },
    setBusy(value){ replacementEditorState.busy=value; },
    setLoadedImages(){}, setReplacementStatus(){},
    onReplaced(){ replacementEditorState.confirmed=true; },
    managementCommand(service,command,payload){
      recordedCommandCalls.push([service,command,payload.reviewSha256]);
      return {...reviewedImageData,saved:saveResponseValue};
    },
  });
  vm.runInContext(replacementHandlerSource,replacementEditorState);
  return {replacementEditorState,recordedCommandCalls};
}

test('검토한 이미지의 교체 성공은 명시적인 true로만 확정한다',async()=>{
  for(const saveResponseValue of [true,false,'false',1,undefined]){
    const {replacementEditorState,recordedCommandCalls}=createReplacementHarness(saveResponseValue);
    await replacementEditorState.requestBuildingReplacement(false);
    await replacementEditorState.requestBuildingReplacement(true);
    assert.deepEqual(recordedCommandCalls,[
      ['map-assets','building-replace-preview',undefined],
      ['map-assets','building-replace','c'.repeat(64)],
    ]);
    assert.equal(Boolean(replacementEditorState.confirmed),saveResponseValue===true);
    if(saveResponseValue!==true)assert.match(replacementEditorState.error,/적용 상태/);
    assert.equal(replacementEditorState.busy,false);
  }
});
