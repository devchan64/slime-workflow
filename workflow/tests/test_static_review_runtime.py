import json
import tempfile
import subprocess
import unittest
from pathlib import Path
from workflow.serve import load_static_review_route_identifiers


def editor_contracts(source: str) -> str:
    """편집기 일부만 실행할 때도 실제 명령과 모드 선언을 함께 읽는다."""
    return source[:source.index('const currentPayloadElements=')]


def read_anchor_restore_source():
    current_editor_source = Path('gui/ui/shared/animation-anchor-editor/editor.js').read_text()
    command_table_start = current_editor_source.index('const anchorHistoryCommands')
    command_table_end = current_editor_source.index('async function requestAnchorHistoryCommand', command_table_start)
    restore_logic_start = current_editor_source.index('let pendingAnchorRestoreConfirmation=null;')
    restore_logic_end = current_editor_source.index('async function refreshAnchorHistoryList()', restore_logic_start)
    return (
        editor_contracts(current_editor_source)
        + current_editor_source[command_table_start:command_table_end]
        + current_editor_source[restore_logic_start:restore_logic_end]
    )


class StaticReviewRuntimeTests(unittest.TestCase):
    def test_anchor_disposal_cancels_pending_restore_once(self):
        current_loader_source = Path('gui/ui/shared/animation-anchor-editor/native-loader.js').read_text()
        current_disposal_source = current_loader_source.split('const disposeAnchorRuntime=()=>{', 1)[1].split('\n };', 1)[0]
        current_node_script = """
const assert=require('node:assert/strict');
let currentRuntimeDisposed=false,currentAbortCount=0,currentResolveCount=0,currentDisconnectCount=0;
const currentLifecycleController={abort(){currentAbortCount++;}};
const currentScheduledFrames=new Set([11]);const currentCancelledFrames=[];
const cancelAnimationFrame=currentFrameHandle=>currentCancelledFrames.push(currentFrameHandle);
const currentRemovalObserver={disconnect(){currentDisconnectCount++;}};
const currentAnchorHandlerNames=['anchorRestoreConfirmationState','resolveAnchorRestoreConfirmation'];
let currentPendingRecord={id:'pending-one'};
const currentRuntimeWindow={anchorRestoreConfirmationState:()=>currentPendingRecord,resolveAnchorRestoreConfirmation(currentIdentifierValue,currentAcceptedValue){assert.equal(currentIdentifierValue,'pending-one');assert.equal(currentAcceptedValue,false);currentResolveCount++;currentPendingRecord=null;}};
const window={...currentRuntimeWindow};
const disposeAnchorRuntime=()=>{DISPOSAL};
disposeAnchorRuntime();disposeAnchorRuntime();
assert.equal(currentResolveCount,1);assert.equal(currentAbortCount,1);assert.equal(currentDisconnectCount,1);
assert.deepEqual(currentCancelledFrames,[11]);assert.equal(currentScheduledFrames.size,0);
assert.deepEqual(window,{});assert.equal(currentPendingRecord,null);
""".replace('DISPOSAL', current_disposal_source)
        subprocess.run(['node', '-e', current_node_script], check=True, capture_output=True, text=True)

    def test_anchor_restore_confirmation_preserves_changed_edits(self):
        current_restore_source = read_anchor_restore_source()
        current_node_script = """
const assert=require('node:assert/strict');
global.window={};global.document={body:{dataset:{coordinateDownloadPending:'true'}},querySelector:()=>currentStatusRecord};
const currentStatusRecord={textContent:''};const currentEmbeddedReviewMode=true;
const anchorHistoryViewState={selected:null};let currentRequestCount=0;let currentEditVersion=1;
const buildCoordinateArtifact=()=>({version:currentEditVersion});
const requestAnchorHistoryCommand=async()=>{currentRequestCount++;throw Error('격리 읽기 실패');};
""" + current_restore_source + """
(async()=>{
 let currentRestorePromise=restoreAnchorHistoryRecord({id:'first'});
 window.resolveAnchorRestoreConfirmation(window.anchorRestoreConfirmationState().id,false);
 await currentRestorePromise;assert.equal(currentRequestCount,0);assert.match(currentStatusRecord.textContent,/취소/);
 currentRestorePromise=restoreAnchorHistoryRecord({id:'first'});
 currentEditVersion++;
 window.resolveAnchorRestoreConfirmation(window.anchorRestoreConfirmationState().id,true);
 await currentRestorePromise;assert.equal(currentRequestCount,0);assert.match(currentStatusRecord.textContent,/편집 내용이 변경/);
 currentRestorePromise=restoreAnchorHistoryRecord({id:'first'});
 anchorHistoryViewState.selected='second';
 window.resolveAnchorRestoreConfirmation(window.anchorRestoreConfirmationState().id,true);
 await currentRestorePromise;assert.equal(currentRequestCount,0);assert.match(currentStatusRecord.textContent,/대상이 변경/);
 currentRestorePromise=restoreAnchorHistoryRecord({id:'first'});
 window.resolveAnchorRestoreConfirmation(window.anchorRestoreConfirmationState().id,true);
 await currentRestorePromise;assert.equal(currentRequestCount,1);assert.match(currentStatusRecord.textContent,/격리 읽기 실패/);
 assert.equal(currentEditVersion,2);assert.equal(window.anchorRestoreConfirmationState(),null);
})().catch(currentErrorValue=>{console.error(currentErrorValue);process.exitCode=1;});
"""
        current_node_result = subprocess.run(['node', '-e', current_node_script], capture_output=True, text=True)
        self.assertEqual(current_node_result.returncode, 0, current_node_result.stderr)

    def test_anchor_restore_success_and_inflight_edit_protection(self):
        current_restore_source = read_anchor_restore_source()
        current_node_script = """
const assert=require('node:assert/strict');
global.window={};global.document={body:{dataset:{coordinateDownloadPending:'true'}},querySelector:()=>currentStatusRecord};
const currentStatusRecord={textContent:''};const currentEmbeddedReviewMode=true;
const anchorHistoryViewState={selected:null};
const reviewFrameRecords=[{frameId:'one',direction:'down_left',image:'sheet',rect:{x:0,y:0,width:100,height:100},anchor:{x:10,y:20},contacts:[]}];
const usesAnchorOnlyMode=true,usesFootCentersOnly=false;let currentChangeCount=0,currentPauseCount=0,currentRequestCount=0;
const buildCoordinateArtifact=()=>structuredClone({source:{id:'sample'},coordinateMode:'anchor',frames:reviewFrameRecords});
const copyFrameCoordinates=currentFrameRecord=>structuredClone(currentFrameRecord);
const recordCoordinateChange=()=>{currentChangeCount++;};const pauseFramePlayback=()=>{currentPauseCount++;};
const currentSavedDocument=buildCoordinateArtifact();currentSavedDocument.frames[0].anchor={x:30,y:40};
let currentDuringLoadCallback=()=>{};
const requestAnchorHistoryCommand=async()=>{currentRequestCount++;currentDuringLoadCallback();return {document:structuredClone(currentSavedDocument)};};
""" + current_restore_source + """
(async()=>{
 let currentRestorePromise=restoreAnchorHistoryRecord({id:'accepted'});
 assert.equal(currentRequestCount,0);
 window.resolveAnchorRestoreConfirmation(window.anchorRestoreConfirmationState().id,true);
 await currentRestorePromise;
 assert.deepEqual(reviewFrameRecords[0].anchor,{x:30,y:40});
 assert.deepEqual(reviewFrameRecords[0].contacts,[{x:30,y:40},{x:30,y:40}]);
 assert.equal(currentChangeCount,1);assert.equal(currentPauseCount,1);
 assert.equal(currentStatusRecord.textContent,'불러옴 · accepted');
 document.body.dataset.coordinateDownloadPending='false';
 await restoreAnchorHistoryRecord({id:'clean'});
 assert.equal(window.anchorRestoreConfirmationState(),null);assert.equal(currentRequestCount,2);
 currentDuringLoadCallback=()=>{reviewFrameRecords[0].anchor.x=77;};
 await restoreAnchorHistoryRecord({id:'inflight'});
 assert.equal(reviewFrameRecords[0].anchor.x,77);assert.equal(currentChangeCount,2);
 assert.match(currentStatusRecord.textContent,/불러오는 동안 편집 내용이 변경/);
})().catch(currentErrorValue=>{console.error(currentErrorValue);process.exitCode=1;});
"""
        current_node_result = subprocess.run(['node', '-e', current_node_script], capture_output=True, text=True)
        self.assertEqual(current_node_result.returncode, 0, current_node_result.stderr)

    def test_collects_direct_static_page_routes(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            source_file_path=Path(temporary_directory_name)/'manager-source.json'
            source_file_path.write_text(json.dumps({'pages':[
                {'id':'walk-review','path':'animation/anchors.html','uiMode':'static'},
                {'id':'momask','path':'/momask-generator/','uiMode':'gradio'},
            ]}),encoding='utf-8')

            static_review_routes=load_static_review_route_identifiers(source_file_path)

        self.assertEqual(static_review_routes,{'/animation/anchors.html':'walk-review'})

    def test_game_mount_disposes_once_and_ignores_detached_request(self):
        current_loader_source=(Path(__file__).resolve().parents[2]/'gui/ui/game/game_native_loader.js').read_text()
        current_script_source="""
const assert=require('node:assert/strict'),vm=require('node:vm');
const currentManifestRecord={schemaVersion:2,kind:'slime-ui-review',pages:[{id:'battlefield-layout',path:'review/battlefield-preview.html'}],componentModules:{'battlefield-layout':'assets/native.js'},files:[{path:'assets/native.js',sha256:'a'.repeat(64)}]};
let currentMountCount=0,currentDisposeCount=0,currentObserverCallback,currentDisconnectCount=0;
const currentWindowEvents=new Map();
global.window={addEventListener:(name,callback)=>currentWindowEvents.set(name,callback),removeEventListener:name=>currentWindowEvents.delete(name)};
global.document={body:{},createElement:()=>({setAttribute(){}})};
global.MutationObserver=class{constructor(callback){currentObserverCallback=callback;}observe(){}disconnect(){currentDisconnectCount++;}};
const createReviewRoot=()=>({isConnected:true,children:[],attributes:{},replaceChildren(...children){this.children=children;},setAttribute(name,value){this.attributes[name]=value;}});
(async()=>{
 let currentModuleController={dispose(){currentDisposeCount++;},readState:()=>({field:'all'}),selectField(){}};
 const currentModuleInstance=new vm.SyntheticModule(['mountReviewPage'],function(){this.setExport('mountReviewPage',()=>{currentMountCount++;return currentModuleController;});});
 await currentModuleInstance.link(()=>{});await currentModuleInstance.evaluate();
 const mountNativeGameReview=vm.compileFunction("""+json.dumps(current_loader_source+'\nreturn mountNativeGameReview;')+""",[],{importModuleDynamically:()=>currentModuleInstance})();
 const currentPageLocation=new URL('http://localhost/ui-aaaaaaaaaaaaaaaa/review/battlefield-preview.html');
 global.fetch=async()=>({ok:true,json:async()=>currentManifestRecord});
 const currentFirstRoot=createReviewRoot();
 await mountNativeGameReview(currentFirstRoot,currentPageLocation);
 assert.equal(currentMountCount,1);assert.equal(currentFirstRoot.attributes['aria-busy'],'false');
 const currentPagehideHandler=currentWindowEvents.get('pagehide');currentPagehideHandler();currentPagehideHandler();
 assert.equal(currentDisposeCount,1);assert.equal(currentDisconnectCount,1);assert.equal(currentWindowEvents.size,0);
 let currentResolveRequest,currentRequestSignal;
 global.fetch=(_url,options)=>{currentRequestSignal=options.signal;return new Promise(resolve=>currentResolveRequest=resolve);};
 const currentDetachedRoot=createReviewRoot();
 const currentPendingMount=mountNativeGameReview(currentDetachedRoot,currentPageLocation);
 currentDetachedRoot.isConnected=false;currentObserverCallback();assert.equal(currentRequestSignal.aborted,true);
 currentResolveRequest({ok:true,json:async()=>currentManifestRecord});await currentPendingMount;
 assert.equal(currentMountCount,1);assert.equal(currentDetachedRoot.children.length,0);
 global.fetch=async()=>({ok:true,json:async()=>({...currentManifestRecord,componentModules:{'battlefield-layout':'https://outside.test/native.js'}})});
 const currentInvalidRoot=createReviewRoot();await mountNativeGameReview(currentInvalidRoot,currentPageLocation);
 assert.match(currentInvalidRoot.children[0].textContent,/검증된 검수 컴포넌트/);assert.equal(currentMountCount,1);assert.equal(currentWindowEvents.size,0);
 let currentBattlefieldChoice='all';const currentBrowserChanges=[];const currentCameraActions=[];let currentSpawnRegionsVisible=false;
 window.location={href:'http://localhost/management/?review=battle'};window.history={replaceState:(_state,_title,url)=>currentBrowserChanges.push(String(url))};
 currentModuleController={dispose(){currentDisposeCount++;},readState:()=>({choices:[['전체','all'],['전장','field-a']],field:currentBattlefieldChoice,status:'렌더 상태',cameraReady:true,spawnRegionsVisible:currentSpawnRegionsVisible,blockedMarksVisible:true}),setSpawnRegionsVisible:currentRegionsVisible=>{currentSpawnRegionsVisible=currentRegionsVisible;},adjustCamera:currentActionName=>currentCameraActions.push(currentActionName),selectField:currentFieldName=>{if(!['all','field-a'].includes(currentFieldName))throw Error('지원하지 않는 전장');currentBattlefieldChoice=currentFieldName;}};
 global.fetch=async()=>({ok:true,json:async()=>({...currentManifestRecord,pages:[{id:'battle',path:'review/battlefield-preview.html'}],componentModules:{battle:'assets/native.js'}})});
 await mountNativeGameReview(createReviewRoot(),new URL('http://localhost/ui-aaaaaaaaaaaaaaaa/review/battlefield-preview.html'));
 assert.equal(window.battlefieldReviewControls(null)[0].value,'all');
 assert.equal(window.battlefieldReviewControls(null)[2].interactive,true);
 assert.equal(window.battlefieldReviewControls(null)[5].value,false);
 window.battlefieldReviewSpawnControls(true);assert.equal(window.battlefieldReviewControls(null)[5].value,true);
 assert.equal(window.battlefieldReviewCameraControls('zoom-in'),'전투필드 시점을 조정했습니다.');assert.deepEqual(currentCameraActions,['zoom-in']);
 assert.throws(()=>window.battlefieldReviewControls('unknown'),/지원하지 않는 전장/);assert.equal(currentBattlefieldChoice,'all');assert.equal(currentBrowserChanges.length,0);
 assert.equal(window.battlefieldReviewControls('field-a')[5].value,true);
 window.battlefieldReviewSpawnControls(false);assert.equal(window.battlefieldReviewControls(null)[5].value,false);
 assert.equal(window.battlefieldReviewControls('field-a')[0].value,'field-a');assert.match(currentBrowserChanges[0],/field=field-a/);
 currentWindowEvents.get('pagehide')();assert.equal(window.battlefieldReviewControls,undefined);assert.equal(window.battlefieldReviewCameraControls,undefined);assert.equal(window.battlefieldReviewSpawnControls,undefined);assert.equal(currentDisposeCount,2);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        current_node_result=subprocess.run(['node','--experimental-vm-modules','-e',current_script_source],capture_output=True,text=True)
        self.assertEqual(current_node_result.returncode,0,current_node_result.stderr)

    def test_output_settings_reject_invalid_values_without_partial_updates(self):
        current_editor_source=(Path(__file__).resolve().parents[2]/'gui/ui/shared/animation-anchor-editor/editor.js').read_text()
        current_bridge_source=current_editor_source.split('window.anchorReviewOutputSettings=',1)[1].split('// 표시 선택은',1)[0]
        current_script_source = editor_contracts(current_editor_source) + """
const assert=require('node:assert/strict');global.window={};
const currentMapInput={value:'field',onchange:()=>{}};
const gameOutputScaleToggleElement={checked:true},actorSizeChoiceElement={value:'medium'},bodyHeightInputElement={value:'80'},previewTileWidthElement={value:'240'};
const gameRenderMetrics={tileWidth:80,tileHeight:40,townTileWidth:64,townTileHeight:32};
const GAME_SIZE_PRESETS={small:{},medium:{},large:{},huge:{}};
const PREVIEW_TILE_MINIMUM_WIDTH=32,PREVIEW_TILE_MAXIMUM_WIDTH=600;
global.document={querySelector:name=>name==='#mapScaleChoice'?currentMapInput:{textContent:'크기 기준'}};
window.anchorReviewOutputSettings="""+current_bridge_source+"""
const currentInitialValues=window.anchorReviewOutputSettings(null);
assert.throws(()=>window.anchorReviewOutputSettings([false,'town','large',120,241]));
assert.deepEqual(window.anchorReviewOutputSettings(null),currentInitialValues);
assert.throws(()=>window.anchorReviewOutputSettings([false,'town','large',0,240]));
assert.deepEqual(window.anchorReviewOutputSettings(null),currentInitialValues);
assert.deepEqual(window.anchorReviewOutputSettings([false,'town','large',120,320]).slice(0,5),[false,'town','large',120,320]);
"""
        current_node_result=subprocess.run(['node','-e',current_script_source],capture_output=True,text=True)
        self.assertEqual(current_node_result.returncode,0,current_node_result.stderr)

    def test_display_settings_validate_before_applying(self):
        current_editor_source=(Path(__file__).resolve().parents[2]/'gui/ui/shared/animation-anchor-editor/editor.js').read_text()
        current_bridge_source=current_editor_source.split('window.anchorReviewDisplay=',1)[1].split('// 좌표 조작은',1)[0]
        current_script_source="""
const assert=require('node:assert/strict');global.window={};
const guideToggleElement={checked:true},rigMiniMapToggleElement={checked:true,onchange:()=>{}};
const currentTileInput={checked:true},currentShadowInput={checked:true};
global.document={querySelector:name=>name==='#tilePreviewToggle'?currentTileInput:currentShadowInput};
window.anchorReviewDisplay="""+current_bridge_source+"""
assert.deepEqual(window.anchorReviewDisplay(null).slice(0,4),[true,true,true,true]);
assert.deepEqual(window.anchorReviewDisplay([false,false,true,false]).slice(0,4),[false,false,true,false]);
assert.throws(()=>window.anchorReviewDisplay([true,true,false,1]));
assert.deepEqual(window.anchorReviewDisplay(null).slice(0,4),[false,false,true,false]);
"""
        current_node_result=subprocess.run(['node','-e',current_script_source],capture_output=True,text=True)
        self.assertEqual(current_node_result.returncode,0,current_node_result.stderr)
